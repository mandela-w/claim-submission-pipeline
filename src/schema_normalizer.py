"""
Schema normalization module for unifying different EMR data formats.
Transforms heterogeneous data into a standardized schema.
"""

import logging
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional
from dateutil import parser

from .config import (
    EMR_ALPHA_SCHEMA_MAPPING, 
    EMR_BETA_SCHEMA_MAPPING,
    UNIFIED_SCHEMA_FIELDS
)

# Configure logging
logger = logging.getLogger(__name__)


class SchemaNormalizationError(Exception):
    """Custom exception for schema normalization errors."""
    pass


class SchemaUnifier:
    """Handles normalization of different EMR schemas into unified format."""
    
    def __init__(self):
        self.normalization_stats = {
            "total_records_processed": 0,
            "successful_normalizations": 0,
            "failed_normalizations": 0,
            "date_parsing_errors": 0,
            "null_value_corrections": 0
        }
    
    def normalize_dates(self, date_value: str, source_system: str) -> Optional[str]:
        """
        Normalize date values to ISO format (YYYY-MM-DD).
        
        Args:
            date_value: Raw date string from source system.
            source_system: Source system identifier (alpha/beta).
            
        Returns:
            ISO formatted date string or None if parsing fails.
        """
        if not date_value or pd.isna(date_value) or str(date_value).lower() == 'none':
            return None
            
        try:
            # Remove timezone info and parse
            date_str = str(date_value).strip()
            
            # Handle different formats
            if 'T' in date_str:
                # ISO format from JSON (e.g., "2025-07-03T00:00:00")
                parsed_date = parser.isoparse(date_str.split('T')[0])
            else:
                # Simple date format from CSV (e.g., "2025-07-01")
                parsed_date = parser.parse(date_str)
            
            return parsed_date.strftime('%Y-%m-%d')
            
        except (ValueError, TypeError) as e:
            logger.warning(f"Failed to parse date '{date_value}' from {source_system}: {e}")
            self.normalization_stats["date_parsing_errors"] += 1
            return None
    
    def normalize_denial_reason(self, denial_reason: str) -> Optional[str]:
        """
        Normalize denial reason text for consistent processing.
        
        Args:
            denial_reason: Raw denial reason text.
            
        Returns:
            Normalized denial reason or None.
        """
        if not denial_reason or pd.isna(denial_reason) or str(denial_reason).lower() == 'none':
            return None
            
        # Convert to lowercase and strip whitespace
        normalized = str(denial_reason).lower().strip()
        
        # Handle special cases
        if normalized == 'null' or normalized == '':
            return None
            
        return normalized
    
    def normalize_status(self, status: str) -> str:
        """
        Normalize status values to approved/denied.
        
        Args:
            status: Raw status value.
            
        Returns:
            Normalized status (approved/denied).
        """
        if not status or pd.isna(status):
            return "unknown"
            
        status_lower = str(status).lower().strip()
        
        if status_lower in ['approved', 'approve', 'accepted', 'paid']:
            return "approved"
        elif status_lower in ['denied', 'deny', 'rejected', 'declined']:
            return "denied"
        else:
            logger.warning(f"Unknown status value: {status}")
            return "unknown"
    
    def map_fields(self, df: pd.DataFrame, schema_mapping: Dict[str, str], 
                   source_system: str) -> pd.DataFrame:
        """
        Map source fields to unified schema fields.
        
        Args:
            df: Source DataFrame.
            schema_mapping: Mapping from unified to source field names.
            source_system: Source system identifier.
            
        Returns:
            DataFrame with unified field names.
        """
        try:
            mapped_df = pd.DataFrame()
            
            for unified_field, source_field in schema_mapping.items():
                if source_field in df.columns:
                    mapped_df[unified_field] = df[source_field]
                else:
                    logger.warning(f"Field '{source_field}' not found in {source_system} data")
                    mapped_df[unified_field] = None
            
            # Ensure source_system field is set
            mapped_df['source_system'] = source_system
            
            return mapped_df
            
        except Exception as e:
            logger.error(f"Error mapping fields for {source_system}: {e}")
            raise SchemaNormalizationError(f"Field mapping failed for {source_system}: {e}")
    
    def normalize_dataframe(self, df: pd.DataFrame, source_system: str) -> pd.DataFrame:
        """
        Normalize a DataFrame to the unified schema.
        
        Args:
            df: Raw DataFrame from EMR system.
            source_system: Source system identifier (alpha/beta/api).
            
        Returns:
            Normalized DataFrame with unified schema.
        """
        try:
            logger.info(f"Normalizing {len(df)} records from {source_system}")
            
            # Select appropriate schema mapping
            if source_system == 'alpha':
                schema_mapping = EMR_ALPHA_SCHEMA_MAPPING
            elif source_system == 'beta':
                schema_mapping = EMR_BETA_SCHEMA_MAPPING
            elif source_system in ['api', 'manual']:
                # For API/manual data, assume it's already in the correct format
                # Create identity mapping for unified schema fields
                schema_mapping = {field: field for field in UNIFIED_SCHEMA_FIELDS if field != 'source_system'}
            else:
                # Default to alpha mapping for unknown systems
                logger.warning(f"Unknown source system '{source_system}', using alpha mapping")
                schema_mapping = EMR_ALPHA_SCHEMA_MAPPING
            
            # Map fields to unified schema
            normalized_df = self.map_fields(df, schema_mapping, source_system)
            
            # Apply normalization rules
            for idx, row in normalized_df.iterrows():
                try:
                    # Normalize dates
                    normalized_df.at[idx, 'submitted_at'] = self.normalize_dates(
                        row['submitted_at'], source_system
                    )
                    
                    # Normalize denial reasons
                    normalized_df.at[idx, 'denial_reason'] = self.normalize_denial_reason(
                        row['denial_reason']
                    )
                    
                    # Normalize status
                    normalized_df.at[idx, 'status'] = self.normalize_status(row['status'])
                    
                    # Handle null patient_id explicitly
                    if pd.isna(row['patient_id']) or str(row['patient_id']).lower() == 'none':
                        normalized_df.at[idx, 'patient_id'] = None
                        self.normalization_stats["null_value_corrections"] += 1
                    
                    # Clean claim_id and procedure_code
                    for field in ['claim_id', 'procedure_code']:
                        if pd.isna(row[field]) or str(row[field]).lower() == 'none':
                            normalized_df.at[idx, field] = None
                        else:
                            normalized_df.at[idx, field] = str(row[field]).strip()
                    
                    self.normalization_stats["successful_normalizations"] += 1
                    
                except Exception as e:
                    logger.error(f"Error normalizing record {idx} from {source_system}: {e}")
                    self.normalization_stats["failed_normalizations"] += 1
                    continue
            
            # Ensure all required fields are present
            for field in UNIFIED_SCHEMA_FIELDS:
                if field not in normalized_df.columns:
                    normalized_df[field] = None
            
            # Reorder columns to match unified schema
            normalized_df = normalized_df[UNIFIED_SCHEMA_FIELDS]
            
            self.normalization_stats["total_records_processed"] += len(df)
            
            logger.info(f"Successfully normalized {len(normalized_df)} records from {source_system}")
            return normalized_df
            
        except Exception as e:
            logger.error(f"Critical error normalizing {source_system} data: {e}")
            raise SchemaNormalizationError(f"Failed to normalize {source_system}: {e}")
    
    def normalize_all_sources(self, dataframes: List[pd.DataFrame]) -> pd.DataFrame:
        """
        Normalize and combine all source DataFrames.
        
        Args:
            dataframes: List of raw DataFrames from different sources.
            
        Returns:
            Combined DataFrame with unified schema.
        """
        normalized_dfs = []
        
        for df in dataframes:
            try:
                # Get source system from the DataFrame
                source_system = df['source_system'].iloc[0] if 'source_system' in df.columns else 'unknown'
                
                # Normalize the DataFrame
                normalized_df = self.normalize_dataframe(df, source_system)
                normalized_dfs.append(normalized_df)
                
            except Exception as e:
                logger.error(f"Failed to normalize source: {e}")
                continue
        
        if not normalized_dfs:
            raise SchemaNormalizationError("No data sources could be normalized")
        
        # Combine all normalized DataFrames
        combined_df = pd.concat(normalized_dfs, ignore_index=True)
        
        logger.info(f"Combined {len(combined_df)} total records from {len(normalized_dfs)} sources")
        return combined_df
    
    def get_normalization_stats(self) -> Dict[str, int]:
        """Return normalization statistics."""
        return self.normalization_stats.copy()


# Convenience function
def normalize_emr_data(dataframes: List[pd.DataFrame]) -> pd.DataFrame:
    """
    Convenience function to normalize EMR data from multiple sources.
    
    Args:
        dataframes: List of raw DataFrames.
        
    Returns:
        Combined normalized DataFrame.
    """
    unifier = SchemaUnifier()
    return unifier.normalize_all_sources(dataframes)