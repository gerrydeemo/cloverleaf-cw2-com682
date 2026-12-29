from __future__ import annotations

import json
import logging
import os

import azure.functions as func
from azure.cosmos import CosmosClient

try:
    from .analytics import build_read_sas_payload, compute_site_analytics, cors_headers
except ImportError:
    from analytics import build_read_sas_payload, compute_site_analytics, cors_headers

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


def _json_response(payload: dict, status_code: int = 200) -> func.HttpResponse:
    headers = cors_headers()
    headers["Content-Type"] = "application/json"
    return func.HttpResponse(
        body=json.dumps(payload),
        status_code=status_code,
        headers=headers,
        mimetype="application/json",
    )


@app.route(route="sas-token", methods=["GET", "OPTIONS"])
def sas_token(req: func.HttpRequest) -> func.HttpResponse:
    if req.method == "OPTIONS":
        return func.HttpResponse(status_code=200, headers=cors_headers())

    account_name = os.environ.get("BLOB_ACCOUNT_NAME", "").strip()
    account_key = os.environ.get("BLOB_ACCOUNT_KEY", "").strip()
    container_name = os.environ.get("BLOB_CONTAINER_NAME", "site-media").strip() or "site-media"

    if not account_name or not account_key:
        logging.error("Missing BLOB_ACCOUNT_NAME or BLOB_ACCOUNT_KEY configuration.")
        return _json_response(
            {"error": "Storage SAS configuration is missing on the Function App."},
            status_code=500,
        )

    try:
        payload = build_read_sas_payload(
            account_name=account_name,
            account_key=account_key,
            container_name=container_name,
            expiry_minutes=60,
        )
        return _json_response(payload, status_code=200)
    except Exception as exc:
        logging.exception("Failed to generate Blob Read SAS token: %s", exc)
        return _json_response({"error": "Failed to generate SAS token."}, status_code=500)


@app.route(route="site-analytics", methods=["GET", "OPTIONS"])
def site_analytics(req: func.HttpRequest) -> func.HttpResponse:
    if req.method == "OPTIONS":
        return func.HttpResponse(status_code=200, headers=cors_headers())

    cosmos_endpoint = os.environ.get("COSMOS_ENDPOINT", "").strip()
    cosmos_key = os.environ.get("COSMOS_KEY", "").strip()
    database_name = os.environ.get("COSMOS_DATABASE", "CloverleafDB").strip() or "CloverleafDB"
    container_name = os.environ.get("COSMOS_CONTAINER", "SiteMedia").strip() or "SiteMedia"

    if not cosmos_endpoint or not cosmos_key:
        logging.error("Missing COSMOS_ENDPOINT or COSMOS_KEY configuration.")
        return _json_response(
            {"error": "Cosmos DB configuration is missing on the Function App."},
            status_code=500,
        )

    try:
        client = CosmosClient(url=cosmos_endpoint, credential=cosmos_key)
        container = client.get_database_client(database_name).get_container_client(container_name)
        items = list(
            container.query_items(
                query="SELECT c.id, c.siteID, c.mediaType, c.fileName, c.status, c.uploadedAt FROM c",
                enable_cross_partition_query=True,
            )
        )
        summary = compute_site_analytics(items)
        return _json_response(summary, status_code=200)
    except Exception as exc:
        logging.exception("Failed to compute site analytics: %s", exc)
        return _json_response({"error": "Failed to query site analytics."}, status_code=500)
