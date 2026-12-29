from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from azure.storage.blob import ContainerSasPermissions, generate_container_sas

COOL_TIER_AFTER_DAYS = 30
ESTIMATED_COOL_SAVINGS_PCT = 45


def cors_headers() -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
    }


def _parse_iso_utc(raw_value: Any) -> datetime | None:
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    normalized = raw_value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _categorize_media_type(media_type: Any, file_name: Any = "") -> str:
    mt = (str(media_type or "")).lower().strip()
    fn = (str(file_name or "")).lower().strip()
    if mt.startswith("image/") or fn.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
        return "photos"
    if mt.startswith("video/") or fn.endswith((".mp4", ".webm", ".mov")):
        return "videos"
    if mt == "application/pdf" or fn.endswith(".pdf"):
        return "pdfs"
    return "other"


def compute_site_analytics(
    documents: list[dict[str, Any]],
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    reference_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cool_cutoff = reference_now - timedelta(days=COOL_TIER_AFTER_DAYS)

    by_site: dict[str, int] = {}
    by_category: dict[str, int] = {"photos": 0, "videos": 0, "pdfs": 0, "other": 0}
    by_status: dict[str, int] = {}
    approved_count = 0
    cool_eligible_count = 0
    hot_count = 0

    for doc in documents:
        if not isinstance(doc, dict):
            continue
        site_id = str(doc.get("siteID") or "unassigned").strip() or "unassigned"
        by_site[site_id] = by_site.get(site_id, 0) + 1

        category = _categorize_media_type(doc.get("mediaType"), doc.get("fileName"))
        by_category[category] = by_category.get(category, 0) + 1

        status = str(doc.get("status") or "Pending Review").strip() or "Pending Review"
        by_status[status] = by_status.get(status, 0) + 1
        if status.lower() == "approved":
            approved_count += 1

        uploaded_dt = _parse_iso_utc(doc.get("uploadedAt"))
        if uploaded_dt is not None and uploaded_dt < cool_cutoff:
            cool_eligible_count += 1
        else:
            hot_count += 1

    total = sum(by_site.values())
    readiness_pct = round((approved_count / total) * 100.0, 1) if total > 0 else 0.0

    return {
        "totalUploads": total,
        "bySite": by_site,
        "byMediaCategory": by_category,
        "byStatus": by_status,
        "clientSignOffReadinessPct": readiness_pct,
        "lifecycleTieringSummary": {
            "hotCount": hot_count,
            "coolEligibleCount": cool_eligible_count,
            "coolAfterDays": COOL_TIER_AFTER_DAYS,
            "estimatedCoolSavingsPct": ESTIMATED_COOL_SAVINGS_PCT,
        },
        "generatedAt": reference_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def build_read_sas_payload(
    account_name: str,
    account_key: str,
    container_name: str = "site-media",
    now_utc: datetime | None = None,
    expiry_minutes: int = 60,
) -> dict[str, str]:
    if not account_name or not account_key:
        raise ValueError("Storage account_name and account_key are required")

    reference_now = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    start_time = reference_now - timedelta(minutes=5)
    expiry_time = reference_now + timedelta(minutes=expiry_minutes)

    sas_token = generate_container_sas(
        account_name=account_name,
        container_name=container_name,
        account_key=account_key,
        permission=ContainerSasPermissions(read=True),
        expiry=expiry_time,
        start=start_time,
        protocol="https",
    ).lstrip("?")

    return {
        "sasToken": sas_token,
        "containerUrl": f"https://{account_name}.blob.core.windows.net/{container_name}",
        "expiresAt": expiry_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
