import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, waitFor } from "@testing-library/react";

vi.mock("../macb.js", () => ({
  initMacb: vi.fn(),
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function jsonResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => data,
  };
}

describe("Android evidence integration", () => {
  it("keeps the evidence placeholder selected and loads imports for the chosen evidence only", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (url === "/api/evidence/") {
        return jsonResponse([
          { id: 42, evidence_name: "Android Evidence A" },
          { id: 84, evidence_name: "Android Evidence B" },
        ]);
      }

      if (String(url).startsWith("/api/android/imports?")) {
        return jsonResponse({
          results: [],
          total: 0,
        });
      }

      throw new Error(`Unexpected request: ${url}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
      expect(selector.querySelector('option[value="84"]')).not.toBeNull();
    });

    expect(selector.value).toBe("");
    expect(fetchMock).toHaveBeenCalledWith("/api/evidence/", {});
    const callsBeforeEvidenceSelection = fetchMock.mock.calls.length;
    expect(fetchMock).toHaveBeenCalledWith("/api/evidence/", {});

    fireEvent.change(selector, {
      target: { value: "42" },
    });

    await waitFor(() => {
      expect(fetchMock.mock.calls.length).toBe(callsBeforeEvidenceSelection + 1);
    });

    const importRequest = fetchMock.mock.calls.map(([url]) => String(url)).find((url) => url.startsWith("/api/android/imports?") && url.includes("evidence_id=42"));
    const requestUrl = new URL(importRequest, "http://localhost");
    const params = requestUrl.searchParams;

    expect(requestUrl.pathname).toBe("/api/android/imports");
    expect(params.get("evidence_id")).toBe("42");
    expect(params.get("limit")).toBe("50");
    expect(params.get("offset")).toBe("0");

    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).includes("/api/android/imports?evidence_id=84")
      )
    ).toBe(false);
  });
});




describe("Android import history pagination", () => {
  it("loads the next and previous pages using offsets of 50", async () => {
    const imports = Array.from({ length: 60 }, (_, index) => ({
      id: index + 1,
      source_filename: `android-${index + 1}.csv`,
      record_count: 1,
      imported_at: "2027-01-01T00:00:00",
    }));

    const requestedOffsets = [];

    const fetchMock = vi.fn(async (url) => {
      const value = String(url);

      if (value === "/api/evidence/") {
        return jsonResponse([{ id: 42, evidence_name: "Android Evidence A" }]);
      }

      if (value.startsWith("/api/android/imports?")) {
        const params = new URL(value, "http://localhost").searchParams;
        const offset = Number(params.get("offset"));
        requestedOffsets.push(offset);

        return jsonResponse({
          results: imports.slice(offset, offset + 50),
          total: imports.length,
        });
      }

      if (value.includes("/artifacts?")) {
        return jsonResponse({ results: [], total: 0 });
      }

      if (value === "/api/yara/health" || value === "/api/yara/rules") {
        return jsonResponse({});
      }

      throw new Error(`Unexpected request: ${value}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
    });

    fireEvent.change(selector, { target: { value: "42" } });

    await waitFor(() => {
      expect(document.querySelector("#android-import-next")).not.toBeNull();
      expect(document.querySelector("#aalerts").textContent).toContain("android-50.csv");
    });

    expect(requestedOffsets).toEqual([0]);

    fireEvent.click(document.querySelector("#android-import-next"));

    await waitFor(() => {
      expect(document.querySelector("#android-import-previous")).not.toBeNull();
      expect(document.querySelector("#aalerts").textContent).toContain("android-51.csv");
      expect(document.querySelector("#aalerts").textContent).toContain("android-60.csv");
    });

    expect(requestedOffsets).toEqual([0, 50]);

    fireEvent.click(document.querySelector("#android-import-previous"));

    await waitFor(() => {
      expect(document.querySelector("#android-import-next")).not.toBeNull();
      expect(document.querySelector("#aalerts").textContent).toContain("android-1.csv");
    });

    expect(requestedOffsets).toEqual([0, 50, 0]);
  });
});


describe("Android pagination stale request protection", () => {
  it("does not allow previous-page artifacts to overwrite the current page", async () => {
    const imports = Array.from({ length: 60 }, (_, index) => ({
      id: index + 1,
      source_filename: `android-${index + 1}.csv`,
      record_count: 1,
      imported_at: "2027-01-01T00:00:00",
    }));

    const pendingArtifacts = new Map();

    const fetchMock = vi.fn(async (url) => {
      const value = String(url);

      if (value === "/api/evidence/") {
        return jsonResponse([{ id: 42, evidence_name: "Android Evidence A" }]);
      }

      if (value.startsWith("/api/android/imports?")) {
        const params = new URL(value, "http://localhost").searchParams;
        const offset = Number(params.get("offset"));

        return jsonResponse({
          results: imports.slice(offset, offset + 50),
          total: imports.length,
        });
      }

      if (value.includes("/artifacts?")) {
        const importId = Number(value.match(/\/imports\/(\d+)\/artifacts/)[1]);

        return new Promise((resolve) => {
          pendingArtifacts.set(importId, resolve);
        });
      }

      if (value === "/api/yara/health" || value === "/api/yara/rules") {
        return jsonResponse({});
      }

      throw new Error(`Unexpected request: ${value}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
    });

    fireEvent.change(selector, { target: { value: "42" } });

    await waitFor(() => {
      expect(pendingArtifacts.has(1)).toBe(true);
      expect(document.querySelector("#android-import-next")).not.toBeNull();
    });

    fireEvent.click(document.querySelector("#android-import-next"));

    await waitFor(() => {
      expect(pendingArtifacts.has(51)).toBe(true);
      expect(document.querySelector("#aalerts").textContent).toContain("android-51.csv");
    });

    pendingArtifacts.get(1)(jsonResponse({
      results: [{
        source_row_number: 1,
        artifact_type: "unclassified",
        raw_data: { marker: "STALE_PREVIOUS_PAGE" },
      }],
      total: 1,
    }));

    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(document.querySelector("#atable").textContent).not.toContain("STALE_PREVIOUS_PAGE");

    pendingArtifacts.get(51)(jsonResponse({
      results: [{
        source_row_number: 51,
        artifact_type: "unclassified",
        raw_data: { marker: "CURRENT_NEXT_PAGE" },
      }],
      total: 1,
    }));

    await waitFor(() => {
      expect(document.querySelector("#atable").textContent).toContain("CURRENT_NEXT_PAGE");
    });

    expect(document.querySelector("#atable").textContent).not.toContain("STALE_PREVIOUS_PAGE");
  });
});


describe("Android artifact filtering", () => {
  it("sends search and artifact type filters to the backend", async () => {
    const artifactRequests = [];

    const fetchMock = vi.fn(async (url) => {
      const value = String(url);

      if (value === "/api/evidence/") {
        return jsonResponse([{ id: 42, evidence_name: "Android Evidence A" }]);
      }

      if (value.startsWith("/api/android/imports?")) {
        return jsonResponse({
          results: [{
            id: 7,
            source_filename: "android-export.csv",
            record_count: 2,
            imported_at: "2027-01-01T00:00:00",
          }],
          total: 1,
        });
      }

      if (value.includes("/api/android/imports/7/artifacts?")) {
        const params = new URL(value, "http://localhost").searchParams;
        artifactRequests.push({
          search: params.get("search"),
          artifactType: params.get("artifact_type"),
          evidenceId: params.get("evidence_id"),
        });

        return jsonResponse({
          results: [{
            source_row_number: 1,
            artifact_type: "unclassified",
            raw_data: { package: "com.example.test" },
          }],
          total: 1,
        });
      }

      if (value === "/api/yara/health" || value === "/api/yara/rules") {
        return jsonResponse({});
      }

      throw new Error(`Unexpected request: ${value}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
    });

    fireEvent.change(selector, { target: { value: "42" } });

    await waitFor(() => {
      expect(artifactRequests.length).toBeGreaterThan(0);
    });

    fireEvent.input(document.querySelector("#asearch"), {
      target: { value: "com.example.test" },
    });

    await waitFor(() => {
      expect(artifactRequests.some(request =>
        request.search === "com.example.test"
      )).toBe(true);
    }, { timeout: 2000 });

    fireEvent.change(document.querySelector("#afilter"), {
      target: { value: "unclassified" },
    });

    await waitFor(() => {
      expect(artifactRequests.some(request =>
        request.search === "com.example.test" &&
        request.artifactType === "unclassified" &&
        request.evidenceId === "42"
      )).toBe(true);
    });
  });
});

describe("Android stale request protection", () => {
  it("does not allow an older evidence response to overwrite the current evidence", async () => {
    const pendingArtifacts = new Map();

    const fetchMock = vi.fn(async (url) => {
      const value = String(url);

      if (value === "/api/evidence/") {
        return jsonResponse([
          { id: 42, evidence_name: "Evidence A" },
          { id: 84, evidence_name: "Evidence B" },
        ]);
      }

      if (value.startsWith("/api/android/imports?")) {
        const params = new URL(value, "http://localhost").searchParams;
        const evidenceId = params.get("evidence_id");

        return jsonResponse({
          results: [{
            id: evidenceId === "42" ? 420 : 840,
            source_filename: evidenceId === "42" ? "evidence-a.csv" : "evidence-b.csv",
            record_count: 1,
            imported_at: "2027-01-01T00:00:00",
            source_sha256: "test-hash",
          }],
          total: 1,
        });
      }

      if (value.includes("/artifacts?")) {
        const importId = Number(value.match(/\/imports\/(\d+)\/artifacts/)[1]);

        return new Promise((resolve) => {
          pendingArtifacts.set(importId, resolve);
        });
      }

      if (value === "/api/yara/health" || value === "/api/yara/rules") {
        return jsonResponse({});
      }

      throw new Error(`Unexpected request: ${value}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
      expect(selector.querySelector('option[value="84"]')).not.toBeNull();
    });

    fireEvent.change(selector, { target: { value: "42" } });

    await waitFor(() => {
      expect(pendingArtifacts.has(420)).toBe(true);
    });

    fireEvent.change(selector, { target: { value: "84" } });

    await waitFor(() => {
      expect(pendingArtifacts.has(840)).toBe(true);
    });

    pendingArtifacts.get(840)(jsonResponse({
      results: [{
        source_row_number: 1,
        artifact_type: "unclassified",
        raw_data: { marker: "CURRENT_EVIDENCE_B" },
      }],
      total: 1,
    }));

    await waitFor(() => {
      expect(document.querySelector("#atable").textContent).toContain("CURRENT_EVIDENCE_B");
    });

    pendingArtifacts.get(420)(jsonResponse({
      results: [{
        source_row_number: 2,
        artifact_type: "unclassified",
        raw_data: { marker: "STALE_EVIDENCE_A" },
      }],
      total: 1,
    }));

    await new Promise(resolve => setTimeout(resolve, 50));

    expect(document.querySelector("#atable").textContent).toContain("CURRENT_EVIDENCE_B");
    expect(document.querySelector("#atable").textContent).not.toContain("STALE_EVIDENCE_A");
    expect(document.querySelector("#android-source").textContent).toContain("evidence-b.csv");
  });
});

describe("Android CSV import", () => {
  it("uploads a CSV without selecting existing evidence and loads the automatically created evidence", async () => {
    let uploadBody = null;
    let uploadEvidenceId = "not-uploaded";
    let uploadCompleted = false;

    const fetchMock = vi.fn(async (url, options = {}) => {
      const value = String(url);

      if (value === "/api/evidence/") {
        const evidence = [
          { id: 42, evidence_name: "Evidence A" },
          { id: 84, evidence_name: "Evidence B" },
        ];

        if (uploadCompleted) {
          evidence.push({
            id: 126,
            evidence_name: "autopsy-export.csv",
          });
        }

        return jsonResponse(evidence);
      }

      if (value.startsWith("/api/android/imports?")) {
        const params = new URL(value, "http://localhost").searchParams;

        if (params.get("evidence_id") !== "126" || !uploadCompleted) {
          return jsonResponse({ results: [], total: 0 });
        }

        return jsonResponse({
          results: [{
            id: 420,
            source_filename: "autopsy-export.csv",
            record_count: 2,
            imported_at: "2027-01-01T00:00:00",
            source_sha256: "synthetic-hash",
          }],
          total: 1,
        });
      }

      if (value === "/api/android/import" && options.method === "POST") {
        uploadBody = options.body;
        uploadEvidenceId = uploadBody.get("evidence_id");
        uploadCompleted = true;

        return jsonResponse({
          id: 420,
          evidence_id: 126,
          source_filename: "autopsy-export.csv",
          record_count: 2,
        });
      }

      if (value.includes("/api/android/imports/420/artifacts?")) {
        return jsonResponse({
          results: [{
            source_row_number: 1,
            artifact_type: "unclassified",
            raw_data: { marker: "IMPORTED_TEST_RECORD" },
          }],
          total: 1,
        });
      }

      if (value === "/api/yara/health" || value === "/api/yara/rules") {
        return jsonResponse({});
      }

      throw new Error(`Unexpected request: ${value}`);
    });

    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("scrollTo", vi.fn());

    vi.resetModules();
    const { default: App } = await import("../App.jsx");
    render(<App />);

    const selector = document.querySelector("#android-evidence");

    await waitFor(() => {
      expect(selector.querySelector('option[value="42"]')).not.toBeNull();
    });

    // The user starts in existing-evidence mode but does not select a record.
    expect(selector.value).toBe("");

    // Switch to the new CSV upload workflow.
    fireEvent.click(document.querySelector("#android-mode-new"));

    expect(document.querySelector("#android-mode-new").checked).toBe(true);
    expect(document.querySelector("#android-existing-panel").hidden).toBe(true);
    expect(document.querySelector("#android-upload-panel").hidden).toBe(false);

    const csvFile = new File(
      ["timestamp,package\n2027-01-01T00:00:00Z,com.example.test"],
      "autopsy-export.csv",
      { type: "text/csv" }
    );

    fireEvent.change(document.querySelector("#androidcsv"), {
      target: { files: [csvFile] },
    });

    fireEvent.submit(document.querySelector("#androidform"));

    await waitFor(() => {
      expect(uploadCompleted).toBe(true);
      expect(document.querySelector("#atable").textContent)
        .toContain("IMPORTED_TEST_RECORD");
    });

    // No existing evidence ID must be sent with the CSV upload.
    expect(uploadEvidenceId).toBeNull();
    expect(uploadBody.get("evidence_id")).toBeNull();
    expect(uploadBody.get("csv_file")).toBeInstanceOf(File);
    expect(uploadBody.get("csv_file").name).toBe("autopsy-export.csv");

    // The newly created evidence record should be selected automatically.
    expect(selector.value).toBe("126");
    expect(document.querySelector("#android-mode-existing").checked).toBe(true);
    expect(document.querySelector("#android-existing-panel").hidden).toBe(false);

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/android/import",
      expect.objectContaining({
        method: "POST",
        body: uploadBody,
      })
    );

    expect(document.querySelector("#aalerts").textContent)
      .toContain("autopsy-export.csv");
    expect(document.querySelector("#aalerts").textContent)
      .toContain("2 records");
  });
});

