# Cloverleaf Industries — RESTful Endpoint URIs & Azure Resource Map

- **Student:** Gerald Dempsey (`B00994004`)
- **Module:** `COM682 Cloud Native Development` — Coursework 2
- **Resource Group:** `rg-cloverleaf-cw2`

## 1. Hosted Endpoints Summary

<!-- LIVE_ENDPOINTS_START -->
| Func Identifier | HTTP Verb | Relative Path | Azure Service | Live URI |
| :--- | :--- | :--- | :--- | :--- |
| **STATIC WEB (`$web`)** | `GET` | `/` | Azure Blob Storage Static Website | `https://stcloverleafd706d5c9.z28.web.core.windows.net/` |
| **IUPS** (Create) | `POST` | `/api/media` | Consumption Logic App (`la-cloverleaf-iups`) | `https://prod-25.francecentral.logic.azure.com/workflows/2172b6d938904c668ac3a073c77471ba/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media?api-version=2019-05-01&sig=saQqFHO3EUbDFLHPFmBvjUqjMO7v239zWhNG9fSFac8&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **RAI** (Retrieve All) | `GET` | `/api/media` | Consumption Logic App (`la-cloverleaf-rai`) | `https://prod-16.francecentral.logic.azure.com/workflows/37d453b7926e464b85a5d8b3a201f899/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media?api-version=2019-05-01&sig=IFExS4_om9PYfa7jbS40WLMAx_7WN3NrehAbCQhh1YM&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **RIPS** (Retrieve One) | `GET` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-rips`) | `https://prod-01.francecentral.logic.azure.com/workflows/d680a2e3ad684d458eeca075f41cb18f/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/%7Bid%7D?api-version=2019-05-01&sig=8HKG0zbM4zVV9UYyx4AkEehrILbZyOMuZg0RFXJ5NlE&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **UIPS** (Update) | `PUT` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-uips`) | `https://prod-20.francecentral.logic.azure.com/workflows/76e8985977824012b9e0c11b2a7af005/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/%7Bid%7D?api-version=2019-05-01&sig=aOWwV67oyH9Gzeg0JLciWLq8n9Wt9P33JFEqZOV8Amo&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **DIPS** (Delete) | `DELETE` | `/api/media/{id}` | Consumption Logic App (`la-cloverleaf-dips`) | `https://prod-28.francecentral.logic.azure.com/workflows/13cc2d43a75b47a088876acbede8995e/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/%7Bid%7D?api-version=2019-05-01&sig=TrRdS91odHkvBvUQjXsemJdcpn0_2pHZRjjn3oPUyF0&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **TRANSP** (AI Proxy) | `POST` | `/api/translate` | Consumption Logic App (`la-cloverleaf-transp`) + Azure AI Translator (`F0`) | `https://prod-01.francecentral.logic.azure.com/workflows/d92d49daafa74a59b98ff4c2b8481175/triggers/When_an_HTTP_request_is_received/paths/invoke/api/translate?api-version=2019-05-01&sig=lFi0SZeA3e2w8o2ASHBs8KADsFc35YWwUG_OQotQr4U&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0` |
| **FUNC-SAS** | `GET` | `/api/sas-token` | Python v2 Azure Function App | `https://func-cloverleaf-d706d5c9.azurewebsites.net/api/sas-token` |
| **FUNC-ANALYTICS** | `GET` | `/api/site-analytics` | Python v2 Azure Function App | `https://func-cloverleaf-d706d5c9.azurewebsites.net/api/site-analytics` |
<!-- LIVE_ENDPOINTS_END -->

## 2. Security & Contract Notes
- **Private Media Storage:** `/site-media` has `publicAccess: None` (`allowBlobPublicAccess: false`). Media previews in the portal use 60-minute read-only container SAS tokens issued dynamically by `GET /api/sas-token`.
- **Key Hiding Proxy:** `la-cloverleaf-transp` holds the Azure AI Translator `Ocp-Apim-Subscription-Key` as an encrypted workflow `SecureString` parameter so zero API keys appear in browser code or Git.
- **Partition Key Safety:** Cosmos DB `CloverleafDB` / `SiteMedia` is partitioned by `/siteID`; `UIPS` supports both in-partition updates and cross-partition `siteID` moves cleanly.
