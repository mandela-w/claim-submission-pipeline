"""
Classifier module for determining resubmission eligibility of ambiguous denial reasons.
Includes heuristic-based classification and mockable LLM interface.
"""

import logging
import re
from typing import Dict, Optional, Set
from enum import Enum

from .config import (
    RETRYABLE_DENIAL_REASONS, 
    NON_RETRYABLE_DENIAL_REASONS,
    AMBIGUOUS_DENIAL_REASONS
)

# Configure logging
logger = logging.getLogger(__name__)


class ClassificationResult(Enum):
    """Classification results for denial reasons."""
    RETRYABLE = "retryable"
    NON_RETRYABLE = "non_retryable" 
    UNKNOWN = "unknown"


class DenialReasonClassifier:
    """Classifier for determining if denial reasons are retryable."""
    
    def __init__(self):
        self.classification_stats = {
            "total_classifications": 0,
            "retryable_count": 0,
            "non_retryable_count": 0,
            "unknown_count": 0,
            "heuristic_classifications": 0,
            "llm_classifications": 0
        }
        
        # Extended heuristic mappings for common patterns
        self.heuristic_patterns = {
            # Definitely retryable patterns
            "retryable": [
                r"missing.*modifier",
                r"incorrect.*npi", 
                r"wrong.*npi",
                r"invalid.*npi",
                r"prior.*auth.*required",
                r"authorization.*needed",
                r"missing.*documentation",
                r"incomplete.*form",
                r"form.*incomplete",
                r"missing.*information",
                r"incorrect.*procedure.*code",
                r"wrong.*procedure",
                r"invalid.*procedure",
                r"billing.*error",
                r"coding.*error"
            ],
            # Definitely non-retryable patterns  
            "non_retryable": [
                r"authorization.*expired",
                r"auth.*expired",
                r"not.*covered",
                r"excluded.*service",
                r"policy.*limit.*exceeded",
                r"incorrect.*provider.*type",
                r"wrong.*provider.*type",
                r"not.*billable.*to.*insurance",
                r"experimental.*procedure",
                r"cosmetic.*procedure"
            ]
        }
    
    def classify_known_reason(self, denial_reason: Optional[str]) -> ClassificationResult:
        """
        Classify denial reason using known categories.
        
        Args:
            denial_reason: Normalized denial reason string.
            
        Returns:
            Classification result for known reasons.
        """
        if not denial_reason:
            return ClassificationResult.UNKNOWN
            
        denial_lower = denial_reason.lower().strip()
        
        # Check against known retryable reasons
        if denial_lower in RETRYABLE_DENIAL_REASONS:
            self.classification_stats["retryable_count"] += 1
            return ClassificationResult.RETRYABLE
            
        # Check against known non-retryable reasons
        if denial_lower in NON_RETRYABLE_DENIAL_REASONS:
            self.classification_stats["non_retryable_count"] += 1
            return ClassificationResult.NON_RETRYABLE
            
        return ClassificationResult.UNKNOWN
    
    def classify_with_heuristics(self, denial_reason: str) -> ClassificationResult:
        """
        Classify denial reason using heuristic pattern matching.
        
        Args:
            denial_reason: Denial reason to classify.
            
        Returns:
            Classification result based on heuristics.
        """
        denial_lower = denial_reason.lower().strip()
        
        # Check retryable patterns
        for pattern in self.heuristic_patterns["retryable"]:
            if re.search(pattern, denial_lower):
                logger.debug(f"Heuristic match (retryable): '{denial_reason}' -> pattern: {pattern}")
                self.classification_stats["heuristic_classifications"] += 1
                return ClassificationResult.RETRYABLE
        
        # Check non-retryable patterns
        for pattern in self.heuristic_patterns["non_retryable"]:
            if re.search(pattern, denial_lower):
                logger.debug(f"Heuristic match (non-retryable): '{denial_reason}' -> pattern: {pattern}")
                self.classification_stats["heuristic_classifications"] += 1
                return ClassificationResult.NON_RETRYABLE
        
        return ClassificationResult.UNKNOWN
    
    def classify_with_llm(self, denial_reason: str) -> ClassificationResult:
        """
        Mock LLM classification for ambiguous denial reasons.
        In production, this would call an actual LLM API.
        
        Args:
            denial_reason: Denial reason to classify.
            
        Returns:
            Classification result from LLM (mocked).
        """
        # Mock LLM responses based on common sense rules
        denial_lower = denial_reason.lower().strip()
        
        # Mock LLM logic - in reality this would be an API call
        mock_llm_mappings = {
            "incorrect procedure": ClassificationResult.RETRYABLE,  # Usually fixable
            "form incomplete": ClassificationResult.RETRYABLE,      # Can be completed
            "not billable": ClassificationResult.NON_RETRYABLE,    # Policy issue
            "invalid code": ClassificationResult.RETRYABLE,        # Code can be corrected
            "duplicate claim": ClassificationResult.NON_RETRYABLE, # Cannot resubmit duplicate
            "member not eligible": ClassificationResult.NON_RETRYABLE,  # Coverage issue
            "service not covered": ClassificationResult.NON_RETRYABLE   # Policy exclusion
        }
        
        # Check direct mappings
        for key, result in mock_llm_mappings.items():
            if key in denial_lower:
                logger.debug(f"Mock LLM classification: '{denial_reason}' -> {result.value}")
                self.classification_stats["llm_classifications"] += 1
                return result
        
        # Default mock LLM response for truly unknown cases
        # In practice, you might be more conservative here
        logger.debug(f"Mock LLM default classification: '{denial_reason}' -> unknown")
        return ClassificationResult.UNKNOWN
    
    def classify_denial_reason(self, denial_reason: Optional[str]) -> Dict[str, str]:
        """
        Main classification method that determines if a denial reason is retryable.
        
        Args:
            denial_reason: The denial reason to classify.
            
        Returns:
            Dictionary with classification result and confidence info.
        """
        self.classification_stats["total_classifications"] += 1
        
        if not denial_reason:
            self.classification_stats["unknown_count"] += 1
            return {
                "classification": ClassificationResult.UNKNOWN.value,
                "confidence": "high",
                "method": "null_value"
            }
        
        # Step 1: Check known classifications
        known_result = self.classify_known_reason(denial_reason)
        if known_result != ClassificationResult.UNKNOWN:
            return {
                "classification": known_result.value,
                "confidence": "high", 
                "method": "known_mapping"
            }
        
        # Step 2: Try heuristic classification
        heuristic_result = self.classify_with_heuristics(denial_reason)
        if heuristic_result != ClassificationResult.UNKNOWN:
            return {
                "classification": heuristic_result.value,
                "confidence": "medium",
                "method": "heuristic_pattern"
            }
        
        # Step 3: Fall back to LLM classification (mocked)
        llm_result = self.classify_with_llm(denial_reason)
        if llm_result != ClassificationResult.UNKNOWN:
            return {
                "classification": llm_result.value,
                "confidence": "medium",
                "method": "llm_mock"
            }
        
        # Step 4: Unknown case
        logger.warning(f"Could not classify denial reason: '{denial_reason}'")
        self.classification_stats["unknown_count"] += 1
        return {
            "classification": ClassificationResult.UNKNOWN.value,
            "confidence": "low",
            "method": "unclassified"
        }
    
    def is_retryable(self, denial_reason: Optional[str]) -> bool:
        """
        Simple boolean check if a denial reason is retryable.
        
        Args:
            denial_reason: The denial reason to check.
            
        Returns:
            True if retryable, False otherwise.
        """
        result = self.classify_denial_reason(denial_reason)
        return result["classification"] == ClassificationResult.RETRYABLE.value
    
    def get_classification_stats(self) -> Dict[str, int]:
        """Return classification statistics."""
        return self.classification_stats.copy()


# Convenience function
def classify_denial_reason(denial_reason: Optional[str]) -> Dict[str, str]:
    """
    Convenience function to classify a single denial reason.
    
    Args:
        denial_reason: The denial reason to classify.
        
    Returns:
        Classification result dictionary.
    """
    classifier = DenialReasonClassifier()
    return classifier.classify_denial_reason(denial_reason)