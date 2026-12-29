# Cloverleaf Industries CW2 Cloud-Native Portal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build, test, deploy, and verify the live Cloverleaf Industries Construction Site Media Portal on Microsoft Azure with full CRUD Consumption Logic Apps, private Blob SAS + Analytics Azure Functions, Azure AI Translator proxy workflow, and a working GitHub + Azure DevOps CI/CD pipeline for COM682 CW2.

**Architecture:** A zero-build responsive HTML5/Bootstrap/ES6 static web portal hosted on Azure Blob Storage (`$web`) calls five Consumption Azure Logic Apps (`IUPS`, `RAI`, `RIPS`, `UIPS`, `DIPS`) backed by a private `/site-media` Blob container (with a 30-day Hot-to-Cool lifecycle rule) and Serverless Azure Cosmos DB (`CloverleafDB`/`SiteMedia`, partitioned by `/siteID`). Two advanced Azure features extend the portal: a Python v2 Azure Function App serving short-lived read-only Blob SAS tokens (`/api/sas-token`) and live construction site compliance analytics (`/api/site-analytics`), plus an Azure AI Translator (`F0`) service fronted by a key-hiding Proxy Consumption Logic App (`TRANSP`).

**Tech Stack:** HTML5, Bootstrap 5.3, Vanilla ES6 JavaScript (`node --test`), Python 3.11 (`unittest`, Azure Functions v2, `azure-storage-blob`, `azure-cosmos`), Azure CLI + ARM JSON templates, Azure Logic Apps (Consumption), Azure Cosmos DB (Serverless NoSQL), Azure AI Translator (`F0`), Postman Collection v2.1, GitHub + Azure DevOps YAML Pipelines.

**Spec:** `docs/superpowers/specs/2026-12-29-cloverleaf-cw2-design.md`

## Global Constraints

- Resource group: single group `rg-cloverleaf-cw2` deployed in an Ulster University Azure Policy `Allowed locations` region discovered dynamically after `az login`.
- Storage Account: `Standard_LRS`, `StorageV2`, `allowBlobPublicAccess: false`, Static Website `$web` (`index.html`), private container `site-media`, Blob CORS `GET, HEAD, OPTIONS` from `*`, lifecycle rule `cool-after-30-days` (`tierToCool` at `daysAfterModificationGreaterThan: 30` on `site-media/`).
- Cosmos DB: `GlobalDocumentDB` with `EnableServerless`, database `CloverleafDB`, container `SiteMedia`, partition key `/siteID`.
- Document schema fields: `id`, `siteID`, `userID`, `userName`, `fileName`, `mediaType`, `notes`, `status`, `uploadedAt`, `filePath`, `blobName`, `fileLocator`.
- Valid site IDs in UI defaults: `site-belfast-01`, `site-belfast-02`, `site-derry-01`, `site-dublin-01`; valid statuses: `Pending Review`, `Approved`, `Action Required`.
- Logic Apps: 6 `Consumption` workflows (`la-cloverleaf-iups`, `la-cloverleaf-rai`, `la-cloverleaf-rips`, `la-cloverleaf-uips`, `la-cloverleaf-dips`, `la-cloverleaf-transp`), every workflow handling `OPTIONS` preflight with `200 OK` and returning `Access-Control-Allow-Origin: *` on all responses.
- Advanced features: Python 3.11 v2 Azure Function App (Flex Consumption `FC1` preferred, automatic fallback to Linux Consumption `Y1`) + Azure AI Translator (`TextTranslation`, SKU `F0`).
- Zero secrets in client-side code or Git: Storage master keys, Cosmos DB keys, and Translator subscription keys must never appear in `frontend/`, `postman/`, or committed config files.
- Client upload guard: 25 MB maximum file size; bundled demo sample assets (`jpg`, `mp4`, `pdf`) under 5 MB total.

## Review Focus

- Uploading a filename with spaces, `#`, or parentheses (e.g., `North Pour #1 (Final).jpg`) must sanitize `blobName` to URL-safe ASCII (`North_Pour_1_Final.jpg`) while keeping the original `fileName` in Cosmos DB so blob storage paths and SAS preview URLs never break.
- Updating `siteID` in `PUT /api/media/{id}` (`UIPS`) mutates Cosmos DB's `/siteID` partition key and must create the updated document in the new partition and delete the old partition's document rather than failing with a partition-key mismatch or leaving duplicates.
- Calling `GET /api/site-analytics` when `SiteMedia` has zero documents or contains records with missing/unparseable `uploadedAt` timestamps must return zeroed metrics (`clientSignOffReadinessPct: 0.0`) without `ZeroDivisionError` or `ValueError`.
- Copying parameterized Logic App invoke URLs from Azure Portal (which contain URL-encoded `%7Bid%7D` before `?api-version=...`, or trailing `/:id` from Lab 8 spreadsheets) into `buildItemUrl(templateUrl, id)` must produce a valid signed Azure invoke URL with `{id}` substituted in the path and query signature intact.
- Joining a container URL, `blobName`, and `sasToken` in `appendSasToken` when `sasToken` starts with `?` or lacks `?` (or when `blobName` is empty) must never emit `??sv=` or throw, returning `""` when `blobName` or `sasToken` is missing.

---

## File Map

- `functions/analytics.py` — Pure Python domain module for site compliance/tiering analytics and Blob Read SAS payload generation.
- `functions/function_app.py` — Azure Functions Python v2 HTTP routes (`GET /api/sas-token`, `GET /api/site-analytics`, `OPTIONS` CORS support).
- `functions/host.json` & `functions/requirements.txt` — Functions v4 host config and Python package dependencies.
- `tests/functions/test_analytics.py` — Unit tests for analytics aggregation, empty/malformed record safety, and SAS token generation.
- `infra/lifecycle-policy.json` — Azure Storage Lifecycle Management rule (`cool-after-30-days`).
- `infra/build_arm_template.py` — Deterministic generator producing `infra/azuredeploy.json` for Managed Connections (`azureblob`, `documentdb`) and all 6 Consumption Logic Apps.
- `sample-media/generate_samples.py` — Generates valid sample construction `.jpg`, `.mp4`, and `.pdf` demo assets under `sample-media/`.
- `tests/infra/test_workflows.py` — Tests lifecycle JSON, all 6 generated Logic App definitions (CORS, `OPTIONS`, filename sanitization, cross-partition `PUT`, hidden AI key), and sample media headers.
- `frontend/js/config.js` — Public endpoint configuration (`window.CLOVERLEAF_CONFIG`).
- `frontend/js/api.js` — Isomorphic ES module for URL building, SAS URL composition, input validation, and `fetch` API calls.
- `frontend/js/app.js` — Browser UI controller for upload form, filterable media cards, `View`/`Edit`/`Delete` modals, inline AI translation, and analytics strip.
- `frontend/index.html` & `frontend/css/styles.css` — Responsive Cloverleaf Site Media Portal UI matching CW1 Slide 4 wireframe.
- `tests/frontend/api.test.mjs` — `node --test` unit & static contract tests for `api.js`, `index.html`, and secret-free `config.js`.
- `azure-pipelines.yml` — Azure DevOps CI/CD YAML pipeline running tests, secret scan, artifact archiving/publishing, and conditional `$web` deployment.
- `postman/Cloverleaf-CW2.postman_collection.json`, `docs/api-uris.md`, `docs/video-walkthrough-script.md` — Runnable Postman v2.1 API contract, Lab 8 URI reference table, and timed <5:00 Panopto script.
- `tests/ci/test_contract_and_pipeline.py` — Automated verification of pipeline YAML, Postman collection contract, and rubric script coverage.
- `infra/provision_azure.sh` & `scripts/verify_live.py` — Live Azure CLI provisioning/deployment script and end-to-end live cloud verification suite.

---

### Task 1: Python Azure Function Analytics & Private Blob SAS Module

**Files:**
- Create: `functions/analytics.py`
- Create: `functions/function_app.py`
- Create: `functions/host.json`
- Create: `functions/requirements.txt`
- Test: `tests/functions/test_analytics.py`

**Interfaces:**
- Consumes: Cosmos DB `SiteMedia` JSON documents (`id`, `siteID`, `mediaType`, `status`, `uploadedAt`); env vars `BLOB_ACCOUNT_NAME`, `BLOB_ACCOUNT_KEY`, `BLOB_CONTAINER_NAME` (default `"site-media"`), `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE` (`"CloverleafDB"`), `COSMOS_CONTAINER` (`"SiteMedia"`).
- Produces:
  - `compute_site_analytics(documents: list[dict], now_utc: datetime | None = None) -> dict` returning `{ "totalUploads": int, "bySite": dict[str, int], "byMediaCategory": {"photos": int, "videos": int, "pdfs": int, "other": int}, "byStatus": dict[str, int], "clientSignOffReadinessPct": float, "lifecycleTieringSummary": {"hotCount": int, "coolEligibleCount": int, "coolAfterDays": 30, "estimatedCoolSavingsPct": int} }`
  - `build_read_sas_payload(account_name: str, account_key: str, container_name: str = "site-media", now_utc: datetime | None = None, expiry_minutes: int = 60) -> dict` returning `{ "sasToken": str, "containerUrl": str, "expiresAt": str }`
  - HTTP endpoints `GET /api/sas-token` and `GET /api/site-analytics` returning JSON with `Access-Control-Allow-Origin: *`.

- [ ] **Step 1: Write failing unit tests in `tests/functions/test_analytics.py`**

```python
import base64
from datetime import datetime, timezone, timedelta
import unittest
from functions.analytics import compute_site_analytics, build_read_sas_payload, cors_headers

class AnalyticsTests(unittest.TestCase):
    def test_empty_documents_returns_zero_metrics_without_division_error(self):
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        res = compute_site_analytics([], now_utc=now)
        self.assertEqual(res["totalUploads"], 0)
        self.assertEqual(res["clientSignOffReadinessPct"], 0.0)
        self.assertEqual(res["lifecycleTieringSummary"]["coolEligibleCount"], 0)

    def test_mixed_media_statuses_and_malformed_timestamps(self):
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        old_iso = (now - timedelta(days=45)).isoformat()
        recent_iso = (now - timedelta(days=5)).isoformat()
        docs = [
            {"id": "1", "siteID": "site-belfast-01", "mediaType": "image/jpeg", "status": "Approved", "uploadedAt": old_iso},
            {"id": "2", "siteID": "site-belfast-01", "mediaType": "video/mp4", "status": "Pending Review", "uploadedAt": recent_iso},
            {"id": "3", "siteID": "site-derry-01", "mediaType": "application/pdf", "status": "Approved", "uploadedAt": "not-a-date"},
        ]
        res = compute_site_analytics(docs, now_utc=now)
        self.assertEqual(res["totalUploads"], 3)
        self.assertEqual(res["bySite"], {"site-belfast-01": 2, "site-derry-01": 1})
        self.assertEqual(res["byMediaCategory"], {"photos": 1, "videos": 1, "pdfs": 1, "other": 0})
        self.assertAlmostEqual(res["clientSignOffReadinessPct"], 66.7, places=1)
        self.assertEqual(res["lifecycleTieringSummary"]["coolEligibleCount"], 1)
        self.assertEqual(res["lifecycleTieringSummary"]["hotCount"], 2)

    def test_build_read_sas_payload_generates_signed_read_only_token(self):
        fake_key = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        payload = build_read_sas_payload("stcloverleaf", fake_key, "site-media", now_utc=now, expiry_minutes=60)
        self.assertIn("sp=r", payload["sasToken"])
        self.assertIn("sig=", payload["sasToken"])
        self.assertFalse(payload["sasToken"].startswith("?"))
        self.assertEqual(payload["containerUrl"], "https://stcloverleaf.blob.core.windows.net/site-media")
        self.assertEqual(cors_headers()["Access-Control-Allow-Origin"], "*")
```

- [ ] **Step 2: Run tests to verify failure**

Run: `python3 -m unittest discover -s tests/functions -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'functions'` (or missing `azure-storage-blob` before venv setup).

- [ ] **Step 3: Create local Python `.venv`, install `functions/requirements.txt`, and implement `functions/analytics.py`, `functions/function_app.py`, and `functions/host.json`**

Pin `functions/requirements.txt` to `azure-functions>=1.20.0`, `azure-storage-blob>=12.20.0`, `azure-cosmos>=4.7.0`. Implement `build_read_sas_payload` using `azure.storage.blob.generate_container_sas` with `ContainerSasPermissions(read=True)`, `protocol="https"`, and `start=now_utc - timedelta(minutes=5)` (clock-skew buffer). Implement `function_app.py` using `azure.functions.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)` with routes `sas-token` and `site-analytics` supporting `GET` and `OPTIONS`. Configure `host.json` version `"2.0"` with `extensions.http.routePrefix: "api"`.

- [ ] **Step 4: Run unit tests in `.venv` to verify they pass**

Run: `.venv/bin/python -m unittest discover -s tests/functions -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
printf ".venv/\n__pycache__/\n*.pyc\nlocal.settings.json\n.env*\nazp-agent/\n.DS_Store\n" > .gitignore
git add .gitignore functions/ tests/functions/
git commit -m "feat(functions): add private Blob SAS and site compliance analytics endpoints"
```

---

### Task 2: Infrastructure Templates, 6 Consumption Logic Apps & Sample Media Assets

**Files:**
- Create: `infra/lifecycle-policy.json`
- Create: `infra/build_arm_template.py`
- Create: `infra/azuredeploy.json` (generated by `infra/build_arm_template.py`)
- Create: `sample-media/generate_samples.py`
- Test: `tests/infra/test_workflows.py`

**Interfaces:**
- Consumes: Cosmos DB container `CloverleafDB`/`SiteMedia` (`/siteID`), Storage container `site-media`, Translator key & region ARM secure parameters.
- Produces:
  - `infra/lifecycle-policy.json` (`cool-after-30-days` rule on `site-media/`).
  - `build_arm_template() -> dict` in `infra/build_arm_template.py` writing `infra/azuredeploy.json` with ARM parameters `location`, `storageAccountName`, `storageAccountKey` (`securestring`), `cosmosAccountName`, `cosmosAccountKey` (`securestring`), `translatorKey` (`securestring`), `translatorRegion`, and ARM outputs `iupsUrl`, `raiUrl`, `ripsUrl`, `uipsUrl`, `dipsUrl`, `transpUrl` via `listCallbackUrl`.
  - Sample media files `sample-media/belfast_concrete_pour.jpg`, `sample-media/site_progress_walkthrough.mp4`, `sample-media/structural_inspection_signoff.pdf`.

- [ ] **Step 1: Write failing infrastructure & media tests in `tests/infra/test_workflows.py`**

Assert:
1. `infra/lifecycle-policy.json` defines rule `cool-after-30-days` with `prefixMatch: ["site-media/"]`, `blobTypes: ["blockBlob"]`, and `tierToCool.daysAfterModificationGreaterThan == 30`.
2. `build_arm_template()` produces 2 `Microsoft.Web/connections` (`azureblob`, `documentdb`) and 6 `Microsoft.Logic/workflows` (`la-cloverleaf-iups`, `la-cloverleaf-rai`, `la-cloverleaf-rips`, `la-cloverleaf-uips`, `la-cloverleaf-dips`, `la-cloverleaf-transp`), with `storageAccountKey`, `cosmosAccountKey`, and `translatorKey` typed `securestring`.
3. Every workflow's `Request` trigger omits restrictive single-method locks (or accepts `OPTIONS`), contains an `OPTIONS` preflight branch returning `200`, and sets `Access-Control-Allow-Origin: *` on every `Response` action.
4. `la-cloverleaf-iups` sanitizes `blobName` (replacing spaces/`#`/`(`/`)` via Logic Apps `replace()` expressions) while preserving raw `fileName` in the Cosmos DB document alongside all CW1 Slide 6 keys + `status` + `blobName`.
5. `la-cloverleaf-uips` queries the existing document by `id`, upserts into the target `siteID` partition, and deletes the old document when `siteID` changes so cross-partition moves never leave duplicates or fail.
6. `sample-media/` files exist, total `< 5 MB`, and match valid magic bytes (`\xff\xd8\xff` for `.jpg`, `ftyp` at offset 4 for `.mp4`, `%PDF-1.4` for `.pdf`).

- [ ] **Step 2: Run tests to verify failure**

Run: `.venv/bin/python -m unittest discover -s tests/infra -v`
Expected: FAIL (`FileNotFoundError` / `ModuleNotFoundError`).

- [ ] **Step 3: Implement `infra/lifecycle-policy.json`, `infra/build_arm_template.py`, and `sample-media/generate_samples.py`, then generate `infra/azuredeploy.json` and `sample-media/*`**

In `infra/build_arm_template.py`, use Cosmos DB SQL REST calls (signed via managed connection `documentdb` `Query_documents_V2` / `Create_or_update_document_V3` / `Delete_a_document_V2` actions with `x-ms-documentdb-partitionkey` header) so `RAI`, `RIPS`, `UIPS`, and `DIPS` work deterministically against `/siteID` partitions. In `la-cloverleaf-transp`, forward `{ "text", "to" }` via `Http` action to `https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&to=@{encodeURIComponent(coalesce(triggerBody()?['to'], 'es'))}` using workflow secure parameter `translatorKey` so no secret appears in responses or client code. Run both generator scripts.

- [ ] **Step 4: Run infrastructure & media tests to verify they pass**

Run: `.venv/bin/python -m unittest discover -s tests/infra -v`
Expected: PASS (all assertions green).

- [ ] **Step 5: Commit**

```bash
git add infra/ sample-media/ tests/infra/
git commit -m "feat(infra): add Logic Apps ARM generator, 30-day lifecycle policy, and demo media"
```

---

### Task 3: Cloverleaf Static Web Portal (`frontend/`)

**Files:**
- Create: `frontend/js/config.js`
- Create: `frontend/js/api.js`
- Create: `frontend/js/app.js`
- Create: `frontend/index.html`
- Create: `frontend/css/styles.css`
- Test: `tests/frontend/api.test.mjs`

**Interfaces:**
- Consumes: `window.CLOVERLEAF_CONFIG = { iupsUrl, raiUrl, ripsUrl, uipsUrl, dipsUrl, transpUrl, functionBaseUrl, blobContainerUrl }`; JSON payloads from Tasks 1 & 2.
- Produces:
  - `sanitizeFileName(fileName: string) -> string`
  - `buildItemUrl(templateUrl: string, id: string) -> string`
  - `appendSasToken(blobContainerUrl: string, blobName: string, sasToken: string) -> string`
  - `validateUploadInput(fields: {fileName: string, siteID: string, userID: string, userName: string}, file: {name: string, size: number, type: string} | null) -> {valid: boolean, errors: string[]}`
  - `createApiClient(config, fetchImpl) -> { listMedia, getMedia, uploadMedia, updateMedia, deleteMedia, translateText, getSasToken, getSiteAnalytics }`

- [ ] **Step 1: Write failing `node --test` unit and contract tests in `tests/frontend/api.test.mjs`**

Test cases:
1. `buildItemUrl` handles Azure Portal `%7Bid%7D` signed URLs, `{id}` placeholders, and Lab 8 trailing `/:id` suffixes while preserving `?api-version=2016-10-01&sp=...&sig=...`.
2. `appendSasToken` strips leading `?` on `sasToken`, encodes `blobName` safely, never emits `??`, and returns `""` if `blobName` or `sasToken` is empty.
3. `sanitizeFileName("North Pour #1 (Final).jpg")` returns `"North_Pour_1_Final.jpg"`.
4. `validateUploadInput` rejects missing required fields, files `> 25 * 1024 * 1024` bytes, and unsupported extensions, and accepts `.jpg`, `.png`, `.mp4`, `.pdf`.
5. `createApiClient` sends `FormData` to `iupsUrl` on `uploadMedia`, `GET` to `raiUrl` / `buildItemUrl(ripsUrl, id)`, JSON `PUT` to `buildItemUrl(uipsUrl, id)` on `updateMedia`, `DELETE` to `buildItemUrl(dipsUrl, id)` on `deleteMedia`, JSON `POST` to `transpUrl` on `translateText`, and `GET` to `${functionBaseUrl}/api/sas-token` and `${functionBaseUrl}/api/site-analytics`.
6. Static scan of `frontend/` confirms `index.html` contains CW1 Slide 4 wireframe elements (`#uploadForm`, `#siteFilter`, `#mediaGallery`, `#viewModal`, `#editModal`, `#analyticsStrip`, `#translateLang`) and `config.js` contains zero Azure master/subscription keys.

- [ ] **Step 2: Run tests to verify failure**

Run: `node --test tests/frontend/api.test.mjs`
Expected: FAIL (`ERR_MODULE_NOT_FOUND`).

- [ ] **Step 3: Implement `frontend/js/config.js`, `frontend/js/api.js`, `frontend/js/app.js`, `frontend/index.html`, and `frontend/css/styles.css`**

Build a crisp construction-grade UI matching CW1 Slide 4:
- Header with Cloverleaf Industries branding, private SAS security badge, and live analytics KPI pills (Total Media, Approval Readiness %, Hot vs Cool-Eligible Blobs, Media Breakdown).
- Left column: Upload Media card (`File Name`, `Site ID` select, `User ID`, `User Name`, `Approval Status`, `Select File`, `Inspection Notes`, `Upload Media` button + status toast/spinner).
- Right column: Filter bar (`Site: All`, `Type: All`, target translation language selector `Polish` / `Spanish` / `French` / `Irish` / `Romanian` / `German` / `Arabic`, `Refresh List`) + responsive media card grid rendering `<img>`, `<video controls preload="metadata">`, or embedded PDF preview/open card using the Function-issued Read SAS token, plus `Translate Notes`, `View` (calls `RIPS` and shows full JSON + metadata), `Edit` (calls `RIPS` -> modal -> `UIPS`), and `Delete` (calls `DIPS`).

- [ ] **Step 4: Run frontend unit & contract tests to verify they pass**

Run: `node --test tests/frontend/api.test.mjs`
Expected: PASS (all tests green).

- [ ] **Step 5: Commit**

```bash
git add frontend/ tests/frontend/
git commit -m "feat(frontend): build Cloverleaf Site Media Portal with CRUD, SAS previews, AI translate, and analytics"
```

---

### Task 4: CI/CD Pipeline, Postman API Contract & 5-Minute Video Walkthrough Pack

**Files:**
- Create: `azure-pipelines.yml`
- Create: `postman/Cloverleaf-CW2.postman_collection.json`
- Create: `docs/api-uris.md`
- Create: `docs/video-walkthrough-script.md`
- Test: `tests/ci/test_contract_and_pipeline.py`

**Interfaces:**
- Consumes: Test suites from Tasks 1–3; `frontend/` static web directory; endpoint schemas from Tasks 1–2.
- Produces:
  - `azure-pipelines.yml` triggered on `main`, running Python + Node unit tests and secret scanning, archiving `frontend/` (`ArchiveFiles@2`), publishing artifact `cloverleaf-web-drop` (`PublishBuildArtifacts@1`), and deploying `frontend/` to `$web` via `az storage blob upload-batch` when `AZURE_STORAGE_ACCOUNT` and `AZURE_STORAGE_SAS_TOKEN` variables are configured.
  - `postman/Cloverleaf-CW2.postman_collection.json` covering all 8 endpoints (`IUPS`, `RAI`, `RIPS`, `UIPS`, `DIPS`, `TRANSP`, `GET /api/sas-token`, `GET /api/site-analytics`) with `pm.test` assertions and collection variables.
  - `docs/api-uris.md` (Lab 8 URI table template ready for live URLs) and `docs/video-walkthrough-script.md` (timed 4:40 Panopto script mapped to all 4 CW2 rubric sections).

- [ ] **Step 1: Write failing CI/contract tests in `tests/ci/test_contract_and_pipeline.py`**

Assert:
1. `azure-pipelines.yml` triggers on `main`, runs `node --test` and `unittest`, includes `ArchiveFiles@2` and `PublishBuildArtifacts@1`, and includes the conditional `$web` upload step without hard-coded credentials.
2. `postman/Cloverleaf-CW2.postman_collection.json` is valid Postman v2.1 JSON containing 8 requests with `pm.test` scripts and collection variables (`iups_url`, `rai_url`, `rips_base_url`, `rips_query`, `uips_base_url`, `uips_query`, `dips_base_url`, `dips_query`, `transp_url`, `function_base_url`).
3. `docs/video-walkthrough-script.md` covers all 4 CW2 marking criteria (35% CRUD + CW1 differences, 35% Azure resources + REST URIs + CI/CD, 20% both advanced features, 10% under-5-minute timing).

- [ ] **Step 2: Run tests to verify failure**

Run: `.venv/bin/python -m unittest discover -s tests/ci -v`
Expected: FAIL (`FileNotFoundError`).

- [ ] **Step 3: Implement `azure-pipelines.yml`, `postman/Cloverleaf-CW2.postman_collection.json`, `docs/api-uris.md`, and `docs/video-walkthrough-script.md`**

Follow Lab 10's `ArchiveFiles@2` + `PublishBuildArtifacts@1` structure in `azure-pipelines.yml` preceded by fast verification steps, and include an `AGENT_POOL` variable / `ubuntu-latest` default so switching between Microsoft-hosted and self-hosted pool requires zero code rewrite if a new Azure DevOps org has `0` hosted parallel jobs.

- [ ] **Step 4: Run full offline test suite across all tasks**

Run: `.venv/bin/python -m unittest discover -s tests -v && node --test tests/frontend/api.test.mjs`
Expected: PASS across Python (`functions`, `infra`, `ci`) and Node (`frontend`) suites.

- [ ] **Step 5: Commit**

```bash
git add azure-pipelines.yml postman/ docs/api-uris.md docs/video-walkthrough-script.md tests/ci/
git commit -m "feat(ci,docs): add Azure DevOps pipeline, Postman API contract, and 5-min video walkthrough script"
```

---

### Task 5: Live Azure Provisioning, `$web` Deployment, GitHub/DevOps CI/CD & Live Cloud Verification

**Files:**
- Create: `infra/provision_azure.sh`
- Create: `scripts/update_endpoints.py`
- Create: `scripts/verify_live.py`

**Interfaces:**
- Consumes: `infra/azuredeploy.json`, `infra/lifecycle-policy.json`, `functions/`, `frontend/`, `sample-media/*`.
- Produces: Live deployed `rg-cloverleaf-cw2` stack in an Ulster University policy-allowed region, updated `frontend/js/config.js` & `docs/api-uris.md` with real invoke URLs, live `$web` HTTPS site, green end-to-end verification report from `scripts/verify_live.py`, and a green Azure DevOps CI/CD build connected to GitHub.

- [ ] **Step 1: Install Azure & GitHub CLI tooling via Homebrew if not present**

Run: `brew list azure-cli >/dev/null 2>&1 || brew install azure-cli; brew list gh >/dev/null 2>&1 || brew install gh; which func >/dev/null 2>&1 || (brew tap azure/functions && brew install azure-functions-core-tools@4)`
Expected: `az --version`, `gh --version`, and `func --version` exit `0`.

- [ ] **Step 2: Write `infra/provision_azure.sh`, `scripts/update_endpoints.py`, and `scripts/verify_live.py`**

- `infra/provision_azure.sh`:
  1. Verifies `az account show` (prompting `az login` if needed) and inspects `az policy assignment list` to pick an Ulster University allowed region (preferring `uksouth`, then `norwayeast`, `francecentral`, `switzerlandnorth`, `polandcentral`).
  2. Creates `rg-cloverleaf-cw2`, Storage Account (`Standard_LRS`, `StorageV2`, `--allow-blob-public-access false`, enables `$web` static website, creates private `site-media` container, sets Blob CORS `GET HEAD OPTIONS` `*`, applies `infra/lifecycle-policy.json`).
  3. Creates Serverless Cosmos DB account, database `CloverleafDB`, and container `SiteMedia` (`--partition-key-path /siteID`).
  4. Creates Azure AI Translator (`--kind TextTranslation --sku F0 --yes`).
  5. Deploys `infra/azuredeploy.json` (`az deployment group create`) and captures the 6 Logic App trigger URLs.
  6. Creates and publishes the Python 3.11 Function App (trying Flex Consumption `--flexconsumption-location` first, falling back cleanly to `--consumption-plan-location` if restricted), sets app settings (`BLOB_ACCOUNT_NAME`, `BLOB_ACCOUNT_KEY`, `BLOB_CONTAINER_NAME=site-media`, `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE=CloverleafDB`, `COSMOS_CONTAINER=SiteMedia`), enables Function App CORS `*`, and publishes `functions/`.
  7. Runs `scripts/update_endpoints.py` to write public invoke URLs into `frontend/js/config.js` and `docs/api-uris.md` (plus local gitignored `.env.live` for verification), and uploads `frontend/` to `$web` via `az storage blob upload-batch`.
- `scripts/verify_live.py`:
  - Exercises live HTTP calls end-to-end:
    1. `$web` primary endpoint returns `200 OK` with Cloverleaf HTML.
    2. `OPTIONS` preflight to `UIPS`, `DIPS`, and `TRANSP` returns `200` with `Access-Control-Allow-Origin: *`.
    3. `POST /api/media` (`IUPS`) uploads all 3 media types (`belfast_concrete_pour.jpg`, `site_progress_walkthrough.mp4`, `structural_inspection_signoff.pdf`) -> `201 Created`.
    4. Direct unauthenticated `GET` to uploaded blob URL without SAS returns `403`/`409` (proving `/site-media` is private), while `GET` with SAS token from `GET /api/sas-token` returns `200 OK` with matching bytes!
    5. `GET /api/media` (`RAI`) lists the 3 records; `GET /api/media/{id}` (`RIPS`) retrieves an individual record.
    6. `PUT /api/media/{id}` (`UIPS`) updates `notes`, `status` -> `"Approved"`, and moves `siteID` (`site-belfast-01` -> `site-derry-01`), then `RIPS` confirms the cross-partition update persisted with no duplicate in the old partition.
    7. `POST` to `TRANSP` translates English inspection notes into Polish (`pl`) and returns non-empty translated text with zero leaked keys.
    8. `GET /api/site-analytics` returns accurate live counts (`totalUploads >= 3`, photos/videos/pdfs > 0).
    9. `DELETE /api/media/{id}` (`DIPS`) deletes one test record and confirms subsequent `RIPS` returns `404` and blob + SAS returns `404` (leaving 3 clean demo records seeded across photo, MP4, and PDF for Gerald's video!).

- [ ] **Step 3: Authenticate Azure (`az login`), run `bash infra/provision_azure.sh`, and run `scripts/verify_live.py`**

Run: `bash infra/provision_azure.sh && .venv/bin/python scripts/verify_live.py`
Expected: All 9 live cloud verification checks print `PASS` with live HTTPS `$web` URL and Azure resource summary.

- [ ] **Step 4: Commit updated public endpoint config & URI sheet, push to GitHub, and connect + run Azure DevOps CI/CD pipeline**

Authenticate GitHub (`gh auth login`), create repository `cloverleaf-cw2-com682`, push `main`, connect the Azure DevOps project (`https://aex.dev.azure.com`) pipeline to `azure-pipelines.yml` (registering a local macOS self-hosted agent in `Default` pool if Microsoft-hosted parallelism is `0` on the student org), and verify a green passing pipeline run.

- [ ] **Step 5: Final verification check before handoff**

Run: `.venv/bin/python -m unittest discover -s tests -v && node --test tests/frontend/api.test.mjs && .venv/bin/python scripts/verify_live.py --read-only && git status`
Expected: All unit tests PASS, live portal & endpoints PASS, clean git working tree pushed to `origin/main`.
