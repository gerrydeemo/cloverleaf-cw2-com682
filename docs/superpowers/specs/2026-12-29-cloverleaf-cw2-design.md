# Cloverleaf Industries Site Media Portal — COM682 CW2 Design Specification

- **Author:** Gerald Dempsey (`B00994004`)
- **Module:** Ulster University `COM682 (17380) Cloud Native Development` — Coursework 2 (50% of module mark)
- **Date:** 2026-12-29
- **Submission Deadline:** Wednesday 6 January 2027, 12:00 noon (strict)

---

## 1. Intent and Why

Coursework 1 designed **Cloverleaf Industries — Construction Site Progress Photo Sharing**, a serverless cloud-native web platform enabling site foremen and workers to upload high-resolution progress photos, site walkthrough videos, and PDF inspection documents from remote construction sites so project managers and clients can review build progress and approve payment milestones without on-premises NAS servers or VPN infrastructure.

Coursework 2 requires turning that CW1 design into a **deployed, end-to-end working Microsoft Azure application**, backed by a **GitHub + Azure DevOps CI/CD pipeline** and **at least two advanced Azure features**, demonstrated live in an individual **5-minute maximum video walkthrough** (Panopto Capture, camera on).

### CW2 Marking Rubric Alignment
1. **Implementation & Functionality (35%):** Working static web application consuming RESTful APIs for full CRUD (`Create`, `Retrieve-all`, `Retrieve-individual`, `Update`, `Delete`) across multiple media types (photos, videos, PDFs), plus clear explanation of any refinements made since CW1.
2. **Azure Cloud Resources & CI/CD (35%):** Live Azure Blob Storage (`$web` + private `site-media` container + 30-day Hot-to-Cool lifecycle rule), Serverless Azure Cosmos DB for NoSQL (`/siteID` partition key), 5 Consumption Azure Logic Apps exposing RESTful endpoints, and a passing Azure DevOps CI/CD build pipeline triggered from GitHub (with automated `$web` deployment for bonus credit).
3. **Advanced Azure Features (20%):** Two distinct advanced Azure services integrated directly into the Cloverleaf construction workflow and demonstrated live.
4. **Video Presentation Quality (10%):** Structured, under-5-minute demonstration covering the live front-end, REST endpoint URIs, Azure Portal resources, CI/CD pipeline run, and advanced features.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
- **Full CRUD Multimedia Web Portal:** Deploy a responsive web application hosted on Azure Blob Storage Static Website (`$web`) matching the CW1 Slide 4 wireframe (`Upload Media` form + `Uploaded Media` filterable gallery + `View` / `Edit` / `Delete` actions + status badges) supporting `.jpg`/`.png`/`.webp` images, `.mp4`/`.webm` videos, and `.pdf` inspection documents.
- **Faithful CW1 Cloud Data Layer:** Store binary media files in a private `/site-media` Blob container governed by a 30-day Hot-to-Cool lifecycle management rule (`cool-after-30-days`), and store JSON metadata documents in Serverless Azure Cosmos DB (`CloverleafDB` / `SiteMedia`, partitioned by `/siteID`).
- **5 RESTful Consumption Logic Apps:** Deploy `IUPS` (`POST /api/media`), `RAI` (`GET /api/media`), `RIPS` (`GET /api/media/{id}`), `UIPS` (`PUT /api/media/{id}`), and `DIPS` (`DELETE /api/media/{id}`) with full browser CORS and `OPTIONS` preflight handling.
- **Two Course-Aligned Advanced Azure Features:**
  1. **Azure Functions (Python v2 HTTP Triggers — Lab 7 / Week 6 Slide 21):** Serverless compute providing short-lived read-only Blob **SAS tokens** (`GET /api/sas-token`) so `/site-media` remains strictly private while rendering browser previews, plus live **Site Progress & Compliance Analytics** (`GET /api/site-analytics`) computing per-site upload counts, media-type breakdown, client sign-off approval readiness %, and 30-day Hot-to-Cool storage savings indicators.
  2. **Azure AI Translator (`F0` Free Tier) + Proxy Consumption Logic App (`TRANSP` — Lab 12 / Week 11 Slide 35):** Server-side key-hiding proxy workflow allowing one-click translation of site foreman inspection notes into Polish, Spanish, French, Irish, Romanian, German, or Arabic for multilingual construction crews and international clients.
- **Working GitHub + Azure DevOps CI/CD Pipeline:** Host source code in a GitHub repository (`main` branch) connected to an Azure DevOps YAML pipeline (`azure-pipelines.yml`) that validates front-end assets, archives and publishes build artifacts, and deploys static web assets to `$web`.
- **Reusable API Contract & Video Walkthrough Pack:** Include a saved URI reference table, runnable Postman v2.1 collection for deterministic endpoint verification, sample construction media assets, and a timed <5:00 Panopto script.

### Non-Goals
- **End-user login / Microsoft Entra ID authentication:** Identified on CW1 Slides 9 & 11 as a future production roadmap item; excluded from CW2 so all CRUD and advanced features can be demonstrated smoothly within the 5-minute video window.
- **Virtual Machines, Containers, or VNets:** The architecture is 100% serverless PaaS/FaaS; VMs, Bastion, and Always-On App Service plans are excluded.
- **Native mobile apps:** Mobile site workers are served via the responsive Bootstrap/CSS web portal.

### Anti-Goals (Failure Conditions Even If Code Runs)
- **Exhausting student credits or hitting Azure Policy denials:** Provisioning provisioned-throughput Cosmos DB, paid AI tiers, or resources outside Ulster University's policy-allowed regions.
- **Exposing secrets in client-side code or Git:** Hard-coding Azure Storage account keys, Cosmos DB master keys, or Azure AI Translator subscription keys inside front-end JavaScript or committed repository files.
- **Browser CORS / Preflight failures:** Returning responses without `Access-Control-Allow-Origin: *` or letting Consumption Logic Apps reject browser `OPTIONS` preflight requests on `PUT`, `DELETE`, or JSON `POST` calls with `404`/`405`.
- **Orphaned blobs or partition-key 404s:** Failing to delete the blob when deleting a record, or failing `GET/{id}`, `PUT/{id}`, or `DELETE/{id}` because Cosmos DB partition key `/siteID` was omitted or changed.
- **Overrunning 5 minutes:** Building a convoluted demo flow that cannot be demonstrated clearly under the strict 5:00 video cap.

---

## 3. Constraints

1. **Subscription & University Governance:**
   - Deployed on Gerald's Ulster University **Azure for Students** subscription (`$100` credit + free tiers).
   - Subject to Ulster University's **Allowed locations** Azure Policy (typically restricting regional resources to 5 specific European/approved regions such as `uksouth`, `norwayeast`, `switzerlandnorth`, `francecentral`, `polandcentral`). Deployment scripts must inspect `az policy assignment list` immediately after `az login` and select an allowed region supported by Cosmos DB Serverless, Logic Apps Consumption, StorageV2, and Azure Functions (using `global` location for Azure AI Translator `F0` if permitted, or an allowed regional endpoint).
2. **Zero-Server / Free & Serverless Tiers Only:**
   - Storage Account: `Standard_LRS`, `StorageV2`, `publicNetworkAccess: Enabled`, `allowBlobPublicAccess: false` (private `/site-media`, static `$web` served via Azure Static Website endpoint).
   - Cosmos DB: `GlobalDocumentDB` with `EnableServerless` capability.
   - Logic Apps: `Consumption` SKU (`Microsoft.Logic/workflows`).
   - Azure Functions: Python 3.11 v2 programming model on **Flex Consumption (`FC1`)** where available in the allowed policy region, falling back automatically to classic **Linux Consumption (`Y1`)** if `FC1` is restricted by student subscription quota/region policy.
   - Azure AI Translator: `Microsoft.CognitiveServices/accounts`, kind `TextTranslation`, SKU `F0` (Free tier: 2M characters/month).
3. **Azure DevOps Parallelism Contingency:**
   - Brand-new Azure DevOps organizations sometimes have `0` Microsoft-hosted parallel jobs until a manual Microsoft grant form is processed (2–3 business days).
   - We will configure a **public GitHub repository** and **Azure DevOps project** per Lab 10, test `vmImage: 'ubuntu-latest'` first, and—if Microsoft-hosted parallelism is gated on the new org—register a lightweight local macOS self-hosted Azure Pipelines agent (`Default` pool) so the CI/CD pipeline runs and turns green immediately on every `git push`.
4. **Local Workstation:**
   - macOS (`zsh`) at `/Users/gerrydempsey/Desktop/cw2cloudnative` with `git`, `node`, `python3`, and Homebrew installed. `azure-cli` (`az`), `azure-functions-core-tools@4` (`func`), and `gh` (GitHub CLI) will be installed via Homebrew.
5. **Upload Payload Limits:**
   - Consumption Logic Apps process synchronous HTTP `multipart/form-data` payloads reliably for files under ~25–50 MB. Front-end validation will enforce a 25 MB client-side guard with clear feedback, and bundled demo files (`.jpg`, `.mp4`, `.pdf`) will stay under 5 MB total for instant upload speeds during recording.

---

## 4. Architecture & Decisions Fixed from CW1

These decisions come directly from Gerald's CW1 design (`COM682 - Gerald Dempsey (B00994004).pdf`) and COM682 Labs 4–12:

### 4.1 Resource Group & Core Topology
All Azure resources live in a single resource group (`rg-cloverleaf-cw2`) so the entire topology can be inspected in Azure Portal's **Resource Visualizer** during the video walkthrough:

```
[Browser: Cloverleaf Site Media Portal ($web Static Website)]
   │
   ├── POST   /api/media        ──► Logic App (IUPS)   ──► Blob (/site-media) + Cosmos DB (SiteMedia)
   ├── GET    /api/media        ──► Logic App (RAI)    ──► Cosmos DB (SiteMedia)
   ├── GET    /api/media/{id}   ──► Logic App (RIPS)   ──► Cosmos DB (SiteMedia)
   ├── PUT    /api/media/{id}   ──► Logic App (UIPS)   ──► Cosmos DB (SiteMedia)
   ├── DELETE /api/media/{id}   ──► Logic App (DIPS)   ──► Blob (/site-media) + Cosmos DB (SiteMedia)
   │
   ├── POST   /api/translate    ──► Logic App (TRANSP) ──► Azure AI Translator (F0, key hidden)
   ├── GET    /api/sas-token    ──► Azure Function     ──► Short-lived Read SAS for /site-media
   └── GET    /api/site-analytics ► Azure Function     ──► Live Cosmos DB site & tiering analytics
```

### 4.2 Cosmos DB Data Model (`CloverleafDB` / `SiteMedia`, Partition Key: `/siteID`)
Preserves every attribute from CW1 Slide 6 verbatim, adding `status` (shown on CW1 Slide 4 wireframe badges) and `blobName` (for deterministic blob deletion & SAS preview URL construction):

```json
{
  "id": "rec_639026161200000000",
  "siteID": "site-belfast-02",
  "userID": "user-103",
  "userName": "Gerry Dempsey",
  "fileName": "floor_concrete.jpg",
  "mediaType": "image/jpeg",
  "notes": "North concrete floor poured and inspected",
  "status": "Approved",
  "uploadedAt": "2026-12-29T15:00:00Z",
  "filePath": "/site-media/639026161200000000_floor_concrete.jpg",
  "blobName": "639026161200000000_floor_concrete.jpg",
  "fileLocator": "JTJGc2l0ZS1tZWRpYSUyRjYzOTAyNjE2MTIwMDAwMDAwMF9mbG9vcl9jb25jcmV0ZS5qcGc="
}
```

### 4.3 Blob Lifecycle Management Policy (`cool-after-30-days`)
- Applied on the Storage Account targeting `blockBlob` objects with prefix `site-media/`.
- Rule action: `tierToCool` when `daysAfterModificationGreaterThan: 30`.

### 4.4 Front-End User Interface (CW1 Slide 4 Wireframe + CW2 Extensions)
- **Header:** `Cloverleaf Industries — Construction Site Media Portal` + live **Site Progress & Compliance Analytics** summary strip (powered by the Python Azure Function) and SAS privacy indicator badge (`Private Container · Read SAS Active`).
- **Left / Top Panel — Upload Media Card:**
  - Inputs: `File Name`, `Site ID` dropdown (`site-belfast-01`, `site-belfast-02`, `site-derry-01`, `site-dublin-01`), `User ID`, `User Name`, `Approval Status` (`Pending Review`, `Approved`, `Action Required`), `Select File` (`image/*,video/mp4,video/webm,application/pdf`), `Inspection Notes`, and `Upload Media` button.
- **Right / Main Panel — Uploaded Media Gallery:**
  - Controls: `Site Filter` dropdown (`All Sites` + individual sites), `Media Type` filter (`All`, `Photos`, `Videos`, `PDFs`), target language selector for note translation, and `Refresh List` button.
  - Media Cards:
    - Inline preview using the Function-issued Read SAS token: `<img>` for photos, `<video controls>` for `.mp4`/`.webm`, and embedded PDF preview badge + quick-open viewer for `.pdf` files.
    - Metadata display: `fileName`, `siteID | userName (userID)`, timestamp, `status` badge, and `notes`.
    - **Inline AI Translate Action:** One-click `Translate Notes` button calling `TRANSP` Logic App to display translated inspection notes right beneath the original English note.
    - **CRUD Action Buttons:**
      - `View` — triggers `GET /api/media/{id}` (`RIPS`) and opens a detail modal displaying the full Cosmos DB JSON metadata, media preview, storage tier info, and full-size download/open link.
      - `Edit` — opens an edit modal pre-populated via `RIPS` (`GET /api/media/{id}`) and submits `PUT /api/media/{id}` (`UIPS`) to update `fileName`, `siteID`, `notes`, or `status`.
      - `Delete` — confirms and calls `DELETE /api/media/{id}` (`DIPS`) to remove both the blob in `/site-media` and the document in Cosmos DB.

---

## 5. Builder Calls (Explicit Technical Defaults Chosen for Reliability)

1. **Zero-Build Vanilla Front-End Stack (Builder Call):**
   - Plain HTML5, Bootstrap 5.3 (CDN), Bootstrap Icons, custom Cloverleaf CSS (`css/styles.css`), and modular vanilla ES6 JavaScript (`js/config.js`, `js/app.js`).
   - Rationale: Matches COM682 Labs 9–12, requires zero bundler complexity, deploys directly to Azure Blob `$web`, and keeps `azure-pipelines.yml` fast and deterministic.
2. **CORS & `OPTIONS` Preflight Handling in All 6 Consumption Logic Apps (Builder Call):**
   - Browser `fetch()` calls with `PUT`, `DELETE`, or `Content-Type: application/json` send an `OPTIONS` preflight request before the main request. If a Logic App's `Request` trigger restricts `method` to `"PUT"` or `"DELETE"`, Azure rejects `OPTIONS` before the workflow runs.
   - Fix: Omit the trigger-level `method` lock on `UIPS`, `DIPS`, `TRANSP` (and `IUPS`/`RAI`/`RIPS`), and add an immediate top-level `Condition` checking `@equals(triggerOutputs()['headers']?['x-ms-client-request-method'], 'OPTIONS')` / `@equals(triggerOutputs()['method'], 'OPTIONS')` that short-circuits with `200 OK` and full CORS headers (`Access-Control-Allow-Origin: *`, `Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS`, `Access-Control-Allow-Headers: Content-Type, Authorization`). Every normal response (`200`, `201`, `400`, `404`) also includes `Access-Control-Allow-Origin: *`.
   - Blob Service CORS will also be enabled on the Storage Account (`GET, HEAD, OPTIONS` from `*`) so `<video>`, `<img>`, and PDF previews load cleanly from `$web`.
3. **Partition-Safe Individual Read, Update, and Delete in Cosmos DB (Builder Call):**
   - Because `SiteMedia` is partitioned by `/siteID` while REST URIs follow CW1 Slide 7 (`/api/media/{id}`), `RIPS`, `UIPS`, and `DIPS` will first execute a parameterized Cosmos DB query (`SELECT * FROM c WHERE c.id = @id`) via the Cosmos DB REST/connector action to look up the current document and its `siteID`.
   - In `UIPS` (`PUT /api/media/{id}`), if the user keeps the same `siteID`, the document is replaced in place; if the user changes `siteID` (moving a media record to a different site), `UIPS` deletes the old partition's document and creates the updated document in the new `siteID` partition so partition-key immutability never causes an error.
4. **URI Splitting Helper for Lab 8 / Lab 9 Signed Logic App URLs (Builder Call):**
   - Parameterized Consumption Logic App URLs contain `%7Bid%7D` (or `{id}`) before `?api-version=2016-10-01&sp=...&sig=...`. `js/app.js` will provide a helper `buildItemUrl(templateUrl, id)` that supports both `{id}`/`%7Bid%7D` replacement and Lab 9 `URI0 + id + URI1` splitting so config setup is foolproof.
5. **Documented CW1 → CW2 Refinements (Builder Call for Rubric Section 1):**
   - Added `status` (`Pending Review` / `Approved` / `Action Required`) and `blobName` fields to the CW1 Slide 6 JSON schema to power the Slide 4 wireframe status badges and reliable blob deletion.
   - Added the Python Azure Function (`/api/sas-token` + `/api/site-analytics`) and Azure AI Translator proxy Logic App (`TRANSP`) as CW2's two advanced Azure features.
   - These exact points will be summarized in the video walkthrough script so Gerald earns full marks for explaining CW1-to-CW2 evolution.

---

## 6. What Is Left to the Builder

- Exact globally unique Azure resource names (using suffix `b00994004` or short random alphanumeric suffix as required by Azure global naming rules).
- Exact ARM templates / CLI deployment scripts (`infra/deploy.sh` and workflow JSON templates under `infra/workflows/`) to provision and wire Managed API Connections (`azureblob`, `documentdb`) and all 6 Consumption Logic Apps reproducibly.
- Generating 3 realistic sample construction test files under `sample-media/` (`belfast_concrete_pour.jpg`, `site_progress_walkthrough.mp4`, `structural_inspection_signoff.pdf`) for automated verification and live video demo uploads.
- Authoring the Postman collection (`postman/Cloverleaf-CW2.postman_collection.json`), endpoint URI sheet (`docs/api-uris.md`), CI/CD pipeline (`azure-pipelines.yml`), and timed 5-minute Panopto walkthrough script (`docs/video-walkthrough-script.md`).
