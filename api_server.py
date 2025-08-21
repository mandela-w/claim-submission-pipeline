#!/usr/bin/env python3
"""
FastAPI Web Server for Healthcare Claim Resubmission Pipeline

Provides REST API endpoints for:
- Uploading CSV/JSON claim data
- Processing claims for resubmission eligibility  
- Downloading results and rejection logs
- Health checks and pipeline status

Usage:
    uvicorn api_server:app --reload --host 0.0.0.0 --port 8000
"""

import io
import json
import logging
import pandas as pd
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Union

from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Import our pipeline components
import sys
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.data_ingestion import EMRDataIngester
from src.schema_normalizer import SchemaUnifier  
from src.business_logic import ResubmissionProcessor
from src.utils import setup_logging

# Configure logging
setup_logging("INFO")
logger = logging.getLogger(__name__)

# FastAPI app initialization
app = FastAPI(
    title="Healthcare Claim Resubmission API",
    description="REST API for processing insurance claims and identifying resubmission candidates",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Enable CORS for web browser access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic Models for API requests/responses
class HealthCheckResponse(BaseModel):
    """Health check response model."""
    status: str = "healthy"
    timestamp: str
    version: str = "1.0.0"
    pipeline_components: Dict[str, str]


class ClaimData(BaseModel):
    """Individual claim data model."""
    claim_id: str = Field(..., description="Unique claim identifier")
    patient_id: Optional[str] = Field(None, description="Patient identifier")
    procedure_code: str = Field(..., description="Medical procedure code")
    denial_reason: Optional[str] = Field(None, description="Reason for claim denial")
    status: str = Field(..., description="Claim status (approved/denied)")
    submitted_at: str = Field(..., description="Submission date (YYYY-MM-DD)")
    source_system: str = Field("api", description="Source EMR system identifier")


class ClaimBatchRequest(BaseModel):
    """Batch claim processing request model."""
    claims: List[ClaimData] = Field(..., description="List of claims to process")
    include_rejections: bool = Field(True, description="Include detailed rejection log")


class EligibleClaim(BaseModel):
    """Eligible claim response model."""
    claim_id: str
    resubmission_reason: str
    source_system: str
    recommended_changes: str


class ProcessingStats(BaseModel):
    """Processing statistics model."""
    total_claims_processed: int
    eligible_claims: int
    ineligible_claims: int
    processing_time_seconds: float
    classification_stats: Dict[str, int]


class ClaimProcessingResponse(BaseModel):
    """Claim processing response model."""
    success: bool
    eligible_claims: List[EligibleClaim]
    stats: ProcessingStats
    rejected_claims: Optional[List[Dict]] = None
    message: str


class PipelineJobStatus(BaseModel):
    """Pipeline job status model."""
    job_id: str
    status: str  # pending, processing, completed, failed
    started_at: str
    completed_at: Optional[str] = None
    progress: float  # 0.0 to 1.0
    message: str


# Global storage for background jobs (in production, use Redis/database)
active_jobs: Dict[str, PipelineJobStatus] = {}


class ClaimPipelineAPI:
    """API wrapper for the claim resubmission pipeline."""
    
    def __init__(self):
        self.ingester = EMRDataIngester()
        self.unifier = SchemaUnifier()
        self.processor = ResubmissionProcessor()
    
    def process_dataframe(self, df: pd.DataFrame, include_rejections: bool = True) -> Dict:
        """Process a DataFrame of claims through the pipeline."""
        start_time = time.time()
        
        try:
            # Determine appropriate source system based on data format
            source_system = self._detect_source_system(df)
            
            # Ensure source_system column is set
            if 'source_system' not in df.columns:
                df['source_system'] = source_system
            
            # Step 1: Schema normalization (skip ingestion since we have DataFrame)
            logger.info(f"Processing {len(df)} claims via API (detected as {source_system})")
            
            # Create a list of DataFrames for the unifier
            dataframes = [df]
            unified_df = self.unifier.normalize_all_sources(dataframes)
            
            # Step 2: Eligibility processing
            eligibility_results = self.processor.process_claims_batch(unified_df)
            eligible_claims = self.processor.get_eligible_claims(eligibility_results)
            
            # Step 3: Gather statistics
            processing_time = time.time() - start_time
            stats = self.processor.get_processing_stats()
            
            result = {
                "success": True,
                "eligible_claims": eligible_claims,
                "stats": {
                    "total_claims_processed": stats.get("total_claims_processed", 0),
                    "eligible_claims": stats.get("eligible_claims", 0),
                    "ineligible_claims": stats.get("ineligible_claims", 0),
                    "processing_time_seconds": round(processing_time, 3),
                    "classification_stats": {
                        "retryable_count": stats.get("retryable_count", 0),
                        "non_retryable_count": stats.get("non_retryable_count", 0),
                        "unknown_count": stats.get("unknown_count", 0),
                        "llm_classifications": stats.get("llm_classifications", 0)
                    }
                },
                "message": f"Successfully processed {len(df)} claims in {processing_time:.2f} seconds"
            }
            
            # Include rejection details if requested
            if include_rejections:
                result["rejected_claims"] = self.processor.get_rejected_claims()
            
            return result
            
        except Exception as e:
            logger.error(f"Error processing claims: {e}")
            return {
                "success": False,
                "eligible_claims": [],
                "stats": {"total_claims_processed": 0, "eligible_claims": 0, "ineligible_claims": 0, 
                         "processing_time_seconds": 0.0, "classification_stats": {}},
                "rejected_claims": [] if include_rejections else None,
                "message": f"Processing failed: {str(e)}"
            }
    
    def _detect_source_system(self, df: pd.DataFrame) -> str:
        """
        Detect the likely source system based on column names and data structure.
        
        Args:
            df: DataFrame to analyze
            
        Returns:
            Detected source system ('alpha', 'beta', or 'api')
        """
        columns = set(df.columns.str.lower())
        
        # Check for EMR Beta JSON-style columns
        if 'id' in columns and 'member' in columns and ('error_msg' in columns or 'code' in columns):
            return 'beta'
        
        # Check for EMR Alpha CSV-style columns  
        elif 'claim_id' in columns and 'patient_id' in columns and 'denial_reason' in columns:
            return 'alpha'
        
        # If it has standard unified schema fields, treat as API
        elif all(field.lower() in columns for field in ['claim_id', 'procedure_code', 'status']):
            return 'api'
        
        # Default to API for unknown formats
        else:
            logger.warning(f"Unknown data format with columns: {columns}. Defaulting to 'api'")
            return 'api'


# Initialize pipeline API
pipeline_api = ClaimPipelineAPI()


# API Endpoints
@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the web frontend directly."""
    try:
        with open("web_frontend.html", "r", encoding="utf-8") as f:
            html_content = f.read()
        return HTMLResponse(content=html_content)
    except FileNotFoundError:
        return HTMLResponse(content="""
        <html><body>
        <h1>Healthcare Claim Resubmission API</h1>
        <p>API is running! Visit <a href="/docs">/docs</a> for API documentation.</p>
        <p>Web frontend file not found. Make sure 'web_frontend.html' exists in the same directory.</p>
        </body></html>
        """)


@app.get("/api-info", response_model=Dict[str, str])
async def api_info():
    """API information endpoint."""
    return {
        "message": "Healthcare Claim Resubmission API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "frontend": "/"
    }


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """Health check endpoint."""
    return HealthCheckResponse(
        timestamp=datetime.now().isoformat(),
        pipeline_components={
            "data_ingestion": "operational",
            "schema_normalizer": "operational", 
            "business_logic": "operational",
            "classifier": "operational"
        }
    )


@app.post("/process-claims", response_model=ClaimProcessingResponse)
async def process_claims_batch(request: ClaimBatchRequest):
    """
    Process a batch of claims for resubmission eligibility.
    
    **Parameters:**
    - **claims**: List of claim objects with required fields
    - **include_rejections**: Whether to include detailed rejection log
    
    **Returns:**
    - List of eligible claims for resubmission
    - Processing statistics
    - Optional rejection details
    """
    try:
        # Convert Pydantic models to DataFrame
        claims_data = [claim.dict() for claim in request.claims]
        df = pd.DataFrame(claims_data)
        
        # Validate required fields
        required_fields = ['claim_id', 'procedure_code', 'status', 'submitted_at']
        missing_fields = [field for field in required_fields if field not in df.columns]
        if missing_fields:
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required fields: {missing_fields}"
            )
        
        # Process through pipeline
        result = pipeline_api.process_dataframe(df, request.include_rejections)
        
        return ClaimProcessingResponse(**result)
        
    except Exception as e:
        logger.error(f"Error in /process-claims: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/upload-csv")
async def upload_csv_file(
    file: UploadFile = File(...),
    include_rejections: bool = True
):
    """
    Upload a CSV file of claims for processing.
    
    **Parameters:**
    - **file**: CSV file with claim data
    - **include_rejections**: Whether to include rejection details
    
    **CSV Format:**
    - claim_id,patient_id,procedure_code,denial_reason,submitted_at,status
    """
    try:
        # Validate file type
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="File must be a CSV")
        
        # Read CSV content
        content = await file.read()
        df = pd.read_csv(io.StringIO(content.decode('utf-8')))
        
        if df.empty:
            raise HTTPException(status_code=400, detail="CSV file is empty")
        
        # Process through pipeline
        result = pipeline_api.process_dataframe(df, include_rejections)
        
        return JSONResponse(content=result)
        
    except pd.errors.EmptyDataError:
        raise HTTPException(status_code=400, detail="CSV file is empty or malformed")
    except Exception as e:
        logger.error(f"Error in /upload-csv: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/upload-json")
async def upload_json_file(
    file: UploadFile = File(...),
    include_rejections: bool = True
):
    """
    Upload a JSON file of claims for processing.
    
    **Parameters:**
    - **file**: JSON file with array of claim objects
    - **include_rejections**: Whether to include rejection details
    """
    try:
        # Validate file type
        if not file.filename.endswith('.json'):
            raise HTTPException(status_code=400, detail="File must be a JSON")
        
        # Read JSON content
        content = await file.read()
        data = json.loads(content.decode('utf-8'))
        
        # Convert to DataFrame
        if isinstance(data, list):
            df = pd.DataFrame(data)
        elif isinstance(data, dict):
            df = pd.DataFrame([data])
        else:
            raise HTTPException(status_code=400, detail="JSON must contain array of objects or single object")
        
        if df.empty:
            raise HTTPException(status_code=400, detail="JSON file contains no valid records")
        
        # Process through pipeline
        result = pipeline_api.process_dataframe(df, include_rejections)
        
        return JSONResponse(content=result)
        
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON format")
    except Exception as e:
        logger.error(f"Error in /upload-json: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/process-file-async")
async def process_file_async(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    include_rejections: bool = True
):
    """
    Start asynchronous processing of uploaded file.
    Returns job ID for status tracking.
    """
    try:
        # Generate job ID
        job_id = f"job_{int(time.time())}_{len(active_jobs)}"
        
        # Initialize job status
        job_status = PipelineJobStatus(
            job_id=job_id,
            status="pending",
            started_at=datetime.now().isoformat(),
            progress=0.0,
            message="Job queued for processing"
        )
        active_jobs[job_id] = job_status
        
        # Add background task
        background_tasks.add_task(
            process_file_background, 
            job_id, 
            file, 
            include_rejections
        )
        
        return {"job_id": job_id, "message": "Processing started", "status_url": f"/job-status/{job_id}"}
        
    except Exception as e:
        logger.error(f"Error starting async job: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def process_file_background(job_id: str, file: UploadFile, include_rejections: bool):
    """Background task for file processing."""
    try:
        # Update status
        active_jobs[job_id].status = "processing"
        active_jobs[job_id].progress = 0.1
        active_jobs[job_id].message = "Reading file..."
        
        # Read file
        content = await file.read()
        active_jobs[job_id].progress = 0.3
        
        if file.filename.endswith('.csv'):
            df = pd.read_csv(io.StringIO(content.decode('utf-8')))
        elif file.filename.endswith('.json'):
            data = json.loads(content.decode('utf-8'))
            df = pd.DataFrame(data if isinstance(data, list) else [data])
        else:
            raise ValueError("Unsupported file type")
        
        active_jobs[job_id].progress = 0.5
        active_jobs[job_id].message = "Processing claims..."
        
        # Process through pipeline
        result = pipeline_api.process_dataframe(df, include_rejections)
        
        # Update completion status
        active_jobs[job_id].status = "completed"
        active_jobs[job_id].progress = 1.0
        active_jobs[job_id].completed_at = datetime.now().isoformat()
        active_jobs[job_id].message = f"Completed: {result['stats']['eligible_claims']} eligible claims found"
        
        # Store result (in production, save to database)
        active_jobs[job_id].result = result
        
    except Exception as e:
        active_jobs[job_id].status = "failed"
        active_jobs[job_id].message = f"Error: {str(e)}"
        logger.error(f"Background job {job_id} failed: {e}")


@app.get("/job-status/{job_id}")
async def get_job_status(job_id: str):
    """Get status of asynchronous processing job."""
    if job_id not in active_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = active_jobs[job_id]
    response = job.dict()
    
    # Include result if completed
    if job.status == "completed" and hasattr(job, 'result'):
        response['result'] = job.result
    
    return response


@app.get("/jobs")
async def list_jobs():
    """List all processing jobs."""
    return {
        "active_jobs": len([j for j in active_jobs.values() if j.status in ["pending", "processing"]]),
        "completed_jobs": len([j for j in active_jobs.values() if j.status == "completed"]),
        "jobs": list(active_jobs.keys())
    }


@app.get("/sample-data")
async def get_sample_data():
    """Get sample claim data for testing the API."""
    sample_claims = [
        {
            "claim_id": "API001", 
            "patient_id": "P100",
            "procedure_code": "99213",
            "denial_reason": "Missing modifier",
            "status": "denied",
            "submitted_at": "2025-07-01"
        },
        {
            "claim_id": "API002",
            "patient_id": "P101", 
            "procedure_code": "99214",
            "denial_reason": "Incorrect NPI",
            "status": "denied",
            "submitted_at": "2025-07-05"
        },
        {
            "claim_id": "API003",
            "patient_id": "P102",
            "procedure_code": "99215", 
            "denial_reason": "Authorization expired",
            "status": "denied",
            "submitted_at": "2025-07-10"
        }
    ]
    
    return {
        "sample_claims": sample_claims,
        "usage": "POST /process-claims with this data",
        "csv_format": "claim_id,patient_id,procedure_code,denial_reason,submitted_at,status"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)