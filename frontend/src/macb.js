
const PAGE_SIZE = 25;

export function initMacb() {
  const $ = (selector) => document.querySelector(selector);

  const uploadForm = $("#macb-upload-form");
  const uploadInput = $("#macb-file");
  const uploadStatus = $("#macb-upload-status");
  const importSelect = $("#macb-import-select");
  const importSummary = $("#macb-import-summary");
  const artifactSearch = $("#macb-artifact-search");
  const allocationFilter = $("#macb-allocation-filter");
  const artifactTable = $("#macb-artifact-table");
  const artifactStatus = $("#macb-artifact-status");
  const artifactPagination = $("#macb-artifact-pagination");
  const findingSeverity = $("#macb-finding-severity");
  const findingTable = $("#macb-finding-table");
  const findingStatus = $("#macb-finding-status");
  const findingPagination = $("#macb-finding-pagination");
  const refreshButton = $("#macb-refresh");

  if (!uploadForm || uploadForm.dataset.initialized === "true") {
    return;
  }

  uploadForm.dataset.initialized = "true";

  const state = {
    imports: [],
    selectedImportId: null,
    artifactOffset: 0,
    findingOffset: 0,
    artifactTotal: 0,
    findingTotal: 0,
    artifactSearch: "",
    allocation: "",
    severity: "",
    loading: false
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[character]);
  }

  function formatTimestamp(value) {
    if (!value) return "Unavailable";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
      return "Invalid timestamp";
    }

    return date.toISOString().replace("T", " ").replace(".000Z", " UTC");
  }

  function formatBytes(value) {
    if (value === null || value === undefined) return "—";

    const size = Number(value);

    if (!Number.isFinite(size) || size < 0) return "—";
    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(2)} KB`;

    return `${(size / (1024 * 1024)).toFixed(2)} MB`;
  }

  async function requestJson(url, options = {}) {
    const response = await fetch(url, options);

    let data;

    try {
      data = await response.json();
    } catch {
      throw new Error("The backend returned an invalid response.");
    }

    if (!response.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : data.detail?.message || "The MACB request failed.";

      throw new Error(detail);
    }

    return data;
  }

  function selectedImport() {
    return state.imports.find(
      (item) => item.id === state.selectedImportId
    ) || null;
  }

  function renderImportSelect() {
    if (!importSelect) return;

    if (!state.imports.length) {
      importSelect.innerHTML = '<option value="">No imports available</option>';
      importSelect.disabled = true;
      return;
    }

    importSelect.disabled = false;

    importSelect.innerHTML = state.imports.map((item) => `
      <option value="${item.id}">
        ${escapeHtml(item.source_filename)} — ${item.record_count} records
      </option>
    `).join("");

    importSelect.value = String(state.selectedImportId);
  }

  function renderImportSummary(item) {
    if (!importSummary) return;

    if (!item) {
      importSummary.innerHTML = '<p class="sub">Upload an Autopsy MACB CSV to begin.</p>';
      return;
    }

    importSummary.innerHTML = `
      <div class="stats macb-stats">
        <div class="card">
          <span>Imported artifacts</span>
          <strong>${item.record_count}</strong>
        </div>
        <div class="card">
          <span>Generated findings</span>
          <strong>${item.finding_count}</strong>
        </div>
        <div class="card">
          <span>Source tool</span>
          <strong>${escapeHtml(item.source_tool)}</strong>
        </div>
        <div class="card">
          <span>Import ID</span>
          <strong>#${item.id}</strong>
        </div>
      </div>
      <div class="card macb-hash">
        <p><b>Source file:</b> ${escapeHtml(item.source_filename)}</p>
        <p><b>Imported:</b> ${escapeHtml(formatTimestamp(item.imported_at))}</p>
        <p><b>SHA-256:</b></p>
        <code>${escapeHtml(item.source_sha256)}</code>
      </div>
    `;
  }

  function renderPagination(container, total, offset, onPrevious, onNext) {
    if (!container) return;

    const start = total ? offset + 1 : 0;
    const end = Math.min(offset + PAGE_SIZE, total);

    container.innerHTML = `
      <span class="sub">Showing ${start}–${end} of ${total}</span>
      <div class="macb-page-buttons">
        <button type="button" class="btn ghost" data-page="previous"
          ${offset <= 0 ? "disabled" : ""}>Previous</button>
        <button type="button" class="btn ghost" data-page="next"
          ${offset + PAGE_SIZE >= total ? "disabled" : ""}>Next</button>
      </div>
    `;

    container.querySelector('[data-page="previous"]')
      ?.addEventListener("click", onPrevious);

    container.querySelector('[data-page="next"]')
      ?.addEventListener("click", onNext);
  }

  async function loadImports(preferredId = null) {
    const data = await requestJson("/api/macb/imports?limit=50&offset=0");

    state.imports = Array.isArray(data.results) ? data.results : [];

    const preferred = state.imports.find(
      (item) => item.id === preferredId
    );

    const previous = state.imports.find(
      (item) => item.id === state.selectedImportId
    );

    state.selectedImportId = preferred?.id
      ?? previous?.id
      ?? state.imports[0]?.id
      ?? null;

    renderImportSelect();

    const item = selectedImport();
    renderImportSummary(item);

    if (item) {
      await loadSelectedImport();
    } else {
      clearResults();
    }
  }

  function clearResults() {
    if (artifactTable) {
      artifactTable.innerHTML = `
        <tbody><tr><td>No MACB artifacts available.</td></tr></tbody>
      `;
    }

    if (findingTable) {
      findingTable.innerHTML = `
        <tbody><tr><td>No MACB findings available.</td></tr></tbody>
      `;
    }

    if (artifactStatus) artifactStatus.textContent = "No import selected.";
    if (findingStatus) findingStatus.textContent = "No import selected.";
    if (artifactPagination) artifactPagination.innerHTML = "";
    if (findingPagination) findingPagination.innerHTML = "";
  }

  async function loadSelectedImport() {
    if (!state.selectedImportId) {
      clearResults();
      return;
    }

    renderImportSummary(selectedImport());

    await Promise.all([
      loadArtifacts(),
      loadFindings()
    ]);
  }

  async function loadArtifacts() {
    if (!state.selectedImportId) return;

    if (artifactStatus) artifactStatus.textContent = "Loading artifacts…";

    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(state.artifactOffset)
    });

    if (state.artifactSearch.trim()) {
      params.set("search", state.artifactSearch.trim());
    }

    if (state.allocation) {
      params.set("allocation", state.allocation);
    }

    try {
      const data = await requestJson(
        `/api/macb/imports/${state.selectedImportId}/artifacts?${params}`
      );

      state.artifactTotal = data.total;
      renderArtifacts(data.results || []);

      if (artifactStatus) {
        artifactStatus.textContent = `${data.total} matching artifacts`;
      }

      renderPagination(
        artifactPagination,
        state.artifactTotal,
        state.artifactOffset,
        () => {
          state.artifactOffset = Math.max(0, state.artifactOffset - PAGE_SIZE);
          loadArtifacts();
        },
        () => {
          state.artifactOffset += PAGE_SIZE;
          loadArtifacts();
        }
      );
    } catch (error) {
      if (artifactStatus) artifactStatus.textContent = error.message;
    }
  }

  function renderArtifacts(items) {
    if (!artifactTable) return;

    if (!items.length) {
      artifactTable.innerHTML = `
        <thead><tr><th>Artifact</th></tr></thead>
        <tbody><tr><td>No matching artifacts found.</td></tr></tbody>
      `;
      return;
    }

    artifactTable.innerHTML = `
      <thead>
        <tr>
          <th>Row</th>
          <th>Name</th>
          <th>Location</th>
          <th>Allocation</th>
          <th>Modified (M)</th>
          <th>Access (A)</th>
          <th>Changed (C)</th>
          <th>Created (B)</th>
          <th>Size</th>
        </tr>
      </thead>
      <tbody>
        ${items.map((item) => `
          <tr>
            <td>${item.source_row_number}</td>
            <td>${escapeHtml(item.name)}</td>
            <td class="macb-location">${escapeHtml(item.location || "Unavailable")}</td>
            <td>${escapeHtml(item.flags_dir || "Unknown")}</td>
            <td>${escapeHtml(formatTimestamp(item.modified_time))}</td>
            <td>${escapeHtml(formatTimestamp(item.access_time))}</td>
            <td>${escapeHtml(formatTimestamp(item.change_time))}</td>
            <td>${escapeHtml(formatTimestamp(item.created_time))}</td>
            <td>${escapeHtml(formatBytes(item.size))}</td>
          </tr>
        `).join("")}
      </tbody>
    `;
  }

  async function loadFindings() {
    if (!state.selectedImportId) return;

    if (findingStatus) findingStatus.textContent = "Loading findings…";

    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(state.findingOffset)
    });

    if (state.severity) {
      params.set("severity", state.severity);
    }

    try {
      const data = await requestJson(
        `/api/macb/imports/${state.selectedImportId}/findings?${params}`
      );

      state.findingTotal = data.total;
      renderFindings(data.results || []);

      if (findingStatus) {
        findingStatus.textContent = `${data.total} matching findings`;
      }

      renderPagination(
        findingPagination,
        state.findingTotal,
        state.findingOffset,
        () => {
          state.findingOffset = Math.max(0, state.findingOffset - PAGE_SIZE);
          loadFindings();
        },
        () => {
          state.findingOffset += PAGE_SIZE;
          loadFindings();
        }
      );
    } catch (error) {
      if (findingStatus) findingStatus.textContent = error.message;
    }
  }

  function renderFindings(items) {
    if (!findingTable) return;

    if (!items.length) {
      findingTable.innerHTML = `
        <thead><tr><th>Finding</th></tr></thead>
        <tbody><tr><td>No findings for this filter.</td></tr></tbody>
      `;
      return;
    }

    findingTable.innerHTML = `
      <thead>
        <tr>
          <th>Severity</th>
          <th>Category</th>
          <th>Finding</th>
          <th>Description</th>
          <th>Affected fields</th>
          <th>Difference</th>
        </tr>
      </thead>
      <tbody>
        ${items.map((item) => `
          <tr>
            <td>
              <span class="tg ${item.severity === "review" ? "md" : "ok"}">
                ${escapeHtml(item.severity.toUpperCase())}
              </span>
            </td>
            <td>${escapeHtml(item.category)}</td>
            <td>${escapeHtml(item.title)}</td>
            <td class="macb-description">${escapeHtml(item.description)}</td>
            <td>${escapeHtml((item.affected_fields || []).join(", "))}</td>
            <td>${item.time_difference_seconds == null
              ? "—"
              : `${item.time_difference_seconds} seconds`}
            </td>
          </tr>
        `).join("")}
      </tbody>
    `;
  }

  async function uploadCsv(file) {
    const formData = new FormData();
    formData.append("csv_file", file);

    if (uploadStatus) uploadStatus.textContent = "Uploading and analysing CSV…";

    try {
      const result = await requestJson("/api/macb/import", {
        method: "POST",
        body: formData
      });

      if (uploadStatus) {
        uploadStatus.textContent =
          `Successfully imported ${result.record_count} artifacts and generated ${result.finding_count} findings.`;
      }

      state.artifactOffset = 0;
      state.findingOffset = 0;

      await loadImports(result.id);
    } catch (error) {
      if (uploadStatus) {
        uploadStatus.textContent = `Import failed: ${error.message}`;
      }
    }
  }

  function resetFilters() {
    state.artifactOffset = 0;
    state.findingOffset = 0;
  }

  uploadForm.addEventListener("submit", (event) => {
    event.preventDefault();

    const file = uploadInput?.files?.[0];

    if (!file) {
      if (uploadStatus) uploadStatus.textContent = "Choose an Autopsy CSV file first.";
      return;
    }

    if (!file.name.toLowerCase().endsWith(".csv")) {
      if (uploadStatus) uploadStatus.textContent = "Only CSV files are accepted.";
      return;
    }

    uploadCsv(file);
  });

  importSelect?.addEventListener("change", async () => {
    const value = Number(importSelect.value);

    if (!Number.isInteger(value) || value <= 0) return;

    state.selectedImportId = value;
    resetFilters();
    await loadSelectedImport();
  });

  artifactSearch?.addEventListener("input", () => {
    state.artifactSearch = artifactSearch.value;
    state.artifactOffset = 0;

    clearTimeout(artifactSearch._macbTimer);

    artifactSearch._macbTimer = setTimeout(loadArtifacts, 300);
  });

  allocationFilter?.addEventListener("change", () => {
    state.allocation = allocationFilter.value;
    state.artifactOffset = 0;
    loadArtifacts();
  });

  findingSeverity?.addEventListener("change", () => {
    state.severity = findingSeverity.value;
    state.findingOffset = 0;
    loadFindings();
  });

  refreshButton?.addEventListener("click", async () => {
    try {
      await loadImports(state.selectedImportId);
      if (uploadStatus) uploadStatus.textContent = "MACB data refreshed.";
    } catch (error) {
      if (uploadStatus) uploadStatus.textContent = error.message;
    }
  });

  loadImports().catch((error) => {
    if (uploadStatus) uploadStatus.textContent = error.message;
  });
}
