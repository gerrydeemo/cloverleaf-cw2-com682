const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = new Set([
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
  ".gif",
  ".mp4",
  ".webm",
  ".mov",
  ".pdf",
]);

export function sanitizeFileName(fileName) {
  const raw = String(fileName || "").trim();
  if (!raw) return "";
  return raw
    .replace(/[#()?]/g, "")
    .replace(/\s+/g, "_")
    .replace(/_{2,}/g, "_");
}

export function buildItemUrl(templateUrl, id) {
  const rawUrl = String(templateUrl || "").trim().replace(/\/:id$/i, "");
  if (!rawUrl) {
    throw new Error("Endpoint URL is not configured.");
  }
  const encodedId = encodeURIComponent(String(id || "").trim());
  if (!encodedId) {
    throw new Error("Record id is required.");
  }

  const qIndex = rawUrl.indexOf("?");
  const pathPart = qIndex >= 0 ? rawUrl.slice(0, qIndex) : rawUrl;
  const queryPart = qIndex >= 0 ? rawUrl.slice(qIndex) : "";

  let resolvedPath;
  if (/%7Bid%7D/i.test(pathPart) || /\{id\}/i.test(pathPart)) {
    resolvedPath = pathPart
      .replace(/%7Bid%7D/gi, encodedId)
      .replace(/\{id\}/gi, encodedId);
  } else {
    resolvedPath = `${pathPart.replace(/\/+$/, "")}/${encodedId}`;
  }
  return `${resolvedPath}${queryPart}`;
}

export function appendSasToken(blobContainerUrl, blobName, sasToken) {
  const base = String(blobContainerUrl || "").trim().replace(/\/+$/, "");
  let cleanBlob = String(blobName || "").trim();
  const cleanSas = String(sasToken || "").trim().replace(/^\?+/, "");

  if (!base || !cleanBlob || !cleanSas) {
    return "";
  }

  cleanBlob = cleanBlob.replace(/^\/?site-media\//i, "").replace(/^\/+/, "");
  const encodedBlob = cleanBlob
    .split("/")
    .map((seg) => encodeURIComponent(seg))
    .join("/");

  const fullUrl = `${base}/${encodedBlob}`;
  const separator = fullUrl.includes("?") ? "&" : "?";
  return `${fullUrl}${separator}${cleanSas}`;
}

function hasSupportedMediaFormat(file) {
  const mime = String(file?.type || "").toLowerCase();
  const name = String(file?.name || "").toLowerCase();
  const dotIdx = name.lastIndexOf(".");
  const ext = dotIdx >= 0 ? name.slice(dotIdx) : "";

  const mimeAllowed =
    mime.startsWith("image/") ||
    mime === "video/mp4" ||
    mime === "video/webm" ||
    mime === "video/quicktime" ||
    mime === "application/pdf";

  const extAllowed = ALLOWED_EXTENSIONS.has(ext);
  if (ext && !extAllowed) {
    return false;
  }
  return mimeAllowed || extAllowed;
}

export function validateUploadInput(fields, file) {
  const errors = [];
  const f = fields || {};

  if (!String(f.fileName || "").trim()) {
    errors.push("File Name is required.");
  }
  if (!String(f.siteID || "").trim()) {
    errors.push("Site ID is required.");
  }
  if (!String(f.userID || "").trim()) {
    errors.push("User ID is required.");
  }
  if (!String(f.userName || "").trim()) {
    errors.push("User Name is required.");
  }

  if (!file) {
    errors.push("Please select a photo, MP4 video, or PDF file to upload.");
  } else {
    if (typeof file.size === "number" && file.size <= 0) {
      errors.push("Selected file is empty.");
    }
    if (typeof file.size === "number" && file.size > MAX_UPLOAD_BYTES) {
      errors.push("File exceeds the 25 MB upload limit.");
    }
    if (!hasSupportedMediaFormat(file)) {
      errors.push(
        "Unsupported file format. Upload a photo (.jpg/.png/.webp), video (.mp4/.webm), or PDF (.pdf)."
      );
    }
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}

async function parseJsonResponse(response, label) {
  const text = await response.text();
  let parsed = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { raw: text };
    }
  }
  if (!response.ok) {
    const detail = parsed?.error || parsed?.message || text || response.statusText;
    throw new Error(`${label} failed (${response.status}): ${detail}`);
  }
  return parsed;
}

export function createApiClient(config, fetchImpl = globalThis.fetch) {
  const cfg = config || {};
  const fnBase = String(cfg.functionBaseUrl || "").trim().replace(/\/+$/, "");

  const requireUrl = (val, name) => {
    const trimmed = String(val || "").trim();
    if (!trimmed) {
      throw new Error(`${name} endpoint URL is not configured in js/config.js.`);
    }
    return trimmed;
  };

  return {
    async listMedia() {
      const url = requireUrl(cfg.raiUrl, "RAI (GET /api/media)");
      const res = await fetchImpl(url, { method: "GET" });
      const data = await parseJsonResponse(res, "List media");
      if (Array.isArray(data)) return data;
      if (Array.isArray(data?.Documents)) return data.Documents;
      return [];
    },

    async getMedia(id) {
      const tpl = requireUrl(cfg.ripsUrl, "RIPS (GET /api/media/{id})");
      const url = buildItemUrl(tpl, id);
      const res = await fetchImpl(url, { method: "GET" });
      return parseJsonResponse(res, "Retrieve media record");
    },

    async uploadMedia(fields, file) {
      const url = requireUrl(cfg.iupsUrl, "IUPS (POST /api/media)");
      const formData = new FormData();
      formData.append("fileName", String(fields.fileName || "").trim());
      formData.append("siteID", String(fields.siteID || "").trim());
      formData.append("userID", String(fields.userID || "").trim());
      formData.append("userName", String(fields.userName || "").trim());
      formData.append(
        "mediaType",
        String(fields.mediaType || file?.type || "application/octet-stream").trim()
      );
      formData.append("notes", String(fields.notes || "").trim());
      formData.append("status", String(fields.status || "Pending Review").trim());
      formData.append("File", file);

      const res = await fetchImpl(url, {
        method: "POST",
        body: formData,
      });
      return parseJsonResponse(res, "Upload media");
    },

    async updateMedia(id, payload) {
      const tpl = requireUrl(cfg.uipsUrl, "UIPS (PUT /api/media/{id})");
      const url = buildItemUrl(tpl, id);
      const res = await fetchImpl(url, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      return parseJsonResponse(res, "Update media");
    },

    async deleteMedia(id) {
      const tpl = requireUrl(cfg.dipsUrl, "DIPS (DELETE /api/media/{id})");
      const url = buildItemUrl(tpl, id);
      const res = await fetchImpl(url, { method: "DELETE" });
      return parseJsonResponse(res, "Delete media");
    },

    async translateText(text, to) {
      const url = requireUrl(cfg.transpUrl, "TRANSP (POST /api/translate)");
      const res = await fetchImpl(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: String(text || "").trim(), to: String(to || "pl").trim() }),
      });
      return parseJsonResponse(res, "Translate notes");
    },

    async getSasToken() {
      const base = requireUrl(fnBase, "Azure Function Base");
      const res = await fetchImpl(`${base}/api/sas-token`, { method: "GET" });
      return parseJsonResponse(res, "Fetch Read SAS token");
    },

    async getSiteAnalytics() {
      const base = requireUrl(fnBase, "Azure Function Base");
      const res = await fetchImpl(`${base}/api/site-analytics`, { method: "GET" });
      return parseJsonResponse(res, "Fetch site analytics");
    },
  };
}
