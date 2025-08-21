# Healthcare Claim Resubmission Pipeline

## Setup

```bash
pip install -r requirements.txt
```

## Required Data Files

**data/emr_alpha.csv:**

```csv
claim_id,patient_id,procedure_code,denial_reason,submitted_at,status
A123,P001,99213,Missing modifier,2025-07-01,denied
A124,P002,99214,Incorrect NPI,2025-07-10,denied
A125,,99215,Authorization expired,2025-07-05,denied
A126,P003,99381,None,2025-07-15,approved
A127,P004,99401,Prior auth required,2025-07-20,denied
```

**data/emr_beta.json:**

```json
[
  {
    "id": "B987",
    "member": "P010",
    "code": "99213",
    "error_msg": "Incorrect provider type",
    "date": "2025-07-03T00:00:00",
    "status": "denied"
  },
  {
    "id": "B988",
    "member": "P011",
    "code": "99214",
    "error_msg": "Missing modifier",
    "date": "2025-07-09T00:00:00",
    "status": "denied"
  },
  {
    "id": "B989",
    "member": "P012",
    "code": "99215",
    "error_msg": null,
    "date": "2025-07-10T00:00:00",
    "status": "approved"
  },
  {
    "id": "B990",
    "member": null,
    "code": "99401",
    "error_msg": "incorrect procedure",
    "date": "2025-07-01T00:00:00",
    "status": "denied"
  }
]
```

## Running the Pipeline

### Core Pipeline

```bash
# Basic run
python main.py

# Debug mode
python main.py --log-level DEBUG
```

**Output Files:**

- `output/resubmission_candidates.json` - Eligible claims
- `output/resubmission_candidates_rejections.json` - Rejected claims
- `output/resubmission_candidates_summary.json` - Statistics

## API Testing

### 1. Start API Server

```bash
python -m uvicorn api_server:app --reload --host 0.0.0.0 --port 8000
```

### API Documentation

```http://localhost:8000/docs

```

### 2. Test Methods

**Web Interface:**

```bash
# Open in browser
web_frontend.html
```

**Automated Tests:**

```bash
python test_api_client.py
```

### 3. API Endpoints

- `GET /health` - API status
- `GET /docs` - Interactive API docs
- `POST /upload-csv` - Upload CSV file
- `POST /upload-json` - Upload JSON file
- `GET /sample-data` - Get test data

## Expected Results

**Pipeline:** 4 eligible claims from 9 total claims  
**API:** All endpoints return 200 status  
**Web Interface:** File upload and processing works  
**Tests:** All 6 API tests pass
