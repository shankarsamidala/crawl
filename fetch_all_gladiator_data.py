"""
Fetch data from all gladiator endpoints and save to one file
Remove AmbitionBox related data
"""

import requests
import json
import time

# Load unique endpoints
with open('unique_gladiator_endpoints.json', 'r') as f:
    data = json.load(f)

endpoints = data['urls']

print(f"Fetching data from {len(endpoints)} gladiator endpoints...\n")

all_results = []

for i, url in enumerate(endpoints, 1):
    print(f"[{i}/{len(endpoints)}] {url}")

    try:
        response = requests.get(url, timeout=15)

        if response.status_code == 200:
            json_data = response.json()

            # Remove AmbitionBox data
            if 'data' in json_data:
                for job in json_data['data']:
                    # Remove ambitionBoxInfo from companyData
                    if 'companyData' in job and 'ambitionBoxInfo' in job['companyData']:
                        del job['companyData']['ambitionBoxInfo']

            result = {
                "endpoint": url,
                "status": "success",
                "status_code": response.status_code,
                "data": json_data
            }

            jobs_count = len(json_data.get('data', [])) if 'data' in json_data else 0
            print(f"  ✓ Success - {jobs_count} jobs")

        else:
            result = {
                "endpoint": url,
                "status": "failed",
                "status_code": response.status_code,
                "error": response.text[:200]
            }
            print(f"  ✗ Failed - Status {response.status_code}")

        all_results.append(result)
        time.sleep(0.5)  # Rate limit

    except Exception as e:
        result = {
            "endpoint": url,
            "status": "error",
            "error": str(e)
        }
        all_results.append(result)
        print(f"  ✗ Error: {e}")

print(f"\n{'='*80}")
print(f"Completed: {len(all_results)} endpoints")
print(f"{'='*80}\n")

# Calculate statistics
success = sum(1 for r in all_results if r['status'] == 'success')
failed = sum(1 for r in all_results if r['status'] != 'success')
total_jobs = sum(len(r.get('data', {}).get('data', [])) for r in all_results if r['status'] == 'success')

print(f"Success: {success}")
print(f"Failed: {failed}")
print(f"Total jobs fetched: {total_jobs}")

# Save all data to one file
output = {
    "total_endpoints": len(endpoints),
    "successful": success,
    "failed": failed,
    "total_jobs": total_jobs,
    "results": all_results
}

with open('all_gladiator_responses.json', 'w') as f:
    json.dump(output, f, indent=2)

print(f"\nSaved all responses to all_gladiator_responses.json")
