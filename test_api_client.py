#!/usr/bin/env python3
"""
Test client for the Healthcare Claim Resubmission API

Demonstrates various API endpoints and functionality.
Run this after starting the API server.

Usage:
    python test_api_client.py
"""

import json
import requests
import time
from typing import Dict, List

# API Configuration
API_BASE_URL = "http://localhost:8000"
API_TIMEOUT = 30

class ClaimAPIClient:
    """Client for testing the Claim Resubmission API."""
    
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url
        self.session = requests.Session()
    
    def health_check(self) -> Dict:
        """Test the health check endpoint."""
        print("🔍 Testing health check...")
        try:
            response = self.session.get(f"{self.base_url}/health", timeout=API_TIMEOUT)
            response.raise_for_status()
            result = response.json()
            print(f"✅ Health check: {result['status']}")
            return result
        except Exception as e:
            print(f"❌ Health check failed: {e}")
            return {}
    
    def get_sample_data(self) -> Dict:
        """Get sample data from the API."""
        print("📋 Getting sample data...")
        try:
            response = self.session.get(f"{self.base_url}/sample-data", timeout=API_TIMEOUT)
            response.raise_for_status()
            result = response.json()
            print(f"✅ Retrieved {len(result['sample_claims'])} sample claims")
            return result
        except Exception as e:
            print(f"❌ Failed to get sample data: {e}")
            return {}
    
    def process_claims_batch(self, claims: List[Dict], include_rejections: bool = True) -> Dict:
        """Test batch claim processing."""
        print(f"⚙️ Processing {len(claims)} claims...")
        try:
            payload = {
                "claims": claims,
                "include_rejections": include_rejections
            }
            
            response = self.session.post(
                f"{self.base_url}/process-claims",
                json=payload,
                timeout=API_TIMEOUT
            )
            response.raise_for_status()
            result = response.json()
            
            stats = result.get('stats', {})
            print(f"✅ Processing complete:")
            print(f"   • Total claims: {stats.get('total_claims_processed', 0)}")
            print(f"   • Eligible: {stats.get('eligible_claims', 0)}")
            print(f"   • Rejected: {stats.get('ineligible_claims', 0)}")
            print(f"   • Time: {stats.get('processing_time_seconds', 0):.3f}s")
            
            return result
            
        except Exception as e:
            print(f"❌ Batch processing failed: {e}")
            return {}
    
    def upload_csv_test(self, csv_content: str) -> Dict:
        """Test CSV file upload."""
        print("📄 Testing CSV upload...")
        try:
            files = {'file': ('test_claims.csv', csv_content, 'text/csv')}
            params = {'include_rejections': True}
            
            response = self.session.post(
                f"{self.base_url}/upload-csv",
                files=files,
                params=params,
                timeout=API_TIMEOUT
            )
            response.raise_for_status()
            result = response.json()
            
            stats = result.get('stats', {})
            print(f"✅ CSV upload successful:")
            print(f"   • Eligible claims: {stats.get('eligible_claims', 0)}")
            
            return result
            
        except Exception as e:
            print(f"❌ CSV upload failed: {e}")
            return {}
    
    def upload_json_test(self, json_data: List[Dict]) -> Dict:
        """Test JSON file upload."""
        print("📄 Testing JSON upload...")
        try:
            json_content = json.dumps(json_data, indent=2)
            files = {'file': ('test_claims.json', json_content, 'application/json')}
            params = {'include_rejections': True}
            
            response = self.session.post(
                f"{self.base_url}/upload-json", 
                files=files,
                params=params,
                timeout=API_TIMEOUT
            )
            response.raise_for_status()
            result = response.json()
            
            stats = result.get('stats', {})
            print(f"✅ JSON upload successful:")
            print(f"   • Eligible claims: {stats.get('eligible_claims', 0)}")
            
            return result
            
        except Exception as e:
            print(f"❌ JSON upload failed: {e}")
            return {}
    
    def test_async_processing(self, claims: List[Dict]) -> Dict:
        """Test asynchronous file processing."""
        print("🔄 Testing async processing...")
        try:
            # Create CSV content
            csv_content = "claim_id,patient_id,procedure_code,denial_reason,submitted_at,status\n"
            for claim in claims:
                csv_content += f"{claim['claim_id']},{claim['patient_id']},{claim['procedure_code']},{claim['denial_reason']},{claim['submitted_at']},{claim['status']}\n"
            
            # Start async job
            files = {'file': ('async_test.csv', csv_content, 'text/csv')}
            response = self.session.post(
                f"{self.base_url}/process-file-async",
                files=files,
                timeout=API_TIMEOUT
            )
            response.raise_for_status()
            job_info = response.json()
            job_id = job_info['job_id']
            
            print(f"✅ Started async job: {job_id}")
            
            # Poll for completion
            max_polls = 10
            for i in range(max_polls):
                time.sleep(1)
                status_response = self.session.get(f"{self.base_url}/job-status/{job_id}")
                status_response.raise_for_status()
                status = status_response.json()
                
                print(f"   Status: {status['status']} ({status['progress']*100:.1f}%) - {status['message']}")
                
                if status['status'] in ['completed', 'failed']:
                    break
            
            return status
            
        except Exception as e:
            print(f"❌ Async processing failed: {e}")
            return {}


def run_comprehensive_test():
    """Run a comprehensive test of all API endpoints."""
    print("🚀 Starting Healthcare Claim Resubmission API Tests")
    print("=" * 60)
    
    client = ClaimAPIClient()
    
    # Test 1: Health Check
    health = client.health_check()
    if not health:
        print("❌ API is not healthy. Make sure the server is running.")
        return
    
    print()
    
    # Test 2: Get Sample Data
    sample_data = client.get_sample_data()
    if not sample_data:
        print("❌ Could not get sample data")
        return
    
    sample_claims = sample_data['sample_claims']
    print()
    
    # Test 3: Batch Processing
    batch_result = client.process_claims_batch(sample_claims)
    print()
    
    # Test 4: CSV Upload
    csv_content = """claim_id,patient_id,procedure_code,denial_reason,submitted_at,status
CSV001,P200,99213,Missing modifier,2025-07-01,denied
CSV002,P201,99214,Prior auth required,2025-07-05,denied
CSV003,,99215,Authorization expired,2025-07-10,denied"""
    
    csv_result = client.upload_csv_test(csv_content)
    print()
    
    # Test 5: JSON Upload
    json_test_data = [
        {
            "claim_id": "JSON001",
            "patient_id": "P300", 
            "procedure_code": "99213",
            "denial_reason": "Incorrect NPI",
            "status": "denied",
            "submitted_at": "2025-07-01"
        },
        {
            "claim_id": "JSON002",
            "patient_id": "P301",
            "procedure_code": "99214", 
            "denial_reason": "Missing modifier",
            "status": "denied",
            "submitted_at": "2025-07-03"
        }
    ]
    
    json_result = client.upload_json_test(json_test_data)
    print()
    
    # Test 6: Async Processing
    async_result = client.test_async_processing(sample_claims)
    print()
    
    # Summary
    print("🎉 API Testing Complete!")
    print("=" * 60)
    
    total_tests = 6
    passed_tests = sum([
        1 if health else 0,
        1 if sample_data else 0,
        1 if batch_result else 0,
        1 if csv_result else 0,
        1 if json_result else 0,
        1 if async_result else 0
    ])
    
    print(f"✅ Tests passed: {passed_tests}/{total_tests}")
    
    if passed_tests == total_tests:
        print("🎊 All tests passed! API is working perfectly!")
        
        # Show sample results
        if batch_result and batch_result.get('eligible_claims'):
            print("\n📋 Sample Eligible Claims:")
            for claim in batch_result['eligible_claims'][:2]:
                print(f"   • {claim['claim_id']}: {claim['recommended_changes']}")
    else:
        print("⚠️ Some tests failed. Check the server logs.")


if __name__ == "__main__":
    try:
        run_comprehensive_test()
    except KeyboardInterrupt:
        print("\n🛑 Testing interrupted by user")
    except Exception as e:
        print(f"💥 Critical error during testing: {e}")