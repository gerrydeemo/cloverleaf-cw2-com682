import {
  appendSasToken,
  createApiClient,
  validateUploadInput,
} from "./api.js";

const config = window.CLOVERLEAF_CONFIG || {};
const api = createApiClient(config);

let allRecords = [];
let sasState = {
  sasToken: "",
  containerUrl: config.blobContainerUrl || "",
  expiresAt: "",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function classifyMedia(record) {
  const mt = String(record?.mediaType || "").toLowerCase();
  const fn = String(record?.fileName || record?.blobName || "").toLowerCase();
  if (mt.startsWith("image/") || /\.(jpg|jpeg|png|webp|gif)$/.test(fn)) return "photos";
  if (mt.startsWith("video/") || /\.(mp4|webm|mov)$/.test(fn)) return "videos";
  if (mt === "application/pdf" || fn.endsWith(".pdf")) return "pdfs";
  return "other";
}

function statusBadgeClass(status) {
  const normalized = String(status || "Pending Review").toLowerCase();
  if (normalized === "approved") return "status-badge status-approved";
  if (normalized.includes("action")) return "status-badge status-action";
  return "status-badge status-pending";
}

function showAlert(message, variant = "success") {
  const el = document.getElementById("statusAlert");
  if (!el) return;
  el.className = `alert alert-${variant} alert-dismissible fade show mb-3`;
  el.innerHTML = `
    ${escapeHtml(message)}
    <button type="button" class="btn-close" onclick="this.parentElement.classList.add('d-none')"></button>
  `;
}

function resolvePreviewUrl(record) {
  const blobRef = record?.blobName || record?.filePath || "";
  const containerUrl = sasState.containerUrl || config.blobContainerUrl || "";
  if (sasState.sasToken && containerUrl && blobRef) {
    return appendSasToken(containerUrl, blobRef, sasState.sasToken);
  }
  return "";
}

function extractTranslatedText(data) {
  const top = Array.isArray(data) ? data[0] : data;
  const first = Array.isArray(top?.translations) ? top.translations[0] : null;
  return first?.text || "";
}

async function refreshSasToken() {
  const badge = document.getElementById("sasStatusBadge");
  if (!config.functionBaseUrl) {
    if (badge) {
      badge.innerHTML = `<i class="bi bi-exclamation-circle me-1"></i>Configure js/config.js endpoints`;
    }
    return;
  }
  try {
    const res = await api.getSasToken();
    sasState = {
      sasToken: res.sasToken || "",
      containerUrl: res.containerUrl || config.blobContainerUrl || "",
      expiresAt: res.expiresAt || "",
    };
    if (badge) {
      const expShort = sasState.expiresAt ? sasState.expiresAt.slice(11, 16) + " UTC" : "1h";
      badge.innerHTML = `<i class="bi bi-shield-lock-fill me-1"></i>Private /site-media · Read SAS Active (exp ${escapeHtml(expShort)})`;
    }
  } catch (err) {
    console.warn("SAS refresh warning:", err);
    if (badge) {
      badge.innerHTML = `<i class="bi bi-shield-exclamation me-1"></i>SAS Function Offline`;
    }
  }
}

async function refreshAnalytics() {
  if (!config.functionBaseUrl) return;
  try {
    const stats = await api.getSiteAnalytics();
    document.getElementById("kpiTotalUploads").textContent = String(stats.totalUploads ?? 0);
    const siteEntries = Object.entries(stats.bySite || {});
    document.getElementById("kpiSiteBreakdown").textContent = siteEntries.length
      ? siteEntries.map(([s, c]) => `${s}: ${c}`).join(" · ")
      : "No active site uploads yet";

    document.getElementById("kpiApprovalPct").textContent = `${stats.clientSignOffReadinessPct ?? 0}%`;
    const approved = stats.byStatus?.Approved ?? 0;
    const pending = stats.byStatus?.["Pending Review"] ?? 0;
    document.getElementById("kpiApprovalCounts").textContent = `${approved} Approved · ${pending} Pending`;

    const cat = stats.byMediaCategory || {};
    document.getElementById("kpiMediaMix").textContent =
      `${cat.photos ?? 0}P / ${cat.videos ?? 0}V / ${cat.pdfs ?? 0}D`;

    const tier = stats.lifecycleTieringSummary || {};
    document.getElementById("kpiTierSummary").textContent =
      `${tier.hotCount ?? 0} Hot · ${tier.coolEligibleCount ?? 0} Cool`;
    document.getElementById("kpiTierSavings").textContent =
      `Auto-tiers >${tier.coolAfterDays ?? 30}d (~${tier.estimatedCoolSavingsPct ?? 45}% storage savings)`;
  } catch (err) {
    console.warn("Analytics refresh warning:", err);
  }
}

function renderPreviewHtml(record) {
  const category = classifyMedia(record);
  const url = resolvePreviewUrl(record);
  const safeName = escapeHtml(record.fileName || record.id);

  if (category === "photos" && url) {
    return `
      <span class="media-type-pill"><i class="bi bi-camera me-1"></i>PHOTO</span>
      <img src="${escapeHtml(url)}" alt="${safeName}" loading="lazy" />
    `;
  }
  if (category === "videos" && url) {
    return `
      <span class="media-type-pill"><i class="bi bi-camera-video me-1"></i>VIDEO</span>
      <video src="${escapeHtml(url)}" controls preload="metadata"></video>
    `;
  }
  if (category === "pdfs") {
    return `
      <span class="media-type-pill"><i class="bi bi-file-earmark-pdf me-1"></i>PDF REPORT</span>
      <div class="media-preview-pdf">
        <i class="bi bi-file-earmark-pdf-fill text-danger fs-1 mb-2"></i>
        <div class="fw-semibold small text-truncate w-100">${safeName}</div>
        ${
          url
            ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline-light mt-2">
                 <i class="bi bi-box-arrow-up-right me-1"></i>Open Signed PDF
               </a>`
            : `<span class="small text-white-50 mt-1">Awaiting Read SAS</span>`
        }
      </div>
    `;
  }
  return `
    <span class="media-type-pill">FILE</span>
    <div class="media-preview-pdf">
      <i class="bi bi-file-earmark-binary fs-1 mb-2"></i>
      <div class="small">${safeName}</div>
    </div>
  `;
}

function renderGallery() {
  const gallery = document.getElementById("mediaGallery");
  const countBadge = document.getElementById("galleryCountBadge");
  const siteVal = document.getElementById("siteFilter")?.value || "ALL";
  const typeVal = document.getElementById("typeFilter")?.value || "ALL";

  const filtered = allRecords.filter((rec) => {
    const siteMatch = siteVal === "ALL" || rec.siteID === siteVal;
    const typeMatch = typeVal === "ALL" || classifyMedia(rec) === typeVal;
    return siteMatch && typeMatch;
  });

  if (countBadge) countBadge.textContent = String(filtered.length);

  if (!config.raiUrl) {
    gallery.innerHTML = `
      <div class="col-12 text-center py-5 text-muted">
        <i class="bi bi-gear fs-2 d-block mb-2"></i>
        Endpoints in <code>js/config.js</code> are awaiting Azure provisioning.
      </div>
    `;
    return;
  }

  if (filtered.length === 0) {
    gallery.innerHTML = `
      <div class="col-12 text-center py-5 text-muted">
        <i class="bi bi-inbox fs-2 d-block mb-2"></i>
        No construction site media matches the selected filter. Upload a photo, MP4 video, or PDF on the left!
      </div>
    `;
    return;
  }

  gallery.innerHTML = filtered
    .map((rec) => {
      const id = escapeHtml(rec.id);
      const status = rec.status || "Pending Review";
      const uploadedDate = rec.uploadedAt
        ? new Date(rec.uploadedAt).toLocaleString()
        : "Just now";
      return `
        <div class="col-12 col-md-6" data-record-id="${id}">
          <article class="media-item-card">
            <div class="media-preview-frame">
              ${renderPreviewHtml(rec)}
            </div>
            <div class="p-3 d-flex flex-column flex-grow-1">
              <div class="d-flex justify-content-between align-items-start gap-2 mb-1">
                <h3 class="h6 fw-bold mb-0 text-truncate" title="${escapeHtml(rec.fileName)}">
                  ${escapeHtml(rec.fileName || rec.id)}
                </h3>
                <span class="${statusBadgeClass(status)} text-nowrap">${escapeHtml(status)}</span>
              </div>
              <div class="small text-muted mb-2">
                <span class="fw-semibold text-dark">${escapeHtml(rec.siteID)}</span>
                · ${escapeHtml(rec.userName || "Foreman")} (${escapeHtml(rec.userID || "n/a")})
                <div style="font-size:0.74rem;">${escapeHtml(uploadedDate)}</div>
              </div>
              <p class="small mb-2 flex-grow-1 text-secondary">
                ${escapeHtml(rec.notes || "No inspection notes recorded.")}
              </p>
              <div id="translation-${id}"></div>
              <div class="d-flex flex-wrap gap-1 pt-2 border-top mt-auto">
                <button type="button" class="btn btn-sm btn-outline-dark flex-fill" data-action="view" data-id="${id}">
                  <i class="bi bi-eye"></i> View
                </button>
                <button type="button" class="btn btn-sm btn-outline-primary flex-fill" data-action="translate" data-id="${id}">
                  <i class="bi bi-translate"></i> Translate
                </button>
                <button type="button" class="btn btn-sm btn-outline-warning text-dark flex-fill" data-action="edit" data-id="${id}">
                  <i class="bi bi-pencil"></i> Edit
                </button>
                <button type="button" class="btn btn-sm btn-outline-danger" data-action="delete" data-id="${id}" title="Delete record & blob">
                  <i class="bi bi-trash"></i>
                </button>
              </div>
            </div>
          </article>
        </div>
      `;
    })
    .join("");
}

async function loadAllMedia() {
  if (!config.raiUrl) {
    renderGallery();
    return;
  }
  try {
    const [records] = await Promise.all([
      api.listMedia(),
      refreshSasToken(),
      refreshAnalytics(),
    ]);
    allRecords = [...records].sort((a, b) =>
      String(b.uploadedAt || "").localeCompare(String(a.uploadedAt || ""))
    );
    renderGallery();
  } catch (err) {
    showAlert(err.message, "danger");
  }
}

async function handleUploadSubmit(event) {
  event.preventDefault();
  const fileInput = document.getElementById("fileInput");
  const file = fileInput?.files?.[0] || null;
  const fields = {
    fileName: document.getElementById("fileNameInput").value.trim(),
    siteID: document.getElementById("siteIdInput").value,
    userID: document.getElementById("userIdInput").value.trim(),
    userName: document.getElementById("userNameInput").value.trim(),
    status: document.getElementById("statusInput").value,
    notes: document.getElementById("notesInput").value.trim(),
    mediaType: file?.type || "",
  };

  const check = validateUploadInput(fields, file);
  if (!check.valid) {
    showAlert(check.errors.join(" "), "warning");
    return;
  }

  const btn = document.getElementById("uploadBtn");
  const origHtml = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>Uploading to /site-media...`;

  try {
    const created = await api.uploadMedia(fields, file);
    showAlert(`Uploaded "${created?.fileName || fields.fileName}" to ${fields.siteID} (201 Created).`, "success");
    fileInput.value = "";
    document.getElementById("fileNameInput").value = "";
    document.getElementById("notesInput").value = "";
    await loadAllMedia();
  } catch (err) {
    showAlert(err.message, "danger");
  } finally {
    btn.disabled = false;
    btn.innerHTML = origHtml;
  }
}

async function handleViewRecord(id) {
  const modalEl = document.getElementById("viewModal");
  const bodyEl = document.getElementById("viewModalBody");
  const openBtn = document.getElementById("viewOpenOriginalBtn");
  openBtn.classList.add("d-none");
  openBtn.href = "#";
  bodyEl.innerHTML = `<div class="text-center py-4"><div class="spinner-border text-success"></div><div class="small mt-2">Calling GET /api/media/${escapeHtml(id)} (RIPS)...</div></div>`;
  bootstrap.Modal.getOrCreateInstance(modalEl).show();

  try {
    const rec = await api.getMedia(id);
    const sasUrl = resolvePreviewUrl(rec);
    if (sasUrl) {
      openBtn.href = sasUrl;
      openBtn.classList.remove("d-none");
    } else {
      openBtn.classList.add("d-none");
    }
    bodyEl.innerHTML = `
      <div class="mb-3 rounded overflow-hidden position-relative" style="max-height:320px;background:#0f172a;display:flex;justify-content:center;">
        ${renderPreviewHtml(rec)}
      </div>
      <div class="row g-2 small mb-3">
        <div class="col-sm-6"><strong>Record ID:</strong> <code>${escapeHtml(rec.id)}</code></div>
        <div class="col-sm-6"><strong>Partition Key (/siteID):</strong> <code>${escapeHtml(rec.siteID)}</code></div>
        <div class="col-sm-6"><strong>Blob Path:</strong> <code>${escapeHtml(rec.filePath)}</code></div>
        <div class="col-sm-6"><strong>Status:</strong> <span class="${statusBadgeClass(rec.status)}">${escapeHtml(rec.status)}</span></div>
      </div>
      <label class="small fw-bold text-muted mb-1">Cosmos DB NoSQL Document (CloverleafDB / SiteMedia)</label>
      <pre class="json-inspector mb-0">${escapeHtml(JSON.stringify(rec, null, 2))}</pre>
    `;
  } catch (err) {
    bodyEl.innerHTML = `<div class="alert alert-danger mb-0">${escapeHtml(err.message)}</div>`;
  }
}

async function handleOpenEdit(id) {
  try {
    const rec = await api.getMedia(id);
    document.getElementById("editRecordId").value = rec.id;
    document.getElementById("editFileName").value = rec.fileName || "";
    document.getElementById("editSiteId").value = rec.siteID || "site-belfast-01";
    document.getElementById("editStatus").value = rec.status || "Pending Review";
    document.getElementById("editNotes").value = rec.notes || "";
    bootstrap.Modal.getOrCreateInstance(document.getElementById("editModal")).show();
  } catch (err) {
    showAlert(err.message, "danger");
  }
}

async function handleEditSubmit(event) {
  event.preventDefault();
  const id = document.getElementById("editRecordId").value;
  const payload = {
    fileName: document.getElementById("editFileName").value.trim(),
    siteID: document.getElementById("editSiteId").value,
    status: document.getElementById("editStatus").value,
    notes: document.getElementById("editNotes").value.trim(),
  };

  const btn = document.getElementById("saveEditBtn");
  btn.disabled = true;
  try {
    await api.updateMedia(id, payload);
    bootstrap.Modal.getOrCreateInstance(document.getElementById("editModal")).hide();
    showAlert(`Updated record ${id} via PUT /api/media/{id}.`, "success");
    await loadAllMedia();
  } catch (err) {
    showAlert(err.message, "danger");
  } finally {
    btn.disabled = false;
  }
}

async function handleDeleteRecord(id) {
  if (!window.confirm(`Delete media record ${id} from both Azure Blob Storage (/site-media) and Cosmos DB?`)) {
    return;
  }
  try {
    await api.deleteMedia(id);
    showAlert(`Deleted record ${id} and its /site-media blob (200 OK).`, "success");
    await loadAllMedia();
  } catch (err) {
    showAlert(err.message, "danger");
  }
}

async function handleTranslateCard(id) {
  const rec = allRecords.find((r) => r.id === id);
  const box = document.getElementById(`translation-${id}`);
  if (!rec || !box) return;
  const note = String(rec.notes || "").trim();
  if (!note) {
    box.innerHTML = `<div class="translated-note-box">No inspection notes on this item to translate.</div>`;
    return;
  }
  const to = document.getElementById("translateLang").value;
  box.innerHTML = `<div class="translated-note-box"><span class="spinner-border spinner-border-sm me-1"></span>Translating via Azure AI...</div>`;
  try {
    const data = await api.translateText(note, to);
    const translated = extractTranslatedText(data);
    box.innerHTML = `<div class="translated-note-box"><strong>[${escapeHtml(to.toUpperCase())}]</strong> ${escapeHtml(translated || "No translation returned.")}</div>`;
  } catch (err) {
    box.innerHTML = `<div class="translated-note-box text-danger">${escapeHtml(err.message)}</div>`;
  }
}

async function handleQuickTranslate() {
  const text = document.getElementById("quickTranslateInput").value.trim();
  const to = document.getElementById("quickTranslateLang").value;
  const out = document.getElementById("quickTranslateResult");
  if (!text) {
    out.innerHTML = `<div class="text-danger">Type an inspection note to translate first.</div>`;
    return;
  }
  out.innerHTML = `<div class="text-muted"><span class="spinner-border spinner-border-sm me-1"></span>Calling Proxy Logic App...</div>`;
  try {
    const data = await api.translateText(text, to);
    const translated = extractTranslatedText(data);
    out.innerHTML = `<div class="translated-note-box mt-1"><strong>[${escapeHtml(to.toUpperCase())}]</strong> ${escapeHtml(translated || "No translation returned.")}</div>`;
  } catch (err) {
    out.innerHTML = `<div class="text-danger mt-1">${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.getElementById("fileInput");
  fileInput?.addEventListener("change", () => {
    const f = fileInput.files?.[0];
    const nameBox = document.getElementById("fileNameInput");
    if (f && nameBox && !nameBox.value.trim()) {
      nameBox.value = f.name;
    }
  });

  document.getElementById("uploadForm")?.addEventListener("submit", handleUploadSubmit);
  document.getElementById("editForm")?.addEventListener("submit", handleEditSubmit);
  document.getElementById("refreshBtn")?.addEventListener("click", loadAllMedia);
  document.getElementById("siteFilter")?.addEventListener("change", renderGallery);
  document.getElementById("typeFilter")?.addEventListener("change", renderGallery);
  document.getElementById("quickTranslateBtn")?.addEventListener("click", handleQuickTranslate);

  document.getElementById("mediaGallery")?.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = btn.dataset.id;
    if (action === "view") handleViewRecord(id);
    if (action === "edit") handleOpenEdit(id);
    if (action === "delete") handleDeleteRecord(id);
    if (action === "translate") handleTranslateCard(id);
  });

  loadAllMedia();
});
