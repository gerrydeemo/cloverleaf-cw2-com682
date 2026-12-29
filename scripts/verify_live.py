from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
import uuid

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_live_config() -> dict[str, str]:
    cfg_text = (REPO_ROOT / "frontend" / "js" / "config.js").read_text(encoding="utf-8")
    m = re.search(r"window\.CLOVERLEAF_CONFIG\s*=\s*(\{.*?\});", cfg_text, flags=re.S)
    if not m:
        raise RuntimeError("Could not parse window.CLOVERLEAF_CONFIG from frontend/js/config.js")
    cfg = json.loads(m.group(1))
    env_json = REPO_ROOT / ".env.endpoints.json"
    if env_json.exists():
        extra = json.loads(env_json.read_text(encoding="utf-8"))
        if extra.get("staticWebUrl"):
            cfg["staticWebUrl"] = extra["staticWebUrl"]
    else:
        uris_text = (REPO_ROOT / "docs" / "api-uris.md").read_text(encoding="utf-8")
        m_web = re.search(r"STATIC WEB.*?`(https://[^`]+)`", uris_text)
        if m_web:
            cfg["staticWebUrl"] = m_web.group(1)
    return cfg


def _build_item_url(template_url: str, item_id: str) -> str:
    cleaned = template_url.strip().replace("/:id", "")
    enc = quote(item_id, safe="")
    q = cleaned.find("?")
    path_part = cleaned[:q] if q >= 0 else cleaned
    query_part = cleaned[q:] if q >= 0 else ""
    for tok in ("%7Bid%7D", "%7bid%7d", "{id}"):
        if tok in path_part:
            return path_part.replace(tok, enc) + query_part
    return path_part.rstrip("/") + "/" + enc + query_part


def _http(
    method: str,
    url: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 45,
) -> tuple[int, dict[str, str], bytes]:
    req = Request(url=url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, resp.read()
    except HTTPError as err:
        hdrs = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
        return err.code, hdrs, err.read()


def _encode_multipart(fields: dict[str, str], file_field: str, file_name: str, mime_type: str, file_bytes: bytes) -> tuple[str, bytes]:
    boundary = f"----CloverleafBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(f"{v}\r\n".encode("utf-8"))

    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_name}"\r\n'.encode("utf-8")
    )
    chunks.append(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    chunks.append(file_bytes)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return f"multipart/form-data; boundary={boundary}", b"".join(chunks)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def run_verification(read_only: bool = False) -> None:
    cfg = _load_live_config()
    for key in ("iupsUrl", "raiUrl", "ripsUrl", "uipsUrl", "dipsUrl", "transpUrl", "functionBaseUrl", "blobContainerUrl"):
        _assert(bool(cfg.get(key)), f"Missing endpoint '{key}' in frontend/js/config.js")

    # 1. Static Website ($web)
    if cfg.get("staticWebUrl"):
        st, _, html_bytes = _http("GET", cfg["staticWebUrl"])
        _assert(st == 200, f"$web static site returned {st}")
        _assert(b"Cloverleaf Industries" in html_bytes, "$web HTML missing Cloverleaf Industries title")
        print(f"[PASS 1/9] Static Website ($web) live at {cfg['staticWebUrl']} (200 OK)")
    else:
        print("[WARN 1/9] staticWebUrl not found in metadata; skipping $web root check")

    # 2. CORS / OPTIONS preflight checks
    for label, url, verb in [
        ("UIPS", _build_item_url(cfg["uipsUrl"], "rec_probe"), "PUT"),
        ("DIPS", _build_item_url(cfg["dipsUrl"], "rec_probe"), "DELETE"),
        ("TRANSP", cfg["transpUrl"], "POST"),
        ("FUNC-SAS", f"{cfg['functionBaseUrl']}/api/sas-token", "GET"),
    ]:
        st, hdrs, _ = _http(
            "OPTIONS",
            url,
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": verb,
                "Access-Control-Request-Headers": "content-type",
            },
        )
        _assert(st in (200, 204), f"OPTIONS preflight to {label} returned {st}")
    print("[PASS 2/9] Browser OPTIONS preflight succeeded across UIPS, DIPS, TRANSP, and Function App")

    if read_only:
        st_rai, hdrs_rai, body_rai = _http("GET", cfg["raiUrl"])
        _assert(st_rai == 200, f"RAI returned {st_rai}")
        _assert(hdrs_rai.get("access-control-allow-origin") == "*", "RAI missing CORS header")
        records = json.loads(body_rai.decode("utf-8"))
        st_sas, _, body_sas = _http("GET", f"{cfg['functionBaseUrl']}/api/sas-token")
        _assert(st_sas == 200, f"SAS function returned {st_sas}")
        st_an, _, body_an = _http("GET", f"{cfg['functionBaseUrl']}/api/site-analytics")
        _assert(st_an == 200, f"Analytics function returned {st_an}")
        stats = json.loads(body_an.decode("utf-8"))
        print(f"[PASS READ-ONLY] RAI returned {len(records)} live records; Function SAS & Analytics 200 OK ({stats.get('totalUploads')} uploads)")
        return

    # Clean any previous records first so the demo gallery starts with 3 crisp seeded items at the end
    st_init, _, body_init = _http("GET", cfg["raiUrl"])
    if st_init == 200:
        existing = json.loads(body_init.decode("utf-8"))
        if isinstance(existing, list):
            for old_doc in existing:
                if isinstance(old_doc, dict) and old_doc.get("id"):
                    _http("DELETE", _build_item_url(cfg["dipsUrl"], old_doc["id"]))

    # 3. Upload Photo, MP4 Video, PDF Report, plus a 4th special-filename record for PUT+DELETE test
    samples_dir = REPO_ROOT / "sample-media"
    uploads_spec = [
        (
            "belfast_concrete_pour.jpg",
            samples_dir / "belfast_concrete_pour.jpg",
            "image/jpeg",
            "site-belfast-01",
            "Approved",
            "North Harbour foundation slab concrete pour completed and ultrasonic cure verified.",
        ),
        (
            "site_progress_walkthrough.mp4",
            samples_dir / "site_progress_walkthrough.mp4",
            "video/mp4",
            "site-belfast-02",
            "Approved",
            "City Quays Level 3 structural steel walkthrough video for client milestone sign-off.",
        ),
        (
            "structural_inspection_signoff.pdf",
            samples_dir / "structural_inspection_signoff.pdf",
            "application/pdf",
            "site-derry-01",
            "Pending Review",
            "Foyle Bridge structural inspection certificate awaiting final client review.",
        ),
        (
            "North Pour #1 (Temp Test).jpg",
            samples_dir / "belfast_concrete_pour.jpg",
            "image/jpeg",
            "site-belfast-01",
            "Pending Review",
            "Temporary record testing filename sanitization, cross-partition PUT, and DELETE.",
        ),
    ]

    created_docs: list[dict] = []
    for display_name, file_path, mime, site_id, status_val, note in uploads_spec:
        raw_bytes = file_path.read_bytes()
        ct, payload = _encode_multipart(
            fields={
                "fileName": display_name,
                "siteID": site_id,
                "userID": "user-103",
                "userName": "Gerald Dempsey",
                "mediaType": mime,
                "status": status_val,
                "notes": note,
            },
            file_field="File",
            file_name=display_name,
            mime_type=mime,
            file_bytes=raw_bytes,
        )
        st, hdrs, resp_bytes = _http("POST", cfg["iupsUrl"], body=payload, headers={"Content-Type": ct})
        _assert(st == 201, f"IUPS upload for {display_name} returned {st}: {resp_bytes.decode('utf-8', 'ignore')}")
        _assert(hdrs.get("access-control-allow-origin") == "*", "IUPS missing Access-Control-Allow-Origin: *")
        doc = json.loads(resp_bytes.decode("utf-8"))
        created_docs.append(doc)
        time.sleep(0.3)

    temp_doc = created_docs[3]
    _assert(temp_doc["fileName"] == "North Pour #1 (Temp Test).jpg", "Raw fileName was not preserved")
    _assert("#" not in temp_doc["blobName"] and " " not in temp_doc["blobName"], f"blobName not sanitized: {temp_doc['blobName']}")
    print(f"[PASS 3/9] IUPS (POST /api/media) uploaded Photo, MP4, PDF, and sanitized special-character filename (201 Created)")

    # 4. Private Blob verification + SAS Function verification
    first_doc = created_docs[0]
    expected_jpg_bytes = (samples_dir / "belfast_concrete_pour.jpg").read_bytes()
    raw_blob_url = f"{cfg['blobContainerUrl'].rstrip('/')}/{quote(first_doc['blobName'])}"
    st_unauth, _, _ = _http("GET", raw_blob_url)
    _assert(st_unauth in (401, 403, 404, 409), f"Expected private /site-media blob to block anonymous GET, got {st_unauth}")

    st_sas, hdrs_sas, sas_bytes = _http("GET", f"{cfg['functionBaseUrl']}/api/sas-token")
    _assert(st_sas == 200, f"GET /api/sas-token returned {st_sas}: {sas_bytes.decode('utf-8', 'ignore')}")
    _assert(hdrs_sas.get("access-control-allow-origin") == "*", "SAS Function missing CORS header")
    sas_json = json.loads(sas_bytes.decode("utf-8"))
    sas_tok = sas_json["sasToken"].lstrip("?")
    _assert("sp=r" in sas_tok, f"Expected read-only SAS token, got {sas_tok}")

    st_auth, _, downloaded_bytes = _http("GET", f"{raw_blob_url}?{sas_tok}")
    _assert(st_auth == 200, f"SAS-authenticated blob GET returned {st_auth}")
    _assert(downloaded_bytes == expected_jpg_bytes, "Downloaded blob bytes did not match uploaded JPEG bytes")
    print(f"[PASS 4/9] Private /site-media blocked anonymous GET ({st_unauth}) and served exact bytes with Function Read SAS (200 OK)")

    # 5. RAI (GET all) & RIPS (GET individual)
    st_rai, hdrs_rai, rai_bytes = _http("GET", cfg["raiUrl"])
    _assert(st_rai == 200, f"RAI returned {st_rai}")
    _assert(hdrs_rai.get("access-control-allow-origin") == "*", "RAI missing CORS header")
    all_list = json.loads(rai_bytes.decode("utf-8"))
    _assert(len(all_list) >= 4, f"Expected >=4 records from RAI, got {len(all_list)}")

    st_rips, hdrs_rips, rips_bytes = _http("GET", _build_item_url(cfg["ripsUrl"], temp_doc["id"]))
    _assert(st_rips == 200, f"RIPS returned {st_rips}")
    _assert(hdrs_rips.get("access-control-allow-origin") == "*", "RIPS missing CORS header")
    fetched_one = json.loads(rips_bytes.decode("utf-8"))
    _assert(fetched_one["id"] == temp_doc["id"], "RIPS returned wrong id")
    print(f"[PASS 5/9] RAI (GET /api/media) and RIPS (GET /api/media/{{id}}) returned expected Cosmos DB documents")

    # 6. UIPS (PUT /api/media/{id}) including cross-partition siteID move
    update_payload = json.dumps(
        {
            "fileName": temp_doc["fileName"],
            "siteID": "site-dublin-01",
            "status": "Approved",
            "notes": "Moved partition from site-belfast-01 to site-dublin-01 and approved.",
        }
    ).encode("utf-8")
    st_uips, hdrs_uips, uips_bytes = _http(
        "PUT",
        _build_item_url(cfg["uipsUrl"], temp_doc["id"]),
        body=update_payload,
        headers={"Content-Type": "application/json"},
    )
    _assert(st_uips == 200, f"UIPS returned {st_uips}: {uips_bytes.decode('utf-8', 'ignore')}")
    _assert(hdrs_uips.get("access-control-allow-origin") == "*", "UIPS missing CORS header")

    st_after_put, _, after_put_bytes = _http("GET", cfg["raiUrl"])
    after_put_list = json.loads(after_put_bytes.decode("utf-8"))
    matching = [d for d in after_put_list if d.get("id") == temp_doc["id"]]
    _assert(len(matching) == 1, f"Expected exactly 1 record after cross-partition PUT, found {len(matching)}")
    _assert(matching[0]["siteID"] == "site-dublin-01" and matching[0]["status"] == "Approved", "PUT changes did not persist")
    print("[PASS 6/9] UIPS (PUT /api/media/{id}) updated metadata and moved /siteID partition cleanly with zero duplicates")

    # 7. TRANSP (Azure AI Translator Proxy Logic App)
    tr_req = json.dumps(
        {"text": "North concrete foundation poured and approved for client sign-off.", "to": "pl"}
    ).encode("utf-8")
    st_tr, hdrs_tr, tr_bytes = _http(
        "POST",
        cfg["transpUrl"],
        body=tr_req,
        headers={"Content-Type": "application/json"},
    )
    _assert(st_tr == 200, f"TRANSP returned {st_tr}: {tr_bytes.decode('utf-8', 'ignore')}")
    _assert(hdrs_tr.get("access-control-allow-origin") == "*", "TRANSP missing CORS header")
    tr_data = json.loads(tr_bytes.decode("utf-8"))
    translated_str = tr_data[0]["translations"][0]["text"]
    _assert(isinstance(translated_str, str) and len(translated_str) > 5, "Empty translation text")
    print(f"[PASS 7/9] TRANSP (Azure AI Translator F0 Proxy) translated note to Polish: '{translated_str}'")

    # 8. Site Compliance Analytics Azure Function
    st_an, hdrs_an, an_bytes = _http("GET", f"{cfg['functionBaseUrl']}/api/site-analytics")
    _assert(st_an == 200, f"GET /api/site-analytics returned {st_an}: {an_bytes.decode('utf-8', 'ignore')}")
    _assert(hdrs_an.get("access-control-allow-origin") == "*", "Analytics Function missing CORS header")
    an_data = json.loads(an_bytes.decode("utf-8"))
    _assert(an_data["totalUploads"] >= 4, f"Expected totalUploads >= 4, got {an_data['totalUploads']}")
    _assert(an_data["byMediaCategory"]["photos"] >= 2, "Expected >=2 photos in analytics")
    _assert(an_data["byMediaCategory"]["videos"] >= 1, "Expected >=1 video in analytics")
    _assert(an_data["byMediaCategory"]["pdfs"] >= 1, "Expected >=1 pdf in analytics")
    print(f"[PASS 8/9] Azure Function /api/site-analytics returned live metrics ({an_data['totalUploads']} uploads, {an_data['clientSignOffReadinessPct']}% approved)")

    # 9. DIPS (DELETE /api/media/{id}) deletes both blob and Cosmos DB record
    temp_blob_url = f"{cfg['blobContainerUrl'].rstrip('/')}/{quote(temp_doc['blobName'])}?{sas_tok}"
    st_del, hdrs_del, del_bytes = _http("DELETE", _build_item_url(cfg["dipsUrl"], temp_doc["id"]))
    _assert(st_del == 200, f"DIPS returned {st_del}: {del_bytes.decode('utf-8', 'ignore')}")
    _assert(hdrs_del.get("access-control-allow-origin") == "*", "DIPS missing CORS header")

    st_rips_404, _, _ = _http("GET", _build_item_url(cfg["ripsUrl"], temp_doc["id"]))
    _assert(st_rips_404 == 404, f"Expected RIPS 404 after DELETE, got {st_rips_404}")
    st_blob_404, _, _ = _http("GET", temp_blob_url)
    _assert(st_blob_404 == 404, f"Expected deleted blob to return 404 with SAS, got {st_blob_404}")
    print("[PASS 9/9] DIPS (DELETE /api/media/{id}) deleted both /site-media blob and Cosmos DB record (leaving 3 clean demo assets live!)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify live Cloverleaf CW2 Azure deployment end to end.")
    parser.add_argument("--read-only", action="store_true", help="Run non-mutating live health checks only")
    args = parser.parse_args()
    run_verification(read_only=args.read_only)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)
