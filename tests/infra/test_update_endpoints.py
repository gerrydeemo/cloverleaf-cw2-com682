import json
from pathlib import Path
import tempfile
import unittest

from scripts.update_endpoints import (
    resolve_callback_url,
    split_parameterized_url,
    write_endpoint_files,
)


class UpdateEndpointsTests(unittest.TestCase):
    def test_resolve_callback_url_handles_string_and_parameterized_arm_callback_object(self):
        self.assertEqual(
            resolve_callback_url("https://prod-01.uksouth.logic.azure.com/api/media?sig=abc"),
            "https://prod-01.uksouth.logic.azure.com/api/media?sig=abc",
        )
        arm_obj = {
            "value": "https://prod-02.uksouth.logic.azure.com:443/workflows/w1/triggers/When_an_HTTP_request_is_received/paths/invoke?api-version=2019-05-01&sig=secret_sig_123",
            "basePath": "https://prod-02.uksouth.logic.azure.com/workflows/w1/triggers/When_an_HTTP_request_is_received/paths/invoke",
            "relativePath": "/api/media/{id}",
            "queries": {
                "api-version": "2016-10-01",
                "sp": "/triggers/When_an_HTTP_request_is_received/run",
                "sv": "1.0",
                "sig": "secret_sig_123",
            },
        }
        resolved = resolve_callback_url(arm_obj)
        self.assertEqual(
            resolved,
            "https://prod-02.uksouth.logic.azure.com/workflows/w1/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/%7Bid%7D?api-version=2016-10-01&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0&sig=secret_sig_123",
        )

    def test_split_parameterized_url_produces_postman_prefix_and_query_suffix(self):
        url = "https://prod-02.uksouth.logic.azure.com/paths/invoke/api/media/%7Bid%7D?api-version=2016-10-01&sig=xyz"
        base, query = split_parameterized_url(url)
        self.assertEqual(base, "https://prod-02.uksouth.logic.azure.com/paths/invoke/api/media/")
        self.assertEqual(query, "?api-version=2016-10-01&sig=xyz")

    def test_write_endpoint_files_updates_config_js_and_api_uris_md_without_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "frontend" / "js").mkdir(parents=True)
            (root / "docs").mkdir(parents=True)
            (root / "postman").mkdir(parents=True)

            (root / "docs" / "api-uris.md").write_text(
                "# URIs\n<!-- LIVE_ENDPOINTS_START -->\nold\n<!-- LIVE_ENDPOINTS_END -->\n",
                encoding="utf-8",
            )
            (root / "postman" / "Cloverleaf-CW2.postman_collection.json").write_text(
                json.dumps({"variable": [{"key": "iups_url", "value": ""}, {"key": "rips_base_url", "value": ""}, {"key": "rips_query", "value": ""}]}),
                encoding="utf-8",
            )

            endpoints = {
                "staticWebUrl": "https://stcloverleaf.z33.web.core.windows.net/",
                "iupsUrl": "https://logic/api/media?sig=1",
                "raiUrl": "https://logic/api/media?sig=2",
                "ripsUrl": "https://logic/api/media/%7Bid%7D?sig=3",
                "uipsUrl": "https://logic/api/media/%7Bid%7D?sig=4",
                "dipsUrl": "https://logic/api/media/%7Bid%7D?sig=5",
                "transpUrl": "https://logic/api/translate?sig=6",
                "functionBaseUrl": "https://func-cloverleaf.azurewebsites.net",
                "blobContainerUrl": "https://stcloverleaf.blob.core.windows.net/site-media",
            }
            write_endpoint_files(root, endpoints)

            cfg_js = (root / "frontend" / "js" / "config.js").read_text(encoding="utf-8")
            self.assertIn("https://func-cloverleaf.azurewebsites.net", cfg_js)
            self.assertIn("https://logic/api/media/%7Bid%7D?sig=3", cfg_js)

            uris_md = (root / "docs" / "api-uris.md").read_text(encoding="utf-8")
            self.assertIn("https://stcloverleaf.z33.web.core.windows.net/", uris_md)
            self.assertIn("IUPS", uris_md)

            col = json.loads((root / "postman" / "Cloverleaf-CW2.postman_collection.json").read_text(encoding="utf-8"))
            vars_map = {v["key"]: v["value"] for v in col["variable"]}
            self.assertEqual(vars_map["iups_url"], "https://logic/api/media?sig=1")
            self.assertEqual(vars_map["rips_base_url"], "https://logic/api/media/")
            self.assertEqual(vars_map["rips_query"], "?sig=3")
