# Cloverleaf Industries — RESTful Endpoint URIs & Azure Resource Map

- **Student:** Gerald Dempsey (`B00994004`)
- **Module:** `COM682 Cloud Native Development` — Coursework 2
- **Resource Group:** `rg-cloverleaf-cw2`

## 1. Hosted Endpoints Summary

<!-- LIVE_ENDPOINTS_START -->
| Func Identifier | HTTP Verb | Relative Path | Azure Service | Live URI |
| :--- | :--- | :--- | :--- | :--- |
| **STATIC WEB (`$web`)** | `GET` | `/` | Azure Blob Storage Static Website | *(populated on deploy)* |
| **IUPS** (Create) | `POST` | `/api/media` | Consumption Logic App (`la-cloverleaf-iups`) | *(populated on deploy)* |
| **RAI** (Retrieve All) | `GET` | `/api/media` | Consumption Logic App (`la-cloverleaf-rai`) | *(populated on deploy)* |
| **RIPS** (Retrieve One) | `GET` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-rips`) | *(populated on deploy)* |
| **UIPS** (Update) | `PUT` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-uips`) | *(populated on deploy)* |
| **DIPS** (Delete) | `DELETE` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-dips`) | *(populated on deploy)* |
| **TRANSP** (AI Proxy) | `POST` | `/api/translate` | Consumption Logic App (`la-cloverleaf-transp`) + Azure AI Translator (`F0`) | *(populated on deploy)* |
| **FUNC-SAS** | `GET` | `/api/sas-token` | Python v2 Azure Function App | *(populated on deploy)* |
| **FUNC-ANALYTICS** | `GET` | `/api/site-analytics` | Python v2 Azure Function App | *(populated on deploy)* |
<!-- LIVE_ENDPOINTS_END -->

## 2. Security & Contract Notes
- **Private Media Storage:** `/site-media` has `publicAccess: None` (`allowBlobPublicAccess: false`). Media previews in the portal use 60-minute read-only container SAS tokens issued dynamically by `GET /api/sas-token`.
- **Key Hiding Proxy:** `la-cloverleaf-transp` holds the Azure AI Translator `Ocp-Apim-Subscription-Key` as an encrypted workflow `SecureString` parameter so zero API keys appear in browser code or Git.
- **Partition Key Safety:** Cosmos DB `CloverleafDB` / `SiteMedia` is partitioned by `/siteID`; `UIPS` supports both in-partition updates and cross-partition `siteID` moves cleanly.
