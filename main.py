#!/usr/bin/env python3
"""
Healthcare Claim Resubmission Pipeline - Main Orchestrator

This script orchestrates the entire claim resubmission pipeline:
1. Ingests data from multiple EMR sources (CSV and JSON)
2. Normalizes schemas into unified format
3. Applies business logic to determine resubmission eligibility
4. Outputs eligible claims for automated resubmission

Usage:
    python main.py [--log-level DEBUG|INFO|WARNING|ERROR] [--log-file path/to/logfile.log]
"""

import argparse
import logging
import sys
import time
from pathlib import Path

# No need to modify sys.path when using proper imports

from src.data_ingestion import EMRDataIngester
from src.schema_normalizer import SchemaUnifier
from src.business_logic import ResubmissionProcessor
from src.utils import (
    setup_logging, 
    save_json_output, 
    format_processing_stats,
    create_pipeline_summary,
    print_pipeline_header,
    validate_file_exists
)
from src.config import OUTPUT_FILE, EMR_ALPHA_FILE, EMR_BETA_FILE


class ClaimResubmissionPipeline:
    """Main pipeline orchestrator for claim resubmission processing."""
    
    def __init__(self, log_level: str = "INFO", log_file: str = None):
        """
        Initialize the pipeline.
        
        Args:
            log_level: Logging level for the pipeline.
            log_file: Optional log file path.
        """
        self.logger = setup_logging(log_level, log_file)
        self.ingester = EMRDataIngester()
        self.unifier = SchemaUnifier()
        self.processor = ResubmissionProcessor()
        
        self.pipeline_stats = {}
        self.start_time = None
        self.end_time = None
    
    def validate_prerequisites(self) -> bool:
        """
        Validate that all required input files exist.
        
        Returns:
            True if all prerequisites are met, False otherwise.
        """
        self.logger.info("Validating pipeline prerequisites...")
        
        prerequisites_met = True
        
        # Check input files
        if not validate_file_exists(EMR_ALPHA_FILE, "EMR Alpha CSV file"):
            prerequisites_met = False
        
        if not validate_file_exists(EMR_BETA_FILE, "EMR Beta JSON file"):
            prerequisites_met = False
        
        # Ensure output directory exists
        try:
            Path(OUTPUT_FILE).parent.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"Output directory ready: {Path(OUTPUT_FILE).parent}")
        except Exception as e:
            self.logger.error(f"Failed to create output directory: {e}")
            prerequisites_met = False
        
        if prerequisites_met:
            self.logger.info("✅ All prerequisites met")
        else:
            self.logger.error("❌ Prerequisites not met - pipeline cannot continue")
        
        return prerequisites_met
    
    def run_data_ingestion(self) -> list:
        """
        Execute data ingestion step.
        
        Returns:
            List of DataFrames with raw data from all sources.
        """
        self.logger.info("=" * 50)
        self.logger.info("STEP 1: DATA INGESTION")
        self.logger.info("=" * 50)
        
        try:
            dataframes = self.ingester.ingest_all_sources()
            self.logger.info(f"✅ Successfully ingested data from {len(dataframes)} sources")
            return dataframes
            
        except Exception as e:
            self.logger.error(f"❌ Data ingestion failed: {e}")
            raise
    
    def run_schema_normalization(self, dataframes: list) -> object:
        """
        Execute schema normalization step.
        
        Args:
            dataframes: List of raw DataFrames.
            
        Returns:
            Unified DataFrame with normalized schema.
        """
        self.logger.info("=" * 50)
        self.logger.info("STEP 2: SCHEMA NORMALIZATION")
        self.logger.info("=" * 50)
        
        try:
            unified_df = self.unifier.normalize_all_sources(dataframes)
            self.logger.info(f"✅ Successfully normalized {len(unified_df)} records")
            
            # Log sample of normalized data
            self.logger.info("Sample normalized records:")
            for i, row in unified_df.head(3).iterrows():
                self.logger.info(f"  Record {i+1}: claim_id={row['claim_id']}, "
                               f"status={row['status']}, source={row['source_system']}")
            
            return unified_df
            
        except Exception as e:
            self.logger.error(f"❌ Schema normalization failed: {e}")
            raise
    
    def run_eligibility_processing(self, unified_df: object) -> tuple:
        """
        Execute eligibility processing step.
        
        Args:
            unified_df: Normalized DataFrame.
            
        Returns:
            Tuple of (eligible_claims_list, eligibility_results).
        """
        self.logger.info("=" * 50)
        self.logger.info("STEP 3: RESUBMISSION ELIGIBILITY PROCESSING")
        self.logger.info("=" * 50)
        
        try:
            # Process all claims for eligibility
            eligibility_results = self.processor.process_claims_batch(unified_df)
            
            # Extract eligible claims in output format
            eligible_claims = self.processor.get_eligible_claims(eligibility_results)
            
            self.logger.info(f"✅ Processed {len(eligibility_results)} claims")
            self.logger.info(f"✅ Found {len(eligible_claims)} eligible for resubmission")
            
            # Log sample eligible claims
            if eligible_claims:
                self.logger.info("Sample eligible claims:")
                for i, claim in enumerate(eligible_claims[:3]):
                    self.logger.info(f"  Eligible {i+1}: {claim['claim_id']} - {claim['resubmission_reason']}")
            
            return eligible_claims, eligibility_results
            
        except Exception as e:
            self.logger.error(f"❌ Eligibility processing failed: {e}")
            raise
    
    def save_outputs(self, eligible_claims: list) -> bool:
        """
        Save pipeline outputs to files.
        
        Args:
            eligible_claims: List of claims eligible for resubmission.
            
        Returns:
            True if successful, False otherwise.
        """
        self.logger.info("=" * 50)
        self.logger.info("STEP 4: SAVING OUTPUTS")
        self.logger.info("=" * 50)
        
        try:
            # Save main output file
            success = save_json_output(eligible_claims, OUTPUT_FILE)
            
            if success:
                self.logger.info(f"✅ Saved {len(eligible_claims)} eligible claims to {OUTPUT_FILE}")
                
                # Save rejection log file
                rejected_claims = self.processor.get_rejected_claims()
                rejection_file = OUTPUT_FILE.replace('.json', '_rejections.json')
                if rejected_claims:
                    save_json_output(rejected_claims, rejection_file)
                    self.logger.info(f"✅ Saved {len(rejected_claims)} rejected claims to {rejection_file}")
                
                # Save rejection summary
                rejection_summary = self.processor.get_rejection_summary()
                rejection_summary_file = OUTPUT_FILE.replace('.json', '_rejection_summary.json')
                save_json_output([rejection_summary], rejection_summary_file)
                self.logger.info(f"✅ Saved rejection analysis to {rejection_summary_file}")
                
                # Also save pipeline summary
                summary_file = OUTPUT_FILE.replace('.json', '_summary.json')
                pipeline_summary = create_pipeline_summary(
                    self.get_combined_stats(), 
                    eligible_claims,
                    self.get_runtime_seconds()
                )
                save_json_output([pipeline_summary], summary_file)
                self.logger.info(f"✅ Saved pipeline summary to {summary_file}")
                
                return True
            else:
                self.logger.error("❌ Failed to save output files")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Error saving outputs: {e}")
            return False
    
    def get_combined_stats(self) -> dict:
        """
        Combine statistics from all pipeline components.
        
        Returns:
            Combined statistics dictionary.
        """
        combined_stats = {}
        
        # Add ingestion stats
        combined_stats.update(self.ingester.get_ingestion_stats())
        
        # Add normalization stats
        combined_stats.update(self.unifier.get_normalization_stats())
        
        # Add processing stats
        combined_stats.update(self.processor.get_processing_stats())
        
        return combined_stats
    
    def get_runtime_seconds(self) -> float:
        """Get pipeline runtime in seconds."""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0
    
    def run(self) -> bool:
        """
        Execute the complete claim resubmission pipeline.
        
        Returns:
            True if pipeline completed successfully, False otherwise.
        """
        self.start_time = time.time()
        
        try:
            print_pipeline_header()
            self.logger.info("🚀 Starting Healthcare Claim Resubmission Pipeline")
            
            # Validate prerequisites
            if not self.validate_prerequisites():
                return False
            
            # Step 1: Data Ingestion
            dataframes = self.run_data_ingestion()
            
            # Step 2: Schema Normalization
            unified_df = self.run_schema_normalization(dataframes)
            
            # Step 3: Eligibility Processing
            eligible_claims, eligibility_results = self.run_eligibility_processing(unified_df)
            
            # Step 4: Save Outputs
            if not self.save_outputs(eligible_claims):
                return False
            
            # Final statistics and summary
            self.end_time = time.time()
            combined_stats = self.get_combined_stats()
            
            self.logger.info("=" * 50)
            self.logger.info("PIPELINE EXECUTION COMPLETE")
            self.logger.info("=" * 50)
            
            # Print formatted statistics
            stats_summary = format_processing_stats(combined_stats)
            print(stats_summary)
            
            runtime = self.get_runtime_seconds()
            self.logger.info(f"🎉 Pipeline completed successfully in {runtime:.2f} seconds")
            self.logger.info(f"📄 Results saved to: {OUTPUT_FILE}")
            
            return True
            
        except Exception as e:
            self.end_time = time.time()
            self.logger.error(f"💥 Pipeline failed: {e}")
            self.logger.exception("Full error traceback:")
            return False


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Healthcare Claim Resubmission Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py                                    # Run with default settings
    python main.py --log-level DEBUG                  # Run with debug logging
    python main.py --log-file pipeline.log           # Save logs to file
    python main.py --log-level DEBUG --log-file pipeline.log  # Both options
        """
    )
    
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Set the logging level (default: INFO)'
    )
    
    parser.add_argument(
        '--log-file',
        type=str,
        help='Optional log file path (default: console only)'
    )
    
    return parser.parse_args()


def main():
    """Main entry point for the pipeline."""
    try:
        # Parse command line arguments
        args = parse_arguments()
        
        # Initialize and run pipeline
        pipeline = ClaimResubmissionPipeline(
            log_level=args.log_level,
            log_file=args.log_file
        )
        
        success = pipeline.run()
        
        # Exit with appropriate code
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n🛑 Pipeline interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"💥 Critical error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()