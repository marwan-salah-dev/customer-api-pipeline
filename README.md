# customer-api-pipeline

A small customer API (Python, FastAPI, PostgreSQL) and a .NET integration EXE,
delivered by a GitHub Actions CI/CD pipeline to three Azure environments and a
private Windows VM.

The API is the sample application. The point of the project is the pipeline:
every change is tested and packaged once, and only `main` is deployed, through
test, UAT and production, with approvals and health checks at each stage.

## Pipeline

```
Two workflows, one per app:
  ci.yml (API)  build ─> deploy-test ─> deploy-uat* ─> deploy-production*
                                                     (staging slot, swap, rollback)
  vm.yml (EXE)  build-integration ─> deploy-vm*

pull request (any branch): both builds run, nothing deploys
push to main: each workflow deploys only if its own files changed
* waits for a required reviewer
```

Every Web App deploy: download the package, log in to Azure (OIDC, no password),
open the database firewall for the runner, create the table if missing (`db/schema.sql`),
deploy the zip, check `/health`, close the firewall (always, even on failure).

Production deploys to a staging slot, checks it, swaps it live, checks again, and
swaps back if the post-swap check fails.

The VM has no public IP. A self-hosted runner on the VM polls GitHub over
outbound HTTPS (through a NAT gateway) and runs `deploy/deploy-vm.ps1`: stop,
back up, copy, start, health check, roll back on failure.

## Controls

| Control | Where | Effect |
|---|---|---|
| Deploy jobs only on push to `main` | `ci.yml`, `vm.yml` (`if:`) | Branches and pull requests are built and tested, never deployed |
| Path filters on push | `ci.yml`, `vm.yml` (`paths:`) | Each app deploys only when its own files change; pull requests always run both builds |
| Ruleset `protect-main` | Settings > Rules | `main` changes only through a pull request with passing `build` and `build-integration`; no force push or deletion |
| Environments `uat`, `production`, `vm` | Settings > Environments | Required reviewer and `main`-only deployment; set outside the YAML so it cannot be edited away |
| One managed identity per environment | Azure | Contributor on its own resource group only; federated credential trusts only this repo + environment |
| Secrets | GitHub environment secrets, app settings | No secret in the repo; the connection string is read from `DATABASE_URL` |

## Repository layout

```
app/main.py               the app, root (redirects to /docs) and /health
app/customers.py          customer endpoints
app/schemas.py            request and response shapes (the API contract)
app/models.py             customers table as an ORM class (SQLAlchemy)
app/db.py                 database engine and sessions (reads DATABASE_URL)
db/schema.sql             customers table, safe to re-run; must match app/models.py
tests/                    pytest tests (24); conftest.py empties the table before each test
requirements.txt          Python packages
.github/workflows/ci.yml  API pipeline (test, UAT, production)
.github/workflows/vm.yml  VM pipeline (EXE to the private VM)
integration/              .NET 8 console EXE, stand-in for a real integration
deploy/deploy-vm.ps1      VM deploy with backup and rollback
deploy/install-runner.ps1 one-time runner install on the VM
```

## API

| Method | Path | Result |
|---|---|---|
| GET | `/` | redirects to `/docs` |
| GET | `/health` | 200 if the app can reach its database, else 503 |
| POST | `/customers` | 201 created, 409 email already used, 422 invalid body |
| GET | `/customers` | active customers only |
| GET | `/customers/search?name=...` | active customers whose name contains the text (any case) |
| GET | `/customers/lookup?id=...` or `?email=...` | one customer; exactly one of the two, else 422 |
| GET | `/customers/{id}` | one customer (active or not), 404 unknown id |
| PATCH | `/customers/{id}` | changes only the fields sent; 404 unknown id, 409 email taken |
| POST | `/customers/{id}/deactivate` | soft delete (row kept, marked inactive) |
| POST | `/customers/{id}/activate` | undo deactivate |

Limits: name 100, email 254, phone 20 characters (checked by the API and the table).
Set `SQL_ECHO=1` to print the SQL the ORM sends.

Interactive docs at `/docs` on any running instance.

## Run locally

Requires Python 3.12 and PostgreSQL.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
psql -d customers_dev -f db/schema.sql

$env:DATABASE_URL = "postgresql://<user>:<password>@localhost:5432/customers_dev"
uvicorn app.main:app --reload        # http://127.0.0.1:8000/docs

# tests need a database whose name ends in _test
$env:DATABASE_URL = "postgresql://<user>:<password>@localhost:5432/customers_test"
python -m pytest
```

## Known limitations

- Azure resources were created with the CLI and portal, not Infrastructure as Code (Bicep or Terraform).
- Secrets are in GitHub environment secrets and app settings, not Azure Key Vault.
- One PostgreSQL server holds all three databases, so environment isolation stops at the database server.
- The VM runner and the integration task run as SYSTEM; a real setup would use a low-privilege account.
- `db/schema.sql` only creates the table; changing existing columns would need a migration tool. The table is also described in `app/models.py`, so the two must be kept in sync.
- `requirements.txt` is a full `pip freeze`; it should list only direct dependencies.
