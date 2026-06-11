import json
import requests
import os
import csv
import argparse
from datetime import datetime, timezone
from typing import Dict, List

# === ENV CONFIGURATION ===

API_TOKEN = os.getenv("SNYK_TOKEN")
INPUT_FILE = os.getenv("SNYK_IMPORT_INPUT_FILE", "gh_import_template.json")
LOG_FILE = os.getenv("SNYK_REPO_LOG_FILE", "repo_import_log.csv")

# === VALIDATE CONFIG ===

if not API_TOKEN:
    print("❌ Missing required environment variable: SNYK_TOKEN")
    exit(1)

# === FUNCTIONS ===

def get_org_map(api_token: str) -> Dict[str, str]:
    base_url = "https://api.snyk.io"
    url = "/rest/orgs?version=2024-10-14&limit=100"
    headers = {"Authorization": f"token {api_token}"}
    org_map = {}

    while url:
        response = requests.get(base_url + url, headers=headers)
        response.raise_for_status()
        data = response.json()

        for org in data.get("data", []):
            name = org["attributes"]["name"].strip().lower()
            org_map[name] = org["id"]

        url = data.get("links", {}).get("next")

    return org_map



def get_integration_id(api_token: str, org_id: str, integration_type: str) -> str:
    url = f"https://api.snyk.io/v1/org/{org_id}/integrations"
    headers = {"Authorization": f"token {api_token}"}
    response = requests.get(url, headers=headers)
    response.raise_for_status()
    data = response.json()
    return data.get(integration_type)

def get_existing_targets(api_token: str, org_id: str) -> List[str]:
    headers = {"Authorization": f"token {api_token}"}
    base_url = "https://api.snyk.io"
    url = f"{base_url}/rest/orgs/{org_id}/targets?version=2024-10-15&exclude_empty=false"
    targets = []

    while url:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()

        targets += [t["attributes"]["display_name"].strip().lower()
                    for t in data.get("data", [])]

        next_rel = data.get("links", {}).get("next")
        url = base_url + next_rel if next_rel else None

    return targets


def import_repo(api_token: str, org_id: str, integration_id: str, owner: str, repo_name: str, branch: str) -> (int, str):
    url = f"https://api.snyk.io/v1/org/{org_id}/integrations/{integration_id}/import"
    headers = {
        "Authorization": f"token {api_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "target": {
            "owner": owner,
            "name": repo_name,
            "branch": branch
        }
    }
    response = requests.post(url, headers=headers, json=payload)
    return response.status_code, response.text

def write_log_entry(log_path: str, data: Dict):
    file_exists = os.path.isfile(log_path)
    with open(log_path, mode="a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=data.keys())
        if not file_exists:
            writer.writeheader()
        writer.writerow(data)

def run_imports(repo_list: List[Dict], api_token: str, dry_run: bool, skip_imported: bool):
    org_map = get_org_map(api_token)

    for entry in repo_list:
        org_name = entry["org_name"]
        normalized_name = org_name.strip().lower()
        timestamp = datetime.now(timezone.utc).isoformat()
        repo_name = entry["repo_name"].strip()
        owner = entry["owner"].strip()
        branch = entry.get("branch", "main")
        integration_type = entry.get("integration_type", "github-cloud-app")

        if normalized_name not in org_map:
            print(f"❌ Org not found: {org_name}")
            continue

        org_id = org_map[normalized_name]
        try:
            integration_id = get_integration_id(api_token, org_id, integration_type)
            if not integration_id:
                print(f"❌ Integration '{integration_type}' not found for org {org_name}")
                continue

            existing_targets = get_existing_targets(api_token, org_id)
            full_target_name = f"{owner}/{repo_name}".lower()
            if skip_imported and full_target_name in existing_targets:
                print(f"⚠️ Skipped import — already exists in org {org_name}: {full_target_name}")
                status = "skipped - already imported"
                write_log_entry(LOG_FILE, {
                    "org_name": org_name,
                    "org_id": org_id,
                    "repo_name": repo_name,
                    "status": status,
                    "timestamp": timestamp
                })
                continue

            if dry_run:
                print(f"⚙️ [Dry-run] Would import: {repo_name} to org {org_name}")
                status = "dry-run"
            else:
                code, text = import_repo(api_token, org_id, integration_id, owner, repo_name, branch)
                if code == 201:
                    print(f"✅ Imported {repo_name} into org {org_name}")
                    status = "imported"
                else:
                    print(f"❌ Failed to import {repo_name} (HTTP {code}): {text}")
                    status = f"error {code}"

            write_log_entry(LOG_FILE, {
                "org_name": org_name,
                "org_id": org_id,
                "repo_name": repo_name,
                "status": status,
                "timestamp": timestamp
            })

        except Exception as e:
            print(f"❌ Exception during import of {repo_name}: {e}")

def main():
    parser = argparse.ArgumentParser(description="Snyk GitHub Repo Importer")
    parser.add_argument("--dry-run", action="store_true", help="Preview without importing")
    parser.add_argument("--skip-imported", action="store_true", help="Skip importing repos that already exist (strict match)")
    args = parser.parse_args()

    try:
        with open(INPUT_FILE, "r") as f:
            repo_list = json.load(f)
    except FileNotFoundError:
        print(f"❌ Input file not found: {INPUT_FILE}")
        return

    run_imports(repo_list, API_TOKEN, args.dry_run, args.skip_imported)

if __name__ == "__main__":
    main()
