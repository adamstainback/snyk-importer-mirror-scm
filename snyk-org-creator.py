import json
import requests
import os
import csv
import argparse
from datetime import datetime, timezone
from typing import Dict, List

# === ENV CONFIGURATION ===

API_TOKEN = os.getenv("SNYK_TOKEN")
GROUP_ID = os.getenv("SNYK_GROUP_ID")
SOURCE_ORG_ID = os.getenv("SNYK_SOURCE_ORG_ID")
INPUT_FILE = os.getenv("SNYK_IMPORT_INPUT_FILE", "gh_import_template.json")
LOG_FILE = os.getenv("SNYK_ORG_LOG_FILE", "org_import_log.csv")

# === VALIDATE CONFIG ===

required_vars = {
    "SNYK_TOKEN": API_TOKEN,
    "SNYK_GROUP_ID": GROUP_ID,
    "SNYK_SOURCE_ORG_ID": SOURCE_ORG_ID,
}

missing = [var for var, val in required_vars.items() if not val]
if missing:
    print(f"❌ Missing required environment variables: {', '.join(missing)}")
    exit(1)

# === FUNCTIONS ===

def get_existing_orgs(api_token: str) -> Dict[str, str]:
    headers = {"Authorization": f"token {api_token}"}
    base_url = "https://api.snyk.io"
    url = "/rest/orgs?version=2024-10-14&limit=100"
    existing_orgs = {}

    while url:
        response = requests.get(base_url + url, headers=headers)
        response.raise_for_status()
        data = response.json()

        for org in data.get("data", []):
            name = org["attributes"]["name"].strip().lower()
            org_id = org["id"]
            existing_orgs[name] = org_id

        # Get the next relative path, if any
        url = data.get("links", {}).get("next")

    return existing_orgs


def create_org(api_token: str, group_id: str, source_org_id: str, org_name: str) -> str:
    headers = {
        "Authorization": f"token {api_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "name": org_name,
        "groupId": group_id,
        "sourceOrgId": source_org_id
    }
    url = "https://api.snyk.io/v1/org"
    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()
    return response.json()["id"]

def write_log_entry(log_path: str, data: Dict):
    file_exists = os.path.isfile(log_path)
    with open(log_path, mode="a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=data.keys())
        if not file_exists:
            writer.writeheader()
        writer.writerow(data)

def run_org_sync_optimized(repo_list: List[Dict], api_token: str, group_id: str, source_org_id: str, dry_run: bool):
    try:
        if dry_run:
            print("\n🔍 DRY-RUN MODE ENABLED — No changes will be made to Snyk\n")

        existing_orgs = get_existing_orgs(api_token)
        print("✅ Existing orgs fetched")


        unique_orgs = sorted(set(entry["org_name"].strip() for entry in repo_list), key=str.lower)

        for org_name in unique_orgs:
            normalized_name = org_name.strip().lower()
            timestamp = datetime.now(timezone.utc).isoformat()

            if normalized_name not in existing_orgs:
                print(f"🛠 Creating org: {org_name}")
                if dry_run:
                    print(f"⚙️ [Dry-run] Would create org: {org_name}")
                    log_status = "dry-run"
                    org_id = "N/A"
                else:
                    org_id = create_org(api_token, group_id, source_org_id, org_name)
                    print(f"✅ Created org: {org_name} (ID: {org_id})")
                    log_status = "created"
                    existing_orgs[normalized_name] = org_id

                write_log_entry(LOG_FILE, {
                    "org_name": org_name,
                    "org_id": org_id,
                    "status": log_status,
                    "timestamp": timestamp
                })
            else:
                print(f"⚠️ Org already exists: {org_name} (ID: {existing_orgs[normalized_name]})")
                write_log_entry(LOG_FILE, {
                    "org_name": org_name,
                    "org_id": existing_orgs[normalized_name],
                    "status": "skipped - exists",
                    "timestamp": timestamp
                })

    except Exception as e:
        print("❌ Error during org sync:", str(e))

# === ENTRY POINT ===

def main():
    parser = argparse.ArgumentParser(description="Snyk Org Importer (Optimized)")
    parser.add_argument("--dry-run", action="store_true", help="Run without creating anything")
    args = parser.parse_args()

    try:
        with open(INPUT_FILE, "r") as f:
            repo_list = json.load(f)
    except FileNotFoundError:
        print(f"❌ Input file not found: {INPUT_FILE}")
        return

    run_org_sync_optimized(repo_list, API_TOKEN, GROUP_ID, SOURCE_ORG_ID, args.dry_run)

if __name__ == "__main__":
    main()
