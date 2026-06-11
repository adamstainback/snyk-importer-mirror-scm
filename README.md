# Snyk Enterprise SCM → Snyk Onboarding Automation

A set of reference automation scripts for onboarding (and re-syncing) repositories
from a customer's SCM into Snyk at enterprise scale. The scripts implement a
three-stage pipeline:

| Stage | Script | Purpose | Mutates Snyk? |
|-------|--------|---------|---------------|
| **1 — SCM Inventory Extraction** | [`github-data-exporter.py`](github-data-exporter.py) (GitHub Cloud App)<br>[`gh_import_template_sort_by_teams.py`](gh_import_template_sort_by_teams.py) (GitHub Enterprise variant) | Discover the full repository inventory from the SCM and write it to `gh_import_template.json`. | No — read-only discovery |
| **2 — Snyk Org Synchronization** | [`snyk-org-creator.py`](snyk-org-creator.py) | Ensure every `org_name` in the inventory exists in the target Snyk group; create any that are missing by cloning a source org. | Yes — creates orgs |
| **3 — Repository Import Automation** | [`snyk-importer.py`](snyk-importer.py) | Import each repository into its Snyk org via the configured SCM integration, creating Snyk targets. | Yes — creates targets |

Stages 1 and 2 prepare the environment; Stage 3 performs the import.

> [!WARNING]
> **These are demonstration / proof-of-concept scripts.** They are reference
> automation patterns showing how Snyk's APIs can be stitched together for
> enterprise onboarding. They are **not** an official Snyk-supported tool or
> product feature, and should be reviewed and validated before use in any
> customer environment.
>
> **Support boundary:** these scripts exist to *bootstrap* automation and reduce
> onboarding friction. Long-term ownership and maintenance of the resulting
> automation should remain with customer engineering teams, not TSMs.

## When to use this pattern

Use it when:

- the customer has **50+ repositories**,
- repository inventory is unknown, incomplete, or out of date,
- manual UI imports are impractical or inconsistent across teams,
- onboarding needs to be repeatable / scheduled at scale.

For very small environments (**<50 repos**) or when everything imports into a
single existing org, manual UI import may be faster and Stage 2 may not be
needed.

## Requirements

- Python 3.8+
- Dependencies in [`requirements.txt`](requirements.txt) (`requests`)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

All configuration is via environment variables. Use a service-account token
where possible.

| Variable | Used by | Required | Default | Description |
|----------|---------|----------|---------|-------------|
| `GITHUB_TOKEN` | Stage 1 | ✅ | — | GitHub API token (read-only access to repo metadata) |
| `GITHUB_ORG` | Stage 1 | ✅ | `your-org` (Cloud App script only) | GitHub organization to enumerate |
| `SNYK_TOKEN` | Stages 2, 3 | ✅ | — | Snyk API token |
| `SNYK_GROUP_ID` | Stage 2 | ✅ | — | Snyk group where orgs are created |
| `SNYK_SOURCE_ORG_ID` | Stage 2 | ✅ | — | Source org cloned as the template for new orgs |
| `SNYK_IMPORT_INPUT_FILE` | Stages 2, 3 | — | `gh_import_template.json` | Inventory file to read |
| `SNYK_ORG_LOG_FILE` | Stage 2 | — | `org_import_log.csv` | Org-sync audit log |
| `SNYK_REPO_LOG_FILE` | Stage 3 | — | `repo_import_log.csv` | Repo-import audit log |

> **About `SNYK_SOURCE_ORG_ID`:** new orgs are created by **cloning** this source
> org — every integration on the source org is reproduced on each new org. Make
> sure the source org is configured exactly the way you want it propagated; if
> some integrations don't belong, use a dedicated source org for cloning.

## The inventory file (data contract)

Every stage shares one JSON file (`gh_import_template.json` by default). Stage 1
produces it; Stages 2 and 3 consume it. A committed sample is provided in
[`gh_import_template.example.json`](gh_import_template.example.json).

```json
[
  {
    "org_name": "example-org",
    "integration_type": "github-cloud-app",
    "owner": "example-org",
    "repo_name": "service-api",
    "branch": "main"
  }
]
```

| Field | Used by | Description |
|-------|---------|-------------|
| `org_name` | Stages 2, 3 | Target Snyk organization name |
| `integration_type` | Stage 3 | SCM integration key (e.g. `github-cloud-app`, `github-enterprise`); defaults to `github-cloud-app` if omitted |
| `owner` | Stage 3 | Repository owner / SCM org |
| `repo_name` | Stage 3 | Repository name |
| `branch` | Stage 3 | Default branch to import; defaults to `main` if omitted |

The generated `gh_import_template.json` is **git-ignored** because it may contain
internal repository names and is regenerated on each run.

## Usage

### Stage 1 — SCM Inventory Extraction (read-only)

Retrieves repository name, default branch, and owner via the GitHub REST API
(`GET /orgs/{org}/repos`, paginated at 100/page). No source code or sensitive
content is accessed — repository metadata only.

```bash
export GITHUB_TOKEN=ghp_...
export GITHUB_ORG=example-org

# GitHub Cloud App integration
python3 github-data-exporter.py

# GitHub Enterprise integration (same output format, integration_type=github-enterprise)
python3 gh_import_template_sort_by_teams.py
```

Both write `gh_import_template.json`. To adapt the pattern to another SCM, swap
the API endpoints and keep the same output structure. The script can also be
extended to capture additional metadata for Snyk tagging — tagging strategy is
customer-specific and out of scope here, but worth raising with the customer.

### Stage 2 — Snyk Org Synchronization

Reads the inventory, extracts the unique `org_name` values, lists existing Snyk
orgs (REST API, paginated), and creates any that are missing via the v1 API
(cloning `SNYK_SOURCE_ORG_ID`). Every org processed is logged to
`org_import_log.csv` with status `created`, `skipped - exists`, or `dry-run`.

```bash
export SNYK_TOKEN=...
export SNYK_GROUP_ID=...
export SNYK_SOURCE_ORG_ID=...

python3 snyk-org-creator.py --dry-run   # preview; no changes
python3 snyk-org-creator.py             # create missing orgs
```

### Stage 3 — Repository Import Automation

Builds an `org_name → org_id` map, resolves each org's SCM integration ID,
optionally checks for already-imported targets, and imports each repo via the
v1 integration API. Results are logged to `repo_import_log.csv` with status
`imported`, `skipped - already imported`, `dry-run`, or `error <code>`.

```bash
export SNYK_TOKEN=...

python3 snyk-importer.py --dry-run                  # preview imports
python3 snyk-importer.py --skip-imported            # skip repos already in Snyk (matched on owner/repo)
python3 snyk-importer.py                             # import everything
```

| Flag | Effect |
|------|--------|
| `--dry-run` | Show what would be imported; make no changes |
| `--skip-imported` | Skip repos whose `owner/repo` target already exists in the org |

## Outputs & auditability

Both mutating stages append a timestamped CSV log (`org_import_log.csv`,
`repo_import_log.csv`) for traceability and troubleshooting. These logs are
git-ignored.

## Common failure points (Stage 3)

- missing or invalid `SNYK_TOKEN`
- `org_name` mismatch between the inventory and Snyk
- SCM integration not configured on the org, or wrong `integration_type`
- insufficient token permissions

## API notes

- **Snyk REST API** — enumerating existing orgs and targets (paginated).
- **Snyk v1 API** — creating orgs and importing repositories.
- **GitHub REST API** — read-only repository discovery.
