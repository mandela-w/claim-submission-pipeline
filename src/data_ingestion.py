"""
Data ingestion module for handling multiple EMR data sources.
Supports CSV and JSON formats with robust error handling.
"""

import json
import logging
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Union

from .config import EMR_ALPHA_FILE, EMR_BETA_FILE

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DataIngestionError(Exception):
    """Custom exception for data ingestion errors."""
    pass


class EMRDataIngester:
    """Handles ingestion of data from different EMR systems."""
    
    def __init__(self):
        self.ingestion_stats = {
            "alpha_records": 0,
            "beta_records": 0,
            "alpha_errors": 0,
            "beta_errors": 0
        }
    
    def ingest_emr_alpha(self, file_path: Optional[str] = None) -> pd.DataFrame:
        """
        Ingest data from EMR Alpha system (CSV format).
        
        Args:
            file_path: Path to CSV file. Uses default if None.
            
        Returns:
            DataFrame with raw EMR Alpha data.
            
        Raises:
            DataIngestionError: If file cannot be read or is malformed.
        """
        file_path = file_path or EMR_ALPHA_FILE
        
        try:
            logger.info(f"Ingesting EMR Alpha data from {file_path}")
            
            # Check if file exists
            if not Path(file_path).exists():
                raise FileNotFoundError(f"EMR Alpha file not found: {file_path}")
            
            # Read CSV with error handling
            df = pd.read_csv(file_path, dtype=str)  # Read as strings to preserve data
            
            # Basic validation
            if df.empty:
                logger.warning("EMR Alpha file is empty")
                return pd.DataFrame()
            
            # Check for required columns (basic check)
            expected_cols = {"claim_id", "procedure_code", "status"}
            actual_cols = set(df.columns.str.lower().str.strip())
            
            if not expected_cols.issubset(actual_cols):
                missing_cols = expected_cols - actual_cols
                logger.warning(f"EMR Alpha missing expected columns: {missing_cols}")
            
            # Clean column names
            df.columns = df.columns.str.strip().str.lower()
            
            # Add source system identifier
            df['source_system'] = 'alpha'
            
            self.ingestion_stats["alpha_records"] = len(df)
            logger.info(f"Successfully ingested {len(df)} records from EMR Alpha")
            
            return df
            
        except FileNotFoundError as e:
            logger.error(f"File not found: {e}")
            self.ingestion_stats["alpha_errors"] += 1
            raise DataIngestionError(f"EMR Alpha file not found: {e}")
            
        except pd.errors.EmptyDataError:
            logger.error("EMR Alpha file is empty or has no data")
            self.ingestion_stats["alpha_errors"] += 1
            raise DataIngestionError("EMR Alpha file is empty")
            
        except Exception as e:
            logger.error(f"Error ingesting EMR Alpha data: {e}")
            self.ingestion_stats["alpha_errors"] += 1
            raise DataIngestionError(f"Failed to ingest EMR Alpha data: {e}")
    
    def ingest_emr_beta(self, file_path: Optional[str] = None) -> pd.DataFrame:
        """
        Ingest data from EMR Beta system (JSON format).
        
        Args:
            file_path: Path to JSON file. Uses default if None.
            
        Returns:
            DataFrame with raw EMR Beta data.
            
        Raises:
            DataIngestionError: If file cannot be read or is malformed.
        """
        file_path = file_path or EMR_BETA_FILE
        
        try:
            logger.info(f"Ingesting EMR Beta data from {file_path}")
            
            # Check if file exists
            if not Path(file_path).exists():
                raise FileNotFoundError(f"EMR Beta file not found: {file_path}")
            
            # Read and parse JSON
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Handle different JSON structures
            if isinstance(data, dict):
                # If it's a dict, assume it contains a list under some key
                # or convert single record to list
                if len(data) == 1 and isinstance(list(data.values())[0], list):
                    data = list(data.values())[0]
                else:
                    data = [data]
            elif not isinstance(data, list):
                raise ValueError("JSON must contain a list of records or a single record")
            
            # Convert to DataFrame
            df = pd.DataFrame(data)
            
            if df.empty:
                logger.warning("EMR Beta file contains no records")
                return pd.DataFrame()
            
            # Convert all columns to string type to maintain consistency
            df = df.astype(str)
            
            # Handle 'None' strings (from null values in JSON)
            df = df.replace('None', None)
            
            # Clean column names
            df.columns = df.columns.str.strip().str.lower()
            
            # Add source system identifier
            df['source_system'] = 'beta'
            
            self.ingestion_stats["beta_records"] = len(df)
            logger.info(f"Successfully ingested {len(df)} records from EMR Beta")
            
            return df
            
        except FileNotFoundError as e:
            logger.error(f"File not found: {e}")
            self.ingestion_stats["beta_errors"] += 1
            raise DataIngestionError(f"EMR Beta file not found: {e}")
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON format in EMR Beta file: {e}")
            self.ingestion_stats["beta_errors"] += 1
            raise DataIngestionError(f"Invalid JSON in EMR Beta file: {e}")
            
        except Exception as e:
            logger.error(f"Error ingesting EMR Beta data: {e}")
            self.ingestion_stats["beta_errors"] += 1
            raise DataIngestionError(f"Failed to ingest EMR Beta data: {e}")
    
    def ingest_all_sources(self) -> List[pd.DataFrame]:
        """
        Ingest data from all EMR sources.
        
        Returns:
            List of DataFrames, one for each source.
        """
        dataframes = []
        
        try:
            # Ingest EMR Alpha
            try:
                df_alpha = self.ingest_emr_alpha()
                if not df_alpha.empty:
                    dataframes.append(df_alpha)
            except DataIngestionError as e:
                logger.error(f"Failed to ingest EMR Alpha: {e}")
        
            # Ingest EMR Beta
            try:
                df_beta = self.ingest_emr_beta()
                if not df_beta.empty:
                    dataframes.append(df_beta)
            except DataIngestionError as e:
                logger.error(f"Failed to ingest EMR Beta: {e}")
            
            if not dataframes:
                raise DataIngestionError("No data sources could be ingested successfully")
                
            logger.info(f"Successfully ingested {len(dataframes)} data sources")
            return dataframes
            
        except Exception as e:
            logger.error(f"Critical error during data ingestion: {e}")
            raise DataIngestionError(f"Data ingestion failed: {e}")
    
    def get_ingestion_stats(self) -> Dict[str, int]:
        """Return ingestion statistics."""
        return self.ingestion_stats.copy()


# Convenience function for quick ingestion
def ingest_emr_data() -> List[pd.DataFrame]:
    """
    Convenience function to ingest all EMR data sources.
    
    Returns:
        List of DataFrames with raw data from all sources.
    """
    ingester = EMRDataIngester()
    return ingester.ingest_all_sources()