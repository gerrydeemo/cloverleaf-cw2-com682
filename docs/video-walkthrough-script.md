# COM682 Coursework 2 — 5-Minute Panopto Video Walkthrough Script

- **Presenter:** Gerald Dempsey (`B00994004`)
- **Project:** Cloverleaf Industries — Construction Site Progress & Client Sign-Off Portal
- **Target Duration:** **4 minutes 35 seconds** *(strict maximum: 5:00 — camera ON in Panopto Capture)*

---

## Pre-Recording Browser Tabs to Have Open (Left → Right)
1. **Tab 1:** Live Cloverleaf Site Media Portal (`https://<storage>.z33.web.core.windows.net` — Azure Blob `$web` URL)
2. **Tab 2:** `docs/api-uris.md` on GitHub (showing the full REST URI table + repository source files)
3. **Tab 3:** Azure Portal → Resource Group `rg-cloverleaf-cw2` (**Overview / Resource Visualizer**, Storage **Lifecycle management** `cool-after-30-days`, Cosmos DB **Data Explorer** `CloverleafDB/SiteMedia`, and Logic Apps list)
4. **Tab 4:** Azure DevOps → **Pipelines** showing green passing CI/CD runs triggered from GitHub `main`

---

## Timed Walkthrough Script (Mapped to CW2 Marking Rubric)

### [0:00 – 0:35] Intro & Evolution from CW1 Design *(Implementation & Functionality — 35%)*
> "Hi, I'm Gerald Dempsey, student number B00994004. This is my COM682 Coursework 2 cloud-native implementation for **Cloverleaf Industries**, a serverless construction site media portal allowing foremen to upload site progress photos, walkthrough videos, and PDF inspection reports for client milestone sign-off.
>
> Comparing this live build to my **CW1 design**: I kept the exact serverless core—Azure Blob `$web` static hosting, a private `/site-media` container with a 30-day Hot-to-Cool lifecycle rule, Serverless **Cosmos DB** partitioned by `/siteID`, and five Consumption Logic Apps for full CRUD. Two practical refinements I made during CW2 were adding a `status` field (`Pending Review`, `Approved`, `Action Required`) and `blobName` to the CW1 JSON schema to drive the status badges on my wireframe, and adding two advanced Azure features: a **Python v2 Azure Function App** and **Azure AI Translator** via a key-hiding proxy Logic App."

### [0:35 – 2:05] Live Multi-Media CRUD Demo on `$web` *(Implementation & Functionality — 35%)*
1. **Point to URL & Retrieve-All (`RAI`):**
   > "Here is the live portal hosted on Azure Blob Static Website (`$web`). On load, `GET /api/media` (`RAI`) retrieves all records from Cosmos DB, rendering live **photos**, **MP4 videos**, and **PDF reports** across our construction sites, with instant filtering by `siteID` and media type."
2. **Create (`IUPS` — `POST /api/media`):**
   - Select `belfast_concrete_pour.jpg` (or `structural_inspection_signoff.pdf`), pick `site-belfast-01`, enter notes *"North harbour concrete slab poured and ready for client inspection"*, click **Upload Media to Azure**.
   > "Submitting sends `multipart/form-data` to `POST /api/media` (`IUPS`), which uses `triggerFormDataValue()` to store the binary file in `/site-media` and write the JSON metadata document to Cosmos DB, returning `201 Created`."
3. **Retrieve-Individual (`RIPS` — `GET /api/media/{id}`):**
   - Click **View** on the newly uploaded card.
   > "Clicking **View** calls `GET /api/media/{id}` (`RIPS`) and displays the live Cosmos DB NoSQL document, partition key `/siteID`, and private SAS media preview." Close modal.
4. **Update (`UIPS` — `PUT /api/media/{id}`):**
   - Click **Edit** on the card, change `Review Status` from `Pending Review` to `Approved`, append *"Verified by senior engineer"* to Notes, click **Save Changes**.
   > "Clicking **Edit** and saving sends `PUT /api/media/{id}` (`UIPS`), updating the document in Cosmos DB—and even handles moving records across `/siteID` partitions cleanly."
5. **Delete (`DIPS` — `DELETE /api/media/{id}`):**
   - Click the red **Delete** button on an older test card and confirm.
   > "And **Delete** calls `DELETE /api/media/{id}` (`DIPS`), removing both the raw blob from `/site-media` and the JSON record from Cosmos DB."

### [2:05 – 3:10] Two Advanced Azure Features Live *(Advanced Azure Features — 20%)*
1. **Advanced Feature 1 — Azure Functions (Python v2 Serverless Compute):**
   - Point to the green `Private /site-media · Read SAS Active` badge in the navbar and the 4 KPI cards at the top (`#analyticsStrip`).
   > "My first advanced feature is a **Python v2 Azure Function App** with two HTTP endpoints. First, `/api/sas-token` generates short-lived 60-minute read-only SAS tokens so our `/site-media` container has anonymous public access completely disabled for GDPR and client privacy, fulfilling my CW1 security design. Second, `/api/site-analytics` queries Cosmos DB in real time to compute total uploads by site, client sign-off approval readiness percentage, multimedia mix, and 30-day Hot-to-Cool storage tiering projections."
2. **Advanced Feature 2 — Azure AI Translator (`F0`) + Key-Hiding Proxy Logic App:**
   - Choose `Translate → Polish` (or `Spanish`), click **Translate** right on a media card (and optionally click **Translate** in the left-hand AI Site Note Translator panel).
   > "My second advanced feature integrates **Azure AI Translator** (`F0` tier) through a **Proxy Consumption Logic App** (`la-cloverleaf-transp`). Because construction crews and international clients often work across languages, foremen notes translate in one click, while the Cognitive Services subscription key stays encrypted server-side in the Logic App rather than exposed in browser JavaScript."

### [3:10 – 4:05] Azure Portal Resources & REST Endpoint URIs *(Azure Cloud Resources — 35%)*
1. **Switch to Tab 2 (`docs/api-uris.md`):**
   > "Here is my full REST URI table showing the verbs, relative paths (`/api/media` and `/api/media/{id}`), and live invoke URIs across all Logic Apps and Azure Functions."
2. **Switch to Tab 3 (Azure Portal — `rg-cloverleaf-cw2`):**
   - Show the resource list (Storage Account, Serverless Cosmos DB, 6 Consumption Logic Apps, Azure AI Translator, Python Function App).
   - Briefly click **Storage Account → Lifecycle management** (`cool-after-30-days` rule on `site-media/`) and **Cosmos DB → Data Explorer** (`CloverleafDB` → `SiteMedia` partitioned by `/siteID`).
   > "In Azure Portal inside `rg-cloverleaf-cw2`, every service runs on Serverless, Consumption, or Free tiers—including our `cool-after-30-days` Blob lifecycle policy and `SiteMedia` Cosmos container partitioned on `/siteID`."

### [4:05 – 4:40] GitHub & Azure DevOps CI/CD Pipeline + Wrap-Up *(CI/CD & Presentation — 35% + 10%)*
- **Switch to Tab 4 (Azure DevOps Pipelines):**
  - Open the latest green run on `main`, showing the stages: Frontend Node unit tests, Python Functions & ARM contract tests, `ArchiveFiles@2`, `PublishBuildArtifacts@1` (`cloverleaf-web-drop`), and automated `$web` static website deployment.
  > "Finally, the codebase is hosted on **GitHub** and connected to **Azure DevOps Pipelines** via `azure-pipelines.yml`. Every push to `main` automatically runs our Node and Python test suites, archives and publishes the web build artifact, and deploys the updated portal straight to Azure Blob `$web`. Thank you for watching!"
