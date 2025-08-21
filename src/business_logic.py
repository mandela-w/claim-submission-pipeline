"""
Business logic module for claim resubmission eligibility determination.
Implements the core business rules for identifying resubmittable claims.
Enhanced with detailed rejection logging.
"""

import logging
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from .config import CURRENT_DATE, RESUBMISSION_DAYS_THRESHOLD, RECOMMENDED_CHANGES
from .classifier import DenialReasonClassifier

# Configure logging
logger = logging.getLogger(__name__)


class ResubmissionEligibilityError(Exception):
    """Custom exception for resubmission eligibility processing errors."""
    pass


class ResubmissionProcessor:
    """Processes claims to determine resubmission eligibility based on business rules."""
    
    def __init__(self):
        self.classifier = DenialReasonClassifier()
        self.processing_stats = {
            "total_claims_processed": 0,
            "eligible_claims": 0,
            "ineligible_claims": 0,
            "status_failures": 0,
            "patient_id_failures": 0,
            "date_failures": 0,
            "denial_reason_failures": 0,
            "classification_failures": 0
        }
        
        # Store rejected claims for detailed logging
        self.rejected_claims = []
    
    def check_status_criteria(self, status: str) -> bool:
        """
        Check if claim status meets resubmission criteria.
        
        Args:
            status: Claim status (approved/denied/unknown).
            
        Returns:
            True if status is 'denied', False otherwise.
        """
        return str(status).lower().strip() == "denied"
    
    def check_patient_id_criteria(self, patient_id: Optional[str]) -> bool:
        """
        Check if patient ID meets resubmission criteria.
        
        Args:
            patient_id: Patient identifier.
            
        Returns:
            True if patient_id is not null, False otherwise.
        """
        return patient_id is not None and str(patient_id).strip() != ""
    
    def check_date_criteria(self, submitted_at: Optional[str]) -> Tuple[bool, Optional[int]]:
        """
        Check if submission date meets resubmission criteria.
        
        Args:
            submitted_at: Submission date in ISO format (YYYY-MM-DD).
            
        Returns:
            Tuple of (meets_criteria, days_since_submission).
        """
        if not submitted_at:
            return False, None
            
        try:
            # Parse the submission date
            submission_date = datetime.strptime(submitted_at, '%Y-%m-%d')
            
            # Calculate days since submission
            days_since = (CURRENT_DATE - submission_date).days
            
            # Must be more than 7 days ago
            meets_criteria = days_since > RESUBMISSION_DAYS_THRESHOLD
            
            return meets_criteria, days_since
            
        except (ValueError, TypeError) as e:
            logger.warning(f"Invalid date format: {submitted_at}. Error: {e}")
            return False, None
    
    def check_denial_reason_criteria(self, denial_reason: Optional[str]) -> Tuple[bool, Dict[str, str]]:
        """
        Check if denial reason meets resubmission criteria using classifier.
        
        Args:
            denial_reason: The denial reason text.
            
        Returns:
            Tuple of (is_retryable, classification_details).
        """
        try:
            classification_result = self.classifier.classify_denial_reason(denial_reason)
            is_retryable = classification_result["classification"] == "retryable"
            
            return is_retryable, classification_result
            
        except Exception as e:
            logger.error(f"Error classifying denial reason '{denial_reason}': {e}")
            return False, {
                "classification": "error",
                "confidence": "low",
                "method": "error",
                "error": str(e)
            }
    
    def get_recommended_changes(self, denial_reason: Optional[str]) -> str:
        """
        Get recommended changes for a denial reason.
        
        Args:
            denial_reason: The denial reason.
            
        Returns:
            Recommended changes text.
        """
        if not denial_reason:
            return "Review claim details and resubmit with corrections"
            
        denial_lower = denial_reason.lower().strip()
        
        # Check direct mappings first
        for reason, recommendation in RECOMMENDED_CHANGES.items():
            if reason in denial_lower:
                return recommendation
        
        # Generic recommendation for unmatched reasons
        return f"Review and correct issue: {denial_reason}"
    
    def evaluate_claim_eligibility(self, claim_row: pd.Series) -> Dict[str, any]:
        """
        Evaluate a single claim for resubmission eligibility.
        
        Args:
            claim_row: Pandas Series representing a single claim record.
            
        Returns:
            Dictionary with eligibility details and reasons.
        """
        self.processing_stats["total_claims_processed"] += 1
        
        eligibility_details = {
            "claim_id": claim_row.get("claim_id"),
            "is_eligible": False,
            "eligibility_reasons": [],
            "failure_reasons": [],
            "criteria_checks": {},
            "classification_details": None,
            "recommended_changes": None,
            "source_system": claim_row.get("source_system"),
            "days_since_submission": None,
            "original_data": {
                "patient_id": claim_row.get("patient_id"),
                "procedure_code": claim_row.get("procedure_code"),
                "denial_reason": claim_row.get("denial_reason"),
                "status": claim_row.get("status"),
                "submitted_at": claim_row.get("submitted_at")
            }
        }
        
        try:
            # Criterion 1: Status must be denied
            status_ok = self.check_status_criteria(claim_row.get("status"))
            eligibility_details["criteria_checks"]["status_denied"] = status_ok
            
            if not status_ok:
                eligibility_details["failure_reasons"].append("Status is not 'denied'")
                self.processing_stats["status_failures"] += 1
            
            # Criterion 2: Patient ID must not be null
            patient_id_ok = self.check_patient_id_criteria(claim_row.get("patient_id"))
            eligibility_details["criteria_checks"]["patient_id_present"] = patient_id_ok
            
            if not patient_id_ok:
                eligibility_details["failure_reasons"].append("Patient ID is null or empty")
                self.processing_stats["patient_id_failures"] += 1
            
            # Criterion 3: Must be submitted more than 7 days ago
            date_ok, days_since = self.check_date_criteria(claim_row.get("submitted_at"))
            eligibility_details["criteria_checks"]["date_threshold_met"] = date_ok
            eligibility_details["days_since_submission"] = days_since
            
            if not date_ok:
                failure_msg = f"Submitted within {RESUBMISSION_DAYS_THRESHOLD} days or invalid date"
                if days_since is not None:
                    failure_msg += f" (submitted {days_since} days ago)"
                eligibility_details["failure_reasons"].append(failure_msg)
                self.processing_stats["date_failures"] += 1
            
            # Criterion 4: Denial reason must be retryable
            denial_reason_ok, classification_details = self.check_denial_reason_criteria(
                claim_row.get("denial_reason")
            )
            eligibility_details["criteria_checks"]["denial_reason_retryable"] = denial_reason_ok
            eligibility_details["classification_details"] = classification_details
            
            if not denial_reason_ok:
                if classification_details.get("classification") == "error":
                    eligibility_details["failure_reasons"].append("Error classifying denial reason")
                    self.processing_stats["classification_failures"] += 1
                else:
                    classification_type = classification_details.get("classification", "unknown")
                    method = classification_details.get("method", "unknown")
                    failure_msg = f"Denial reason is not retryable (classified as '{classification_type}' via {method})"
                    eligibility_details["failure_reasons"].append(failure_msg)
                    self.processing_stats["denial_reason_failures"] += 1
            
            # Overall eligibility determination
            all_criteria_met = status_ok and patient_id_ok and date_ok and denial_reason_ok
            eligibility_details["is_eligible"] = all_criteria_met
            
            if all_criteria_met:
                eligibility_details["eligibility_reasons"].append("All resubmission criteria met")
                eligibility_details["recommended_changes"] = self.get_recommended_changes(
                    claim_row.get("denial_reason")
                )
                self.processing_stats["eligible_claims"] += 1
                
                logger.debug(f"Claim {claim_row.get('claim_id')} is eligible for resubmission")
            else:
                # Add to rejected claims list for detailed logging
                rejection_record = {
                    "claim_id": claim_row.get("claim_id"),
                    "source_system": claim_row.get("source_system"),
                    "patient_id": claim_row.get("patient_id"),
                    "procedure_code": claim_row.get("procedure_code"),
                    "denial_reason": claim_row.get("denial_reason"),
                    "status": claim_row.get("status"),
                    "submitted_at": claim_row.get("submitted_at"),
                    "days_since_submission": days_since,
                    "rejection_reasons": eligibility_details["failure_reasons"],
                    "criteria_results": {
                        "status_check": "PASS" if status_ok else "FAIL",
                        "patient_id_check": "PASS" if patient_id_ok else "FAIL", 
                        "date_check": "PASS" if date_ok else "FAIL",
                        "denial_reason_check": "PASS" if denial_reason_ok else "FAIL"
                    },
                    "classification_details": classification_details,
                    "rejection_timestamp": datetime.now().isoformat(),
                    "rejection_category": self._categorize_rejection(eligibility_details["failure_reasons"])
                }
                self.rejected_claims.append(rejection_record)
                
                self.processing_stats["ineligible_claims"] += 1
                logger.debug(f"Claim {claim_row.get('claim_id')} is not eligible: {eligibility_details['failure_reasons']}")
            
            return eligibility_details
            
        except Exception as e:
            logger.error(f"Error evaluating claim {claim_row.get('claim_id')}: {e}")
            eligibility_details["failure_reasons"].append(f"Processing error: {str(e)}")
            self.processing_stats["ineligible_claims"] += 1
            
            # Add processing error to rejected claims
            error_record = {
                "claim_id": claim_row.get("claim_id"),
                "source_system": claim_row.get("source_system"),
                "rejection_reasons": [f"Processing error: {str(e)}"],
                "rejection_category": "PROCESSING_ERROR",
                "rejection_timestamp": datetime.now().isoformat(),
                "original_data": dict(claim_row)
            }
            self.rejected_claims.append(error_record)
            
            return eligibility_details
    
    def _categorize_rejection(self, failure_reasons: List[str]) -> str:
        """
        Categorize rejection reasons for better analysis.
        
        Args:
            failure_reasons: List of failure reasons.
            
        Returns:
            Rejection category string.
        """
        if any("Status is not 'denied'" in reason for reason in failure_reasons):
            return "WRONG_STATUS"
        elif any("Patient ID is null or empty" in reason for reason in failure_reasons):
            return "MISSING_PATIENT_ID"
        elif any("within" in reason and "days" in reason for reason in failure_reasons):
            return "TOO_RECENT"
        elif any("not retryable" in reason for reason in failure_reasons):
            return "NON_RETRYABLE_REASON"
        elif any("Error classifying" in reason for reason in failure_reasons):
            return "CLASSIFICATION_ERROR"
        else:
            return "MULTIPLE_ISSUES"
    
    def process_claims_batch(self, claims_df: pd.DataFrame) -> List[Dict[str, any]]:
        """
        Process a batch of claims for resubmission eligibility.
        
        Args:
            claims_df: DataFrame with normalized claim data.
            
        Returns:
            List of eligibility evaluation results.
        """
        logger.info(f"Processing {len(claims_df)} claims for resubmission eligibility")
        
        # Reset rejected claims list
        self.rejected_claims = []
        
        eligibility_results = []
        
        for idx, claim_row in claims_df.iterrows():
            try:
                result = self.evaluate_claim_eligibility(claim_row)
                eligibility_results.append(result)
                
            except Exception as e:
                logger.error(f"Failed to process claim at index {idx}: {e}")
                # Add a failure record
                eligibility_results.append({
                    "claim_id": claim_row.get("claim_id", f"unknown_{idx}"),
                    "is_eligible": False,
                    "failure_reasons": [f"Processing error: {str(e)}"],
                    "source_system": claim_row.get("source_system", "unknown")
                })
                continue
        
        logger.info(f"Completed processing. {self.processing_stats['eligible_claims']} eligible claims found")
        logger.info(f"Rejected {len(self.rejected_claims)} claims with detailed reasons")
        
        return eligibility_results
    
    def get_eligible_claims(self, eligibility_results: List[Dict[str, any]]) -> List[Dict[str, str]]:
        """
        Extract eligible claims in the required output format.
        
        Args:
            eligibility_results: List of eligibility evaluation results.
            
        Returns:
            List of eligible claims in output format.
        """
        eligible_claims = []
        
        for result in eligibility_results:
            if result.get("is_eligible", False):
                claim_output = {
                    "claim_id": result.get("claim_id"),
                    "resubmission_reason": result.get("classification_details", {}).get("classification", "retryable"),
                    "source_system": result.get("source_system"),
                    "recommended_changes": result.get("recommended_changes", "Review and resubmit")
                }
                eligible_claims.append(claim_output)
        
        return eligible_claims
    
    def get_rejected_claims(self) -> List[Dict[str, any]]:
        """
        Get detailed rejection log for analysis.
        
        Returns:
            List of rejected claims with detailed rejection reasons.
        """
        return self.rejected_claims.copy()
    
    def get_rejection_summary(self) -> Dict[str, any]:
        """
        Get summary statistics of rejection reasons.
        
        Returns:
            Dictionary with rejection statistics.
        """
        if not self.rejected_claims:
            return {"total_rejected": 0, "categories": {}}
        
        # Count rejections by category
        category_counts = {}
        for claim in self.rejected_claims:
            category = claim.get("rejection_category", "UNKNOWN")
            category_counts[category] = category_counts.get(category, 0) + 1
        
        # Count rejections by source system
        source_counts = {}
        for claim in self.rejected_claims:
            source = claim.get("source_system", "unknown")
            source_counts[source] = source_counts.get(source, 0) + 1
        
        return {
            "total_rejected": len(self.rejected_claims),
            "rejection_categories": category_counts,
            "rejections_by_source": source_counts,
            "common_reasons": self._get_common_rejection_reasons()
        }
    
    def _get_common_rejection_reasons(self) -> Dict[str, int]:
        """Get most common individual rejection reasons."""
        reason_counts = {}
        for claim in self.rejected_claims:
            for reason in claim.get("rejection_reasons", []):
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
        
        # Return top 5 most common reasons
        sorted_reasons = sorted(reason_counts.items(), key=lambda x: x[1], reverse=True)
        return dict(sorted_reasons[:5])
    
    def get_processing_stats(self) -> Dict[str, int]:
        """Return processing statistics."""
        stats = self.processing_stats.copy()
        stats.update(self.classifier.get_classification_stats())
        return stats


# Convenience function
def process_claims_for_resubmission(claims_df: pd.DataFrame) -> Tuple[List[Dict[str, str]], Dict[str, int]]:
    """
    Convenience function to process claims and return eligible ones.
    
    Args:
        claims_df: Normalized claims DataFrame.
        
    Returns:
        Tuple of (eligible_claims_list, processing_stats).
    """
    processor = ResubmissionProcessor()
    eligibility_results = processor.process_claims_batch(claims_df)
    eligible_claims = processor.get_eligible_claims(eligibility_results)
    stats = processor.get_processing_stats()
    
    return eligible_claims, stats