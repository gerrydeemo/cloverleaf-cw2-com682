import base64
from datetime import datetime, timezone, timedelta
import json
import os
import unittest
from unittest.mock import patch

from functions.analytics import (
    build_read_sas_payload,
    compute_site_analytics,
    cors_headers,
)


class AnalyticsTests(unittest.TestCase):
    def test_empty_documents_returns_zero_metrics_without_division_error(self):
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        res = compute_site_analytics([], now_utc=now)
        self.assertEqual(res["totalUploads"], 0)
        self.assertEqual(res["bySite"], {})
        self.assertEqual(
            res["byMediaCategory"],
            {"photos": 0, "videos": 0, "pdfs": 0, "other": 0},
        )
        self.assertEqual(res["clientSignOffReadinessPct"], 0.0)
        self.assertEqual(res["lifecycleTieringSummary"]["coolEligibleCount"], 0)
        self.assertEqual(res["lifecycleTieringSummary"]["hotCount"], 0)
        self.assertEqual(res["lifecycleTieringSummary"]["coolAfterDays"], 30)

    def test_mixed_media_statuses_and_malformed_timestamps(self):
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        old_iso = (now - timedelta(days=45)).isoformat().replace("+00:00", "Z")
        recent_iso = (now - timedelta(days=5)).isoformat()
        docs = [
            {
                "id": "1",
                "siteID": "site-belfast-01",
                "mediaType": "image/jpeg",
                "status": "Approved",
                "uploadedAt": old_iso,
            },
            {
                "id": "2",
                "siteID": "site-belfast-01",
                "mediaType": "video/mp4",
                "status": "Pending Review",
                "uploadedAt": recent_iso,
            },
            {
                "id": "3",
                "siteID": "site-derry-01",
                "mediaType": "application/pdf",
                "status": "Approved",
                "uploadedAt": "not-a-date",
            },
        ]
        res = compute_site_analytics(docs, now_utc=now)
        self.assertEqual(res["totalUploads"], 3)
        self.assertEqual(res["bySite"], {"site-belfast-01": 2, "site-derry-01": 1})
        self.assertEqual(
            res["byMediaCategory"],
            {"photos": 1, "videos": 1, "pdfs": 1, "other": 0},
        )
        self.assertEqual(res["byStatus"], {"Approved": 2, "Pending Review": 1})
        self.assertAlmostEqual(res["clientSignOffReadinessPct"], 66.7, places=1)
        self.assertEqual(res["lifecycleTieringSummary"]["coolEligibleCount"], 1)
        self.assertEqual(res["lifecycleTieringSummary"]["hotCount"], 2)

    def test_build_read_sas_payload_generates_signed_read_only_token(self):
        fake_key = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        now = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
        payload = build_read_sas_payload(
            "stcloverleaf",
            fake_key,
            "site-media",
            now_utc=now,
            expiry_minutes=60,
        )
        self.assertIn("sp=r", payload["sasToken"])
        self.assertIn("sig=", payload["sasToken"])
        self.assertFalse(payload["sasToken"].startswith("?"))
        self.assertEqual(
            payload["containerUrl"],
            "https://stcloverleaf.blob.core.windows.net/site-media",
        )
        self.assertEqual(payload["expiresAt"], "2026-12-29T16:00:00Z")
        self.assertEqual(cors_headers()["Access-Control-Allow-Origin"], "*")

    def test_http_sas_token_endpoint_handles_options_and_get(self):
        import azure.functions as func
        from functions.function_app import sas_token

        opt_req = func.HttpRequest(
            method="OPTIONS",
            body=b"",
            url="https://example.azurewebsites.net/api/sas-token",
        )
        opt_resp = sas_token(opt_req)
        self.assertEqual(opt_resp.status_code, 200)
        self.assertEqual(opt_resp.headers["Access-Control-Allow-Origin"], "*")

        fake_key = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
        with patch.dict(
            os.environ,
            {
                "BLOB_ACCOUNT_NAME": "stcloverleaf",
                "BLOB_ACCOUNT_KEY": fake_key,
                "BLOB_CONTAINER_NAME": "site-media",
            },
            clear=False,
        ):
            get_req = func.HttpRequest(
                method="GET",
                body=b"",
                url="https://example.azurewebsites.net/api/sas-token",
            )
            get_resp = sas_token(get_req)
            self.assertEqual(get_resp.status_code, 200)
            self.assertEqual(get_resp.headers["Access-Control-Allow-Origin"], "*")
            body = json.loads(get_resp.get_body().decode("utf-8"))
            self.assertIn("sp=r", body["sasToken"])
            self.assertEqual(
                body["containerUrl"],
                "https://stcloverleaf.blob.core.windows.net/site-media",
            )
