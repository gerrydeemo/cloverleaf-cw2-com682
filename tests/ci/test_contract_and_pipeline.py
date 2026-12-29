import json
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]


class ContractAndPipelineTests(unittest.TestCase):
    def test_azure_pipelines_yml_validates_archives_publishes_and_conditionally_deploys(self):
        yml_path = REPO_ROOT / "azure-pipelines.yml"
        self.assertTrue(yml_path.exists(), "azure-pipelines.yml must exist")
        content = yml_path.read_text(encoding="utf-8")

        self.assertIn("main", content)
        self.assertIn("node --test tests/frontend/api.test.mjs", content)
        self.assertIn("unittest discover -s tests", content)
        self.assertIn("ArchiveFiles@2", content)
        self.assertIn("PublishBuildArtifacts@1", content)
        self.assertIn("cloverleaf-web-drop", content)
        self.assertIn("az storage blob upload-batch", content)
        self.assertIn("AZURE_STORAGE_ACCOUNT", content)
        self.assertIn("AZURE_STORAGE_SAS_TOKEN", content)

        for secret_marker in ("AccountKey=", "Ocp-Apim-Subscription-Key: ", "sig="):
            self.assertNotIn(secret_marker, content)

    def test_azure_pipelines_checks_secret_sas_inside_bash_not_yaml_condition(self):
        yml_path = REPO_ROOT / "azure-pipelines.yml"
        content = yml_path.read_text(encoding="utf-8")
        self.assertNotIn("ne(variables['AZURE_STORAGE_SAS_TOKEN'], '')", content)
        self.assertIn("condition: succeeded()", content)
        self.assertIn('if [ -z "${AZURE_STORAGE_ACCOUNT:-}" ] || [ -z "${AZURE_STORAGE_SAS_TOKEN:-}" ]', content)

    def test_postman_collection_v21_covers_all_eight_endpoints_with_assertions_and_variables(self):
        col_path = REPO_ROOT / "postman" / "Cloverleaf-CW2.postman_collection.json"
        self.assertTrue(col_path.exists(), "Postman collection must exist")
        col = json.loads(col_path.read_text(encoding="utf-8"))

        self.assertEqual(
            col["info"]["schema"],
            "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        )
        items = col["item"]
        self.assertEqual(len(items), 8)

        methods = [it["request"]["method"] for it in items]
        self.assertEqual(
            methods,
            ["GET", "GET", "POST", "GET", "GET", "PUT", "POST", "DELETE"],
        )

        for it in items:
            events = [ev for ev in it.get("event", []) if ev.get("listen") == "test"]
            self.assertTrue(events, f"Missing test script on {it['name']}")
            script_text = "\n".join(events[0]["script"]["exec"])
            self.assertIn("pm.test(", script_text)

        var_keys = {v["key"] for v in col.get("variable", [])}
        expected_vars = {
            "iups_url",
            "rai_url",
            "rips_base_url",
            "rips_query",
            "uips_base_url",
            "uips_query",
            "dips_base_url",
            "dips_query",
            "transp_url",
            "function_base_url",
            "record_id",
        }
        self.assertTrue(expected_vars.issubset(var_keys))

    def test_api_uris_and_video_walkthrough_script_cover_all_cw2_rubric_sections(self):
        uris_path = REPO_ROOT / "docs" / "api-uris.md"
        script_path = REPO_ROOT / "docs" / "video-walkthrough-script.md"
        self.assertTrue(uris_path.exists(), "docs/api-uris.md must exist")
        self.assertTrue(script_path.exists(), "docs/video-walkthrough-script.md must exist")

        uris_text = uris_path.read_text(encoding="utf-8")
        for id_code in ("IUPS", "RAI", "RIPS", "UIPS", "DIPS", "TRANSP", "/api/sas-token", "/api/site-analytics"):
            self.assertIn(id_code, uris_text)

        script_text = script_path.read_text(encoding="utf-8")
        for required_topic in (
            "35%",
            "20%",
            "10%",
            "CW1",
            "Cosmos DB",
            "cool-after-30-days",
            "Azure DevOps",
            "Azure Functions",
            "Azure AI Translator",
        ):
            self.assertIn(required_topic, script_text)
