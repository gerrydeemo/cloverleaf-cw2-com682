import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  appendSasToken,
  buildItemUrl,
  createApiClient,
  sanitizeFileName,
  validateUploadInput,
} from "../../frontend/js/api.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");

test("buildItemUrl replaces %7Bid%7D, {id}, and strips Lab 8 trailing /:id while preserving query signature", () => {
  const portalUrl =
    "https://prod-12.uksouth.logic.azure.com/workflows/abc/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/%7Bid%7D?api-version=2016-10-01&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0&sig=xyz123";
  assert.equal(
    buildItemUrl(portalUrl, "rec_1001"),
    "https://prod-12.uksouth.logic.azure.com/workflows/abc/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/rec_1001?api-version=2016-10-01&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0&sig=xyz123"
  );

  const lab8SpreadsheetUrl = `${portalUrl}/:id`;
  assert.equal(
    buildItemUrl(lab8SpreadsheetUrl, "rec_1002"),
    "https://prod-12.uksouth.logic.azure.com/workflows/abc/triggers/When_an_HTTP_request_is_received/paths/invoke/api/media/rec_1002?api-version=2016-10-01&sp=%2Ftriggers%2FWhen_an_HTTP_request_is_received%2Frun&sv=1.0&sig=xyz123"
  );

  const braceUrl = "https://example.logic.azure.com/api/media/{id}?sig=tok";
  assert.equal(
    buildItemUrl(braceUrl, "rec/with space"),
    "https://example.logic.azure.com/api/media/rec%2Fwith%20space?sig=tok"
  );
});

test("appendSasToken normalizes leading question marks and returns empty string when blobName or sasToken is missing", () => {
  assert.equal(
    appendSasToken(
      "https://stcloverleaf.blob.core.windows.net/site-media/",
      "123_concrete_pour.jpg",
      "?sv=2024-05-04&sp=r&sig=abc"
    ),
    "https://stcloverleaf.blob.core.windows.net/site-media/123_concrete_pour.jpg?sv=2024-05-04&sp=r&sig=abc"
  );
  assert.equal(
    appendSasToken(
      "https://stcloverleaf.blob.core.windows.net/site-media",
      "123_concrete_pour.jpg",
      "sv=2024-05-04&sp=r&sig=abc"
    ),
    "https://stcloverleaf.blob.core.windows.net/site-media/123_concrete_pour.jpg?sv=2024-05-04&sp=r&sig=abc"
  );
  assert.equal(
    appendSasToken("https://stcloverleaf.blob.core.windows.net/site-media", "", "sv=1"),
    ""
  );
  assert.equal(
    appendSasToken("https://stcloverleaf.blob.core.windows.net/site-media", "a.jpg", ""),
    ""
  );
});

test("sanitizeFileName removes URL-breaking characters and collapses spaces", () => {
  assert.equal(
    sanitizeFileName("North Pour #1 (Final).jpg"),
    "North_Pour_1_Final.jpg"
  );
});

test("validateUploadInput enforces required fields, 25 MB cap, and supported construction media types", () => {
  const missing = validateUploadInput(
    { fileName: "", siteID: "", userID: "", userName: "" },
    null
  );
  assert.equal(missing.valid, false);
  assert.ok(missing.errors.length >= 4);

  const tooBig = validateUploadInput(
    {
      fileName: "huge.mp4",
      siteID: "site-belfast-01",
      userID: "user-103",
      userName: "Gerry Dempsey",
    },
    { name: "huge.mp4", size: 26 * 1024 * 1024, type: "video/mp4" }
  );
  assert.equal(tooBig.valid, false);
  assert.ok(tooBig.errors.some((e) => e.includes("25 MB")));

  const badType = validateUploadInput(
    {
      fileName: "script.exe",
      siteID: "site-belfast-01",
      userID: "user-103",
      userName: "Gerry Dempsey",
    },
    { name: "script.exe", size: 1024, type: "application/x-msdownload" }
  );
  assert.equal(badType.valid, false);

  for (const okFile of [
    { name: "pour.jpg", size: 2048, type: "image/jpeg" },
    { name: "walk.mp4", size: 4096, type: "video/mp4" },
    { name: "signoff.pdf", size: 1024, type: "application/pdf" },
  ]) {
    const res = validateUploadInput(
      {
        fileName: okFile.name,
        siteID: "site-belfast-02",
        userID: "user-103",
        userName: "Gerry Dempsey",
      },
      okFile
    );
    assert.equal(res.valid, true, `Expected ${okFile.name} to be valid`);
  }
});

test("createApiClient routes all 8 CRUD, Translator, and Azure Function calls with expected verbs and payloads", async () => {
  const calls = [];
  const fakeFetch = async (url, options = {}) => {
    calls.push({ url, options });
    return {
      ok: true,
      status: 200,
      headers: { get: () => "application/json" },
      json: async () => ({ ok: true }),
      text: async () => JSON.stringify({ ok: true }),
    };
  };

  const client = createApiClient(
    {
      iupsUrl: "https://logic.example/api/media?sig=1",
      raiUrl: "https://logic.example/api/media?sig=2",
      ripsUrl: "https://logic.example/api/media/%7Bid%7D?sig=3",
      uipsUrl: "https://logic.example/api/media/%7Bid%7D?sig=4",
      dipsUrl: "https://logic.example/api/media/%7Bid%7D?sig=5",
      transpUrl: "https://logic.example/api/translate?sig=6",
      functionBaseUrl: "https://func-cloverleaf.azurewebsites.net/",
      blobContainerUrl: "https://stcloverleaf.blob.core.windows.net/site-media",
    },
    fakeFetch
  );

  await client.listMedia();
  await client.getMedia("rec_42");
  await client.uploadMedia(
    {
      fileName: "slab.jpg",
      siteID: "site-belfast-01",
      userID: "user-103",
      userName: "Gerry Dempsey",
      mediaType: "image/jpeg",
      notes: "North slab poured",
      status: "Pending Review",
    },
    new Blob(["jpegbytes"], { type: "image/jpeg" })
  );
  await client.updateMedia("rec_42", {
    fileName: "slab.jpg",
    siteID: "site-derry-01",
    notes: "Verified & approved",
    status: "Approved",
  });
  await client.deleteMedia("rec_42");
  await client.translateText("North slab poured", "pl");
  await client.getSasToken();
  await client.getSiteAnalytics();

  assert.equal(calls.length, 8);
  assert.equal(calls[0].options.method, "GET");
  assert.equal(calls[0].url, "https://logic.example/api/media?sig=2");

  assert.equal(calls[1].options.method, "GET");
  assert.equal(calls[1].url, "https://logic.example/api/media/rec_42?sig=3");

  assert.equal(calls[2].options.method, "POST");
  assert.ok(calls[2].options.body instanceof FormData);
  assert.equal(calls[2].options.body.get("siteID"), "site-belfast-01");
  assert.equal(calls[2].options.body.get("status"), "Pending Review");

  assert.equal(calls[3].options.method, "PUT");
  assert.equal(calls[3].url, "https://logic.example/api/media/rec_42?sig=4");
  assert.equal(JSON.parse(calls[3].options.body).siteID, "site-derry-01");

  assert.equal(calls[4].options.method, "DELETE");
  assert.equal(calls[4].url, "https://logic.example/api/media/rec_42?sig=5");

  assert.equal(calls[5].options.method, "POST");
  assert.equal(calls[5].url, "https://logic.example/api/translate?sig=6");
  assert.deepEqual(JSON.parse(calls[5].options.body), {
    text: "North slab poured",
    to: "pl",
  });

  assert.equal(
    calls[6].url,
    "https://func-cloverleaf.azurewebsites.net/api/sas-token"
  );
  assert.equal(
    calls[7].url,
    "https://func-cloverleaf.azurewebsites.net/api/site-analytics"
  );
});

test("frontend index.html contains CW1 Slide 4 wireframe elements and config.js contains zero secret keys", () => {
  const htmlPath = path.join(REPO_ROOT, "frontend/index.html");
  const cfgPath = path.join(REPO_ROOT, "frontend/js/config.js");
  assert.ok(fs.existsSync(htmlPath), "frontend/index.html must exist");
  assert.ok(fs.existsSync(cfgPath), "frontend/js/config.js must exist");

  const html = fs.readFileSync(htmlPath, "utf8");
  for (const requiredId of [
    'id="uploadForm"',
    'id="siteFilter"',
    'id="mediaGallery"',
    'id="viewModal"',
    'id="editModal"',
    'id="analyticsStrip"',
    'id="translateLang"',
  ]) {
    assert.ok(html.includes(requiredId), `Missing ${requiredId} in index.html`);
  }

  const cfg = fs.readFileSync(cfgPath, "utf8");
  for (const forbidden of [
    "Ocp-Apim-Subscription-Key",
    "AccountKey=",
    "cosmosAccountKey",
    "storageAccountKey",
    "translatorKey",
  ]) {
    assert.ok(!cfg.includes(forbidden), `Secret token ${forbidden} leaked in config.js`);
  }
});

test("app.js resets viewOpenOriginalBtn before fetch and wraps modal preview in position-relative", () => {
  const appJs = fs.readFileSync(path.join(REPO_ROOT, "frontend/js/app.js"), "utf8");
  const fnStart = appJs.indexOf("async function handleViewRecord");
  const fnSlice = appJs.slice(fnStart, fnStart + 1400);
  const resetIdx = fnSlice.indexOf('openBtn.classList.add("d-none")');
  const fetchIdx = fnSlice.indexOf("await api.getMedia(id)");
  assert.ok(resetIdx > 0 && resetIdx < fetchIdx, "openBtn must be hidden and reset before awaiting api.getMedia(id)");
  assert.ok(fnSlice.includes("position-relative"), "viewModal preview wrapper must include position-relative for media-type-pill");
});
