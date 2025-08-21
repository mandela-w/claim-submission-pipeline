"""
Utility functions for the claim resubmission pipeline.
Contains helper functions for file operations, logging, and common tasks.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import OUTPUT_DIR


def setup_logging(level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
    """
    Set up logging configuration for the pipeline.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR).
        log_file: Optional log file path. If None, logs to console only.
        
    Returns:
        Configured logger instance.
    """
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Remove existing handlers to avoid duplicates
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler (optional)
    if log_file:
        # Ensure log directory exists
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    return root_logger


def ensure_directory_exists(directory_path: str) -> None:
    """
    Ensure that a directory exists, creating it if necessary.
    
    Args:
        directory_path: Path to the directory.
    """
    Path(directory_path).mkdir(parents=True, exist_ok=True)


def save_json_output(data: List[Dict[str, Any]], output_file: str, indent: int = 2) -> bool:
    """
    Save data to a JSON file with proper formatting.
    
    Args:
        data: Data to save (must be JSON serializable).
        output_file: Path to output file.
        indent: JSON indentation level.
        
    Returns:
        True if successful, False otherwise.
    """
    try:
        # Ensure output directory exists
        ensure_directory_exists(Path(output_file).parent)
        
        # Save with proper formatting
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
        
        logging.info(f"Successfully saved {len(data)} records to {output_file}")
        return True
        
    except Exception as e:
        logging.error(f"Failed to save JSON output to {output_file}: {e}")
        return False


def load_json_file(file_path: str) -> Optional[List[Dict[str, Any]]]:
    """
    Load data from a JSON file.
    
    Args:
        file_path: Path to JSON file.
        
    Returns:
        Loaded data or None if failed.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        logging.info(f"Successfully loaded JSON from {file_path}")
        return data
        
    except FileNotFoundError:
        logging.error(f"JSON file not found: {file_path}")
        return None
    except json.JSONDecodeError as e:
        logging.error(f"Invalid JSON in {file_path}: {e}")
        return None
    except Exception as e:
        logging.error(f"Error loading JSON from {file_path}: {e}")
        return None


def format_processing_stats(stats: Dict[str, int]) -> str:
    """
    Format processing statistics for display.
    
    Args:
        stats: Dictionary of processing statistics.
        
    Returns:
        Formatted statistics string.
    """
    formatted_lines = [
        "=" * 60,
        "CLAIM RESUBMISSION PIPELINE - PROCESSING STATISTICS",
        "=" * 60,
        "",
        "📊 INGESTION STATISTICS:",
        f"  • EMR Alpha records: {stats.get('alpha_records', 0)}",
        f"  • EMR Beta records: {stats.get('beta_records', 0)}",
        f"  • Ingestion errors: {stats.get('alpha_errors', 0) + stats.get('beta_errors', 0)}",
        "",
        "🔄 NORMALIZATION STATISTICS:",
        f"  • Total records processed: {stats.get('total_records_processed', 0)}",
        f"  • Successful normalizations: {stats.get('successful_normalizations', 0)}",
        f"  • Failed normalizations: {stats.get('failed_normalizations', 0)}",
        f"  • Date parsing errors: {stats.get('date_parsing_errors', 0)}",
        f"  • Null value corrections: {stats.get('null_value_corrections', 0)}",
        "",
        "🤖 CLASSIFICATION STATISTICS:",
        f"  • Total classifications: {stats.get('total_classifications', 0)}",
        f"  • Retryable classifications: {stats.get('retryable_count', 0)}",
        f"  • Non-retryable classifications: {stats.get('non_retryable_count', 0)}",
        f"  • Unknown classifications: {stats.get('unknown_count', 0)}",
        f"  • Heuristic classifications: {stats.get('heuristic_classifications', 0)}",
        f"  • LLM classifications: {stats.get('llm_classifications', 0)}",
        "",
        "✅ ELIGIBILITY STATISTICS:",
        f"  • Total claims evaluated: {stats.get('total_claims_processed', 0)}",
        f"  • Eligible for resubmission: {stats.get('eligible_claims', 0)}",
        f"  • Not eligible: {stats.get('ineligible_claims', 0)}",
        "",
        "❌ REJECTION BREAKDOWN:",
        f"  • Status failures: {stats.get('status_failures', 0)} (claim not denied)",
        f"  • Patient ID failures: {stats.get('patient_id_failures', 0)} (missing patient ID)",
        f"  • Date criteria failures: {stats.get('date_failures', 0)} (too recent or invalid date)",
        f"  • Denial reason failures: {stats.get('denial_reason_failures', 0)} (non-retryable reasons)",
        f"  • Classification errors: {stats.get('classification_failures', 0)} (processing errors)",
        "",
        "📄 OUTPUT FILES GENERATED:",
        "  • resubmission_candidates.json (eligible claims)",
        "  • resubmission_candidates_rejections.json (detailed rejection log)",
        "  • resubmission_candidates_rejection_summary.json (rejection analysis)",
        "  • resubmission_candidates_summary.json (pipeline summary)",
        "",
        "=" * 60
    ]
    
    return "\n".join(formatted_lines)


def calculate_success_rate(stats: Dict[str, int]) -> Dict[str, float]:
    """
    Calculate success rates from processing statistics.
    
    Args:
        stats: Processing statistics dictionary.
        
    Returns:
        Dictionary with calculated success rates.
    """
    rates = {}
    
    # Ingestion success rate
    total_records = stats.get('alpha_records', 0) + stats.get('beta_records', 0)
    total_errors = stats.get('alpha_errors', 0) + stats.get('beta_errors', 0)
    if total_records + total_errors > 0:
        rates['ingestion_success_rate'] = total_records / (total_records + total_errors) * 100
    
    # Normalization success rate
    total_processed = stats.get('total_records_processed', 0)
    successful_norm = stats.get('successful_normalizations', 0)
    if total_processed > 0:
        rates['normalization_success_rate'] = successful_norm / total_processed * 100
    
    # Eligibility rate
    total_claims = stats.get('total_claims_processed', 0)
    eligible_claims = stats.get('eligible_claims', 0)
    if total_claims > 0:
        rates['eligibility_rate'] = eligible_claims / total_claims * 100
    
    # Classification success rate
    total_classifications = stats.get('total_classifications', 0)
    unknown_classifications = stats.get('unknown_count', 0)
    if total_classifications > 0:
        rates['classification_success_rate'] = (
            (total_classifications - unknown_classifications) / total_classifications * 100
        )
    
    return rates


def create_pipeline_summary(stats: Dict[str, int], eligible_claims: List[Dict], 
                          runtime_seconds: float) -> Dict[str, Any]:
    """
    Create a comprehensive pipeline execution summary.
    
    Args:
        stats: Processing statistics.
        eligible_claims: List of eligible claims.
        runtime_seconds: Pipeline execution time in seconds.
        
    Returns:
        Pipeline summary dictionary.
    """
    success_rates = calculate_success_rate(stats)
    
    summary = {
        "execution_timestamp": datetime.now().isoformat(),
        "runtime_seconds": round(runtime_seconds, 2),
        "total_input_records": stats.get('alpha_records', 0) + stats.get('beta_records', 0),
        "total_eligible_claims": len(eligible_claims),
        "success_rates": success_rates,
        "processing_stats": stats,
        "eligible_claims_by_source": {
            "alpha": len([c for c in eligible_claims if c.get('source_system') == 'alpha']),
            "beta": len([c for c in eligible_claims if c.get('source_system') == 'beta'])
        }
    }
    
    return summary


def validate_file_exists(file_path: str, file_description: str = "File") -> bool:
    """
    Validate that a file exists and log appropriate messages.
    
    Args:
        file_path: Path to file to check.
        file_description: Description for logging.
        
    Returns:
        True if file exists, False otherwise.
    """
    if Path(file_path).exists():
        logging.info(f"{file_description} found: {file_path}")
        return True
    else:
        logging.warning(f"{file_description} not found: {file_path}")
        return False


def print_pipeline_header():
    """Print a nice header for the pipeline execution."""
    header = """
╔══════════════════════════════════════════════════════════════════════════════╗
║                    HEALTHCARE CLAIM RESUBMISSION PIPELINE                   ║
║                                                                              ║
║  🏥 Processing insurance claims from multiple EMR systems                    ║
║  🔄 Normalizing heterogeneous data formats                                   ║
║  🤖 Applying ML classification for denial reasons                            ║
║  ✅ Identifying claims eligible for automated resubmission                   ║
╚══════════════════════════════════════════════════════════════════════════════╝
    """
    print(header)