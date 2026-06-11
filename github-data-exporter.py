import requests
import os
import json

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_ORG = os.getenv("GITHUB_ORG", "your-org")
INTEGRATION_TYPE = "github-cloud-app"

headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json"
}

def get_repos(org):
    repos = []
    page = 1
    while True:
        url = f"https://api.github.com/orgs/{org}/repos?per_page=100&page={page}"
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            raise Exception(f"Failed to fetch repos: {response.status_code} - {response.text}")
        data = response.json()
        if not data:
            break
        repos.extend(data)
        page += 1
    return repos

def main():
    repos = get_repos(GITHUB_ORG)
    output = []

    for repo in repos:
        entry = {
            "org_name": GITHUB_ORG,
            "integration_type": INTEGRATION_TYPE,
            "owner": GITHUB_ORG,
            "repo_name": repo["name"],
            "branch": repo["default_branch"]
        }
        output.append(entry)

    with open("gh_import_template.json", "w") as f:
        json.dump(output, f, indent=2)
    print(f"✅ Exported {len(output)} repos to gh_import_template.json")

if __name__ == "__main__":
    main()
