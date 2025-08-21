"""
Configuration file for the claim resubmission pipeline.
Contains all constants, business rules, and configuration settings.
"""

from datetime import datetime
from typing import Dict, List, Set

# File paths
DATA_DIR = "data"
OUTPUT_DIR = "output"
EMR_ALPHA_FILE = f"{DATA_DIR}/emr_alpha.csv"
EMR_BETA_FILE = f"{DATA_DIR}/emr_beta.json"
OUTPUT_FILE = f"{OUTPUT_DIR}/resubmission_candidates.json"

# Business logic constants
CURRENT_DATE = datetime(2025, 7, 30)  # Assumed current date per requirements
RESUBMISSION_DAYS_THRESHOLD = 7

# Denial reason classifications
RETRYABLE_DENIAL_REASONS: Set[str] = {
    "missing modifier",
    "incorrect npi", 
    "prior auth required"
}

NON_RETRYABLE_DENIAL_REASONS: Set[str] = {
    "authorization expired",
    "incorrect provider type"
}

AMBIGUOUS_DENIAL_REASONS: Set[str] = {
    "incorrect procedure",
    "form incomplete", 
    "not billable"
}

# Schema mappings for different EMR systems
EMR_ALPHA_SCHEMA_MAPPING: Dict[str, str] = {
    "claim_id": "claim_id",
    "patient_id": "patient_id", 
    "procedure_code": "procedure_code",
    "denial_reason": "denial_reason",
    "submitted_at": "submitted_at",
    "status": "status"
}

EMR_BETA_SCHEMA_MAPPING: Dict[str, str] = {
    "claim_id": "id",
    "patient_id": "member",
    "procedure_code": "code", 
    "denial_reason": "error_msg",
    "submitted_at": "date",
    "status": "status"
}

# Unified schema field names
UNIFIED_SCHEMA_FIELDS: List[str] = [
    "claim_id",
    "patient_id", 
    "procedure_code",
    "denial_reason",
    "status", 
    "submitted_at",
    "source_system"
]

# Recommended changes mapping for retryable reasons
RECOMMENDED_CHANGES: Dict[str, str] = {
    "missing modifier": "Add required procedure modifier and resubmit",
    "incorrect npi": "Review NPI number and resubmit", 
    "prior auth required": "Obtain prior authorization before resubmission",
    "incorrect procedure": "Review procedure code for accuracy",
    "form incomplete": "Complete all required form fields",
    "not billable": "Review billing guidelines and procedure eligibility"
}