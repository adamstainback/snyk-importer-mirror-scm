import requests
import os
import json

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_ORG = os.getenv("GITHUB_ORG")
INTEGRATION_TYPE = "github-enterprise"

if not GITHUB_TOKEN or not GITHUB_ORG:
    raise SystemExit("❌ Missing GITHUB_TOKEN or GITHUB_ORG")

headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json"
}

def get_repos(org):
    repos = []
    page = 1

    while True:
        url = f"https://api.github.com/orgs/{org}/repos?per_page=100&page={page}"
        resp = requests.get(url, headers=headers)

        if resp.status_code != 200:
            raise Exception(f"GitHub API error {resp.status_code}: {resp.text}")

        data = resp.json()
        if not data:
            break

        repos.extend(data)
        page += 1

    return repos

def main():
    repos = get_repos(GITHUB_ORG)
    output = []

    for repo in repos:
        output.append({
            "org_name": GITHUB_ORG,
            "integration_type": INTEGRATION_TYPE,
            "owner": GITHUB_ORG,
            "repo_name": repo["name"],
            "branch": repo["default_branch"]
        })

    with open("gh_import_template.json", "w") as f:
        json.dump(output, f, indent=2)

    print(f"✅ Exported {len(output)} repos to gh_import_template.json")

if __name__ == "__main__":
    main()