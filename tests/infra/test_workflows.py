import json
from pathlib import Path
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _collect_response_actions(actions_dict: dict) -> list[dict]:
    found = []
    if not isinstance(actions_dict, dict):
        return found
    for action in actions_dict.values():
        if not isinstance(action, dict):
            continue
        if action.get("type") == "Response":
            found.append(action)
        if "actions" in action:
            found.extend(_collect_response_actions(action["actions"]))
        if "else" in action and isinstance(action["else"], dict):
            found.extend(_collect_response_actions(action["else"].get("actions", {})))
    return found


class WorkflowAndInfraTests(unittest.TestCase):
    def test_lifecycle_policy_tiers_site_media_to_cool_after_30_days(self):
        policy_path = REPO_ROOT / "infra" / "lifecycle-policy.json"
        self.assertTrue(policy_path.exists(), "infra/lifecycle-policy.json must exist")
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        rules = policy["rules"]
        self.assertEqual(len(rules), 1)
        rule = rules[0]
        self.assertEqual(rule["name"], "cool-after-30-days")
        self.assertTrue(rule["enabled"])
        filters = rule["definition"]["filters"]
        self.assertEqual(filters["blobTypes"], ["blockBlob"])
        self.assertEqual(filters["prefixMatch"], ["site-media/"])
        cool = rule["definition"]["actions"]["baseBlob"]["tierToCool"]
        self.assertEqual(cool["daysAfterModificationGreaterThan"], 30)

    def test_arm_template_defines_connections_secure_params_and_six_workflows(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        for secret_param in ("storageAccountKey", "cosmosAccountKey", "translatorKey"):
            self.assertEqual(tpl["parameters"][secret_param]["type"], "securestring")

        connections = [
            r for r in tpl["resources"] if r["type"] == "Microsoft.Web/connections"
        ]
        workflows = [
            r for r in tpl["resources"] if r["type"] == "Microsoft.Logic/workflows"
        ]
        self.assertEqual(len(connections), 2)
        self.assertEqual({r["name"] for r in workflows}, {
            "la-cloverleaf-iups",
            "la-cloverleaf-rai",
            "la-cloverleaf-rips",
            "la-cloverleaf-uips",
            "la-cloverleaf-dips",
            "la-cloverleaf-transp",
        })
        self.assertEqual(set(tpl["outputs"].keys()), {
            "iupsUrl",
            "raiUrl",
            "ripsUrl",
            "uipsUrl",
            "dipsUrl",
            "transpUrl",
        })

    def test_every_workflow_has_expected_method_relative_path_options_and_cors(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        expected_triggers = {
            "la-cloverleaf-iups": ("POST", "/api/media"),
            "la-cloverleaf-rai": ("GET", "/api/media"),
            "la-cloverleaf-rips": ("GET", "/api/media/{id}"),
            "la-cloverleaf-uips": ("PUT", "/api/media/{id}"),
            "la-cloverleaf-dips": ("DELETE", "/api/media/{id}"),
            "la-cloverleaf-transp": ("POST", "/api/translate"),
        }
        for res in tpl["resources"]:
            if res["type"] != "Microsoft.Logic/workflows":
                continue
            name = res["name"]
            defn = res["properties"]["definition"]
            trig = defn["triggers"]["When_an_HTTP_request_is_received"]["inputs"]
            exp_method, exp_path = expected_triggers[name]
            self.assertEqual(trig["method"], exp_method, f"Wrong method on {name}")
            self.assertEqual(trig["relativePath"], exp_path, f"Wrong path on {name}")

            actions = defn["actions"]
            self.assertIn("Handle_OPTIONS_Preflight", actions, f"Missing OPTIONS handler on {name}")
            responses = _collect_response_actions(actions)
            self.assertGreaterEqual(len(responses), 2, f"Expected >=2 responses on {name}")
            for resp in responses:
                headers = resp["inputs"].get("headers", {})
                self.assertEqual(
                    headers.get("Access-Control-Allow-Origin"),
                    "*",
                    f"Missing CORS header on Response in {name}",
                )

    def test_iups_sanitizes_blob_name_and_preserves_cw1_schema_fields(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        iups = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-iups")
        iups_json = json.dumps(iups["properties"]["definition"])
        for ch in ("' '", "'#'", "'('", "')'"):
            self.assertIn(f"replace(", iups_json)
            self.assertIn(ch, iups_json)

        main_actions = iups["properties"]["definition"]["actions"]["Handle_OPTIONS_Preflight"]["else"]["actions"]
        self.assertIn(
            "Parse_Form_Fields",
            main_actions,
            "IUPS must coerce multipart ContentData objects to strings via Compose @{triggerFormDataValue(...)} before replace()/concat()",
        )
        self.assertEqual(main_actions["Parse_Form_Fields"]["type"], "Compose")
        self.assertNotIn("replace(triggerFormDataValue(", iups_json)
        self.assertNotIn("replace(replace(replace(replace(replace(triggerFormDataValue(", iups_json)

        doc_body = main_actions["Create_or_update_document_(V3)"]["inputs"]["body"]
        expected_fields = {
            "id",
            "siteID",
            "userID",
            "userName",
            "fileName",
            "mediaType",
            "notes",
            "status",
            "uploadedAt",
            "filePath",
            "blobName",
            "fileLocator",
        }
        self.assertEqual(set(doc_body.keys()), expected_fields)
        self.assertEqual(main_actions["Response_Created"]["inputs"]["statusCode"], 201)

    def test_uips_handles_cross_partition_site_id_change_and_transp_hides_key(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        uips = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-uips")
        uips_str = json.dumps(uips["properties"]["definition"])
        self.assertIn("If_Partition_Changed", uips_str)
        self.assertIn("Delete_old_partition_document", uips_str)
        self.assertIn("x-ms-documentdb-raw-partitionkey", uips_str)

        transp = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-transp")
        self.assertIn("translatorKey", transp["properties"]["parameters"])
        transp_def_str = json.dumps(transp["properties"]["definition"])
        self.assertIn("@parameters('translatorKey')", transp_def_str)
        self.assertNotIn("REPLACE_WITH_YOUR_TRANSLATOR_KEY", transp_def_str)

    def test_sample_media_generator_produces_valid_jpg_mp4_and_pdf_under_5mb(self):
        import importlib.util

        script_path = REPO_ROOT / "sample-media" / "generate_samples.py"
        self.assertTrue(script_path.exists(), "sample-media/generate_samples.py must exist")
        spec = importlib.util.spec_from_file_location("generate_samples", script_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            files = mod.generate_all_samples(tmp_path)
            jpg = tmp_path / "belfast_concrete_pour.jpg"
            mp4 = tmp_path / "site_progress_walkthrough.mp4"
            pdf = tmp_path / "structural_inspection_signoff.pdf"
            self.assertEqual(set(files), {jpg, mp4, pdf})

            jpg_bytes = jpg.read_bytes()
            mp4_bytes = mp4.read_bytes()
            pdf_bytes = pdf.read_bytes()

            self.assertTrue(jpg_bytes.startswith(b"\xff\xd8\xff"))
            self.assertTrue(jpg_bytes.endswith(b"\xff\xd9"))
            self.assertEqual(mp4_bytes[4:8], b"ftyp")
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"%%EOF", pdf_bytes)

            total_bytes = len(jpg_bytes) + len(mp4_bytes) + len(pdf_bytes)
            self.assertLess(total_bytes, 5 * 1024 * 1024)

    def test_iups_form_str_guards_brace_prefixed_plain_notes(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        iups = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-iups")
        main_actions = iups["properties"]["definition"]["actions"]["Handle_OPTIONS_Preflight"]["else"]["actions"]
        notes_expr = main_actions["Parse_Form_Fields"]["inputs"]["notes"]
        self.assertIn('"$content"', notes_expr)
        self.assertIn('"$content-type"', notes_expr)

    def test_transp_enables_secure_data_inputs_in_run_history(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        transp = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-transp")
        main_actions = transp["properties"]["definition"]["actions"]["Handle_OPTIONS_Preflight"]["else"]["actions"]
        http_act = main_actions["Call_Translator_endpoint"]
        self.assertEqual(
            http_act.get("runtimeConfiguration", {}).get("secureData", {}).get("properties"),
            ["inputs"],
        )

    def test_dips_only_deletes_cosmos_doc_when_blob_delete_succeeds_or_404s(self):
        from infra.build_arm_template import build_arm_template

        tpl = build_arm_template()
        dips = next(r for r in tpl["resources"] if r["name"] == "la-cloverleaf-dips")
        dips_str = json.dumps(dips["properties"]["definition"])
        self.assertIn("Check_Blob_Delete_Status", dips_str)
        self.assertIn("404", dips_str)
        self.assertIn("Response_Blob_Delete_Failed", dips_str)

    def test_sample_mp4_mvhd_and_avc1_boxes_conform_to_iso_14496_12(self):
        import importlib.util
        import struct

        script_path = REPO_ROOT / "sample-media" / "generate_samples.py"
        spec = importlib.util.spec_from_file_location("generate_samples", script_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        mp4_bytes = mod._build_valid_mp4()
        # Locate 'mvhd' and 'avc1' boxes and assert exact ISO 14496-12 byte lengths
        mvhd_idx = mp4_bytes.index(b"mvhd")
        mvhd_size = struct.unpack(">I", mp4_bytes[mvhd_idx - 4 : mvhd_idx])[0]
        self.assertEqual(mvhd_size, 108, f"ISO 14496-12 v0 mvhd box must be 108 bytes, got {mvhd_size}")

        avc1_idx = mp4_bytes.rindex(b"avc1")
        avcc_idx = mp4_bytes.rindex(b"avcC")
        # avc1 header (8) + VisualSampleEntry fixed fields (78) = 86 bytes before avcC size field (avcc_idx - 4)
        self.assertEqual((avcc_idx - 4) - (avc1_idx - 4), 86, "avc1 VisualSampleEntry header before avcC must be 86 bytes")
