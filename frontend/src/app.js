import { initMacb } from "./macb.js";
let started = false;

export function initApp() {
  if (started) return;
  started = true;

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;"
  }[c]));

  /* ---------- demo data ---------- */

  const evidence = [
    { ic: "AB", name: "android_extract.tar", type: "Android logical extraction", tag: "AND" },
    { ic: "REG", name: "NTUSER.DAT", type: "Windows registry hive", tag: "REG" },
    { ic: "NT", name: "ntfs_partition.dd", type: "Raw NTFS image", tag: "FS" },
    { ic: "FAT", name: "disk_fat32.dd", type: "Raw FAT32 image", tag: "FS" }
  ].map(e => ({ ...e, meta: e.type + " Ã‚Â· SHA-256 verified" }));

  const findings = [
    { t: "Sideloaded Android app with SMS and contacts access", s: "AND-01 Ã‚Â· com.sys.updater Ã‚Â· unknown source Ã‚Â· 04:10 UTC", sev: "hi" },
    { t: "Run-key persistence pointing to update.exe", s: "REG-01 Ã‚Â· NTUSER.DAT Ã‚Â· HKCU Run Ã‚Â· 04:19 UTC", sev: "hi" },
    { t: "Recently modified executable observed", s: "FS-01 Ã‚Â· NTFS metadata anomaly Ã‚Â· 04:21 UTC", sev: "md" }
  ];

  const timeline = [
    ["04:10:02", "Unknown APK sideloaded", "android_extract.tar Ã‚Â· com.sys.updater"],
    ["04:15:10", "USB storage device connected", "SYSTEM hive Ã‚Â· USBSTOR"],
    ["04:19:44", "Run-key persistence added", "NTUSER.DAT Ã‚Â· update.exe"],
    ["04:21:44", "Executable metadata changed", "NTFS image Ã‚Â· inode offset observed"]
  ];



  const macb = [
    ["04:10:02", "M", "/etc/cron.d", "512 KB", "FAT32"],
    ["04:16:12", "A", "/pass.txt", "2 KB", "FAT32"],
    ["04:19:44", "C", "/Windows/Temp/update.exe", "1.2 MB", "NTFS"],
    ["04:21:09", "M", "/Users/Public/readme.txt", "4 KB", "NTFS"]
  ];

  const custody = [
    ["04:00:11", "Acquired", "android_extract.tar", "Analyst", "Hash recorded"],
    ["04:02:40", "Verified", "NTUSER.DAT", "Analyst", "SHA-256 match"],
    ["04:05:03", "Indexed", "ntfs_partition.dd", "System", "Metadata parsed"],
    ["04:08:57", "Reviewed", "disk_fat32.dd", "Analyst", "Findings approved"]
  ];

  /* ---------- helpers ---------- */

  const toast = msg => {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toast.id);
    toast.id = setTimeout(() => t.classList.remove("on"), 2400);
  };

  const table = (el, head, rows, cell = v => esc(v)) => {
    el.innerHTML =
      "<thead><tr>" +
      head.map(h => `<th>${h}</th>`).join("") +
      "</tr></thead><tbody>" +
      rows.map(r =>
        "<tr>" +
        r.map((v, i) => `<td>${cell(v, i)}</td>`).join("") +
        "</tr>"
      ).join("") +
      "</tbody>";
  };


  const download = (name, text, type) => {
    const a = document.createElement("a");
    const url = URL.createObjectURL(new Blob([text], { type }));
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  };

  /* ---------- projects ---------- */

  const DAY = 864e5;

  const seed = () => {
    const t = Date.now();

    return {
      active: "apt",
      activeCase: "APT-2026-Incident",
      list: [
        {
          id: "apt",
          name: "APT Investigation",
          type: "Incident investigation",
          desc: "Suspected intrusion across Android, registry and disk evidence.",
          instr: "Focus on identifying suspicious Windows Registry modifications.\nCorrelate findings with file system artefacts.\nConvert timestamps into UTC.\nDistinguish confirmed findings from AI-generated hypotheses.\nReference the source evidence for every finding.",
          cases: ["APT-2026-Incident", "APT-2026-Endpoint", "APT-2026-Network"],
          files: ["android_extract.tar", "NTUSER.DAT", "ntfs_partition.dd", "disk_fat32.dd"],
          chats: [],
          updated: t,
          archived: false
        },
        {
          id: "mal",
          name: "Malware Analysis",
          type: "Malware analysis",
          desc: "Static and metadata analysis of a suspicious executable.",
          instr: "Focus on persistence mechanisms and file system timestamps.\nMark anything unverified as a hypothesis.",
          cases: ["MAL-2026-Sample01"],
          files: ["ntfs_partition.dd"],
          chats: [],
          updated: t - 2 * DAY,
          archived: false
        },
        {
          id: "ins",
          name: "Insider Threat Investigation",
          type: "Insider threat investigation",
          desc: "Removable media and file access review for a departing employee.",
          instr: "Prioritise USB history and recently accessed files.\nReference the source evidence for every finding.",
          cases: ["INS-2026-Laptop"],
          files: ["NTUSER.DAT", "disk_fat32.dd"],
          chats: [],
          updated: t - 5 * DAY,
          archived: false
        }
      ]
    };
  };

  let P;

  try {
    P = JSON.parse(localStorage.getItem("dt-projects-v1"));
  } catch {
    P = null;
  }

  const live = () =>
    P && P.list ? P.list.filter(p => !p.archived) : [];

  if (!P || !live().length) P = seed();

  const cur = () =>
    P.list.find(p => p.id === P.active && !p.archived) || live()[0];

  P.active = cur().id;

  if (!cur().cases.includes(P.activeCase)) {
    P.activeCase = cur().cases[0] || "";
  }

  const save = () => {
    try {
      localStorage.setItem("dt-projects-v1", JSON.stringify(P));
    } catch {
      /* Keep the current session usable if local storage is unavailable. */
    }
  };

  const rel = t => {
    const d = Math.floor((Date.now() - t) / DAY);
    return d < 1 ? "today" : d === 1 ? "yesterday" : d + " days ago";
  };

  const plural = (n, w) => n + " " + w + (n === 1 ? "" : "s");
  const touch = p => {
    p.updated = Date.now();
    save();
  };

  function renderTop() {
    $("#proj").innerHTML = live()
      .map(p => `<option value="${p.id}">${esc(p.name)}</option>`)
      .join("");

    $("#proj").value = P.active;

    const c = cur().cases;

    $("#case").innerHTML = c.length
      ? c.map(n => `<option>${esc(n)}</option>`).join("")
      : "<option>No cases yet</option>";

    if (c.length) $("#case").value = P.activeCase;
  }

  function renderNav() {
    $("#projnav").innerHTML = live().map(p => {
      const on = p.id === P.active;

      return `<button class="pi${on ? " on" : ""}" data-p="${p.id}">
        <b>${esc(p.name)}</b>
        <small>${plural(p.cases.length, "case")} Ã‚Â· Updated ${rel(p.updated)}</small>
      </button>` +
      (on
        ? p.cases.map(c =>
            `<button class="pc${c === P.activeCase ? " on" : ""}" data-c="${esc(c)}">${esc(c)}</button>`
          ).join("")
        : "");
    }).join("");
  }

  function renderCtx() {
    $("#ctx").innerHTML =
      `Project context: <b>${esc(cur().name)}</b> Ã‚Â· Case ${esc(P.activeCase || "none")} Ã‚Â· Evidence from other projects is excluded`;
  }

  function renderChat() {
    $("#msgs").innerHTML = "";

    say(
      "ai",
      "Ask a question about this project's evidence. I'll answer from indexed artifacts and cite the sources."
    );

    cur().chats.forEach(c => {
      say("me", esc(c.q));
      say("ai", c.a, c.s);
    });

    renderCtx();
  }

  function renderDrawer() {
    const f = cur().files;

    $("#evdrawer").innerHTML = f.length
      ? f.map(n =>
          evRow(
            evidence.find(e => e.name === n) || {
              ic: n.split(".").pop().slice(0, 3).toUpperCase(),
              name: n,
              meta: "Ingested file Ã‚Â· SHA-256 verified",
              tag: "NEW"
            }
          )
        ).join("")
      : '<p class="sub">No evidence linked to this project yet.</p>';
  }

  function renderProjects() {
    const q = $("#psearch").value.toLowerCase();
    const arch = $("#parch").checked;

    const hay = p =>
      [p.name, p.desc, p.type, p.instr, ...p.cases, ...p.files,
        ...p.chats.map(c => c.q + " " + c.a)]
        .join(" ")
        .toLowerCase();

    const list = P.list.filter(
      p => (arch || !p.archived) && hay(p).includes(q)
    );

    $("#pgrid").innerHTML = list.length
      ? list.map(p =>
          `<article class="card pcard${p.id === P.active && !p.archived ? " on" : ""}${p.archived ? " arch" : ""}">
            <div class="phd">
              <h3>${esc(p.name)}</h3>
              <span class="tg ok">${esc(p.type)}</span>
            </div>
            <p class="sub">${esc(p.desc || "No description")}</p>
            <p class="meta">${plural(p.cases.length, "case")} Ã‚Â· ${plural(p.chats.length, "AI conversation")} Ã‚Â· Updated ${rel(p.updated)}</p>
            <div class="acts">
              ${
                p.archived
                  ? `<button class="btn ghost" data-act="restore" data-p="${p.id}">Restore</button>`
                  : `<button class="btn${p.id === P.active ? " ghost" : ""}" data-act="open" data-p="${p.id}">${p.id === P.active ? "Active" : "Open"}</button>
                     <button class="btn ghost" data-act="archive" data-p="${p.id}">Archive</button>`
              }
            </div>
          </article>`
        ).join("")
      : '<p class="sub">No projects match. Clear the search or create a new project.</p>';

    const p = cur();

    $("#pdname").textContent = p.name;
    $("#pddesc").textContent = p.desc || "No description";

    if (document.activeElement !== $("#pinst")) {
      $("#pinst").value = p.instr;
    }

    $("#pcases").innerHTML = p.cases.length
      ? p.cases.map(c =>
          `<button class="row" data-c="${esc(c)}">
            <div class="t"><b>${esc(c)}</b></div>
            ${c === P.activeCase ? '<span class="tg ok">ACTIVE</span>' : ""}
          </button>`
        ).join("")
      : '<p class="sub">No cases yet. Add one below.</p>';

    $("#pfiles").innerHTML = p.files.length
      ? p.files.map(n =>
          `<div class="row">
            <span class="ic">${esc(n.split(".").pop().slice(0, 3).toUpperCase())}</span>
            <div class="t">
              <b>${esc(n)}</b>
              <small>Referenced, never modified</small>
            </div>
          </div>`
        ).join("")
      : '<p class="sub">No evidence yet. Add files in <a href="#ingest" style="color:var(--cy)">Evidence ingestion</a>.</p>';

    $("#pchats").innerHTML = p.chats.length
      ? p.chats.slice(-5).reverse().map(c =>
          `<a class="row" href="#ai">
            <div class="t">
              <b>${esc(c.q)}</b>
              <small>${esc(c.c || "")}</small>
            </div>
          </a>`
        ).join("")
      : '<p class="sub">Questions you ask in AI &amp; RAG are saved here.</p>';
  }

  function renderDash() {
    drawPaper();
  }

  function renderAll() {
    renderTop();
    renderNav();
    renderProjects();
    renderChat();
    renderDrawer();
    renderDash();
  }

  function setProject(id) {
    P.active = id;
    P.activeCase = cur().cases[0] || "";
    save();
    renderAll();
    toast("Project: " + cur().name);
  }

  function addFile(n) {
    const p = cur();

    if (!p.files.includes(n)) {
      p.files.push(n);
      touch(p);
      renderDrawer();
      renderProjects();
    }
  }

  $("#proj").onchange = e => setProject(e.target.value);

  $("#case").onchange = e => {
    P.activeCase = e.target.value;
    save();
    renderNav();
    renderCtx();
    renderProjects();
    drawPaper();
    toast("Case: " + e.target.value);
  };

  $("#projnav").onclick = e => {
    const c = e.target.closest("[data-c]");
    const p = e.target.closest("[data-p]");

    if (c) {
      P.activeCase = c.dataset.c;
      save();
      renderTop();
      renderNav();
      renderProjects();
      renderCtx();
      drawPaper();
    } else if (p && p.dataset.p !== P.active) {
      setProject(p.dataset.p);
    }
  };

  $("#pcases").onclick = e => {
    const c = e.target.closest("[data-c]");

    if (c) {
      P.activeCase = c.dataset.c;
      save();
      renderTop();
      renderNav();
      renderProjects();
      renderCtx();
      drawPaper();
    }
  };

  $("#pgrid").onclick = e => {
    const b = e.target.closest("[data-act]");
    if (!b) return;

    const p = P.list.find(x => x.id === b.dataset.p);
    const act = b.dataset.act;

    if (act === "open") {
      setProject(p.id);
    } else if (act === "restore") {
      p.archived = false;
      touch(p);
      renderAll();
      toast("Restored " + p.name);
    } else if (live().length < 2) {
      toast("Keep at least one active project");
    } else {
      p.archived = true;
      touch(p);

      if (P.active === p.id) {
        P.active = live()[0].id;
        P.activeCase = cur().cases[0] || "";
      }

      save();
      renderAll();
      toast("Archived " + p.name);
    }
  };

  ["psearch", "parch"].forEach(id =>
    $("#" + id).addEventListener("input", renderProjects)
  );

  $("#psave").onclick = () => {
    cur().instr = $("#pinst").value.trim();
    touch(cur());
    renderProjects();
    toast("Instructions saved");
  };

  $("#pcaseform").onsubmit = e => {
    e.preventDefault();

    const n = $("#pcasename").value.trim();
    const p = cur();

    if (!n) return;
    if (p.cases.includes(n)) return toast("That case already exists");

    p.cases.push(n);
    P.activeCase = n;
    touch(p);
    $("#pcasename").value = "";
    renderAll();
    toast("Case added: " + n);
  };

  const openNew = () => {
    $("#pform").reset();
    $("#pdlg").showModal();
    $("#pn").focus();
  };

  $("#addproj").onclick = openNew;
  $("#pnew").onclick = openNew;

  $("#pform").onsubmit = e => {
    if (e.submitter && e.submitter.value !== "ok") return;

    const name = $("#pn").value.trim();
    if (!name) return;

    const p = {
      id: "p" + Date.now(),
      name,
      type: $("#pt").value,
      desc: $("#pd").value.trim(),
      instr: "Convert timestamps into UTC.\nDistinguish confirmed findings from AI-generated hypotheses.\nReference the source evidence for every finding.",
      cases: [],
      files: [],
      chats: [],
      updated: Date.now(),
      archived: false
    };

    P.list.unshift(p);
    location.hash = location.hash || "projects";
    setProject(p.id);
  };

  /* ---------- routing ---------- */

  const titles = {
    dashboard: "Overview",
    ai: "Local AI & RAG Engine",
    android: "Android Autopsy",
    registry: "Windows Registry Forensics",
    fs: "File System Forensics",
    reports: "Incident Reports",
    ftk: "FTK Imager Analysis",
    macb: "Autopsy MACB Analysis",
    ingest: "Evidence Ingestion",
    projects: "Projects",
    custody: "Chain of Custody"
  };

  function route() {
    const v = titles[location.hash.slice(1)]
      ? location.hash.slice(1)
      : "dashboard";

    $$(".view").forEach(s =>
      s.classList.toggle("on", s.id === "v-" + v)
    );

    $$("nav a").forEach(a =>
      a.classList.toggle("on", a.dataset.v === v)
    );

    $("#crumb").textContent = titles[v];
    $("#side").classList.remove("open");
    scrollTo(0, 0);
  }

  addEventListener("hashchange", route);

  $("#menu").onclick = () => $("#side").classList.toggle("open");

  $("#newcase").onclick = () => {
    location.hash = "projects";
    setTimeout(() => $("#pcasename").focus(), 60);
  };

  $("#help").onclick = () =>
    toast("Tip: ask the AI to link the Android APK to registry persistence");

  /* ---------- render static lists ---------- */

  $("#findings").innerHTML = findings.map(f =>
    `<div class="row sev ${f.sev === "md" ? "m" : ""}">
      <div class="t">
        <b>${esc(f.t)}</b>
        <small>${esc(f.s)}</small>
      </div>
      <span class="tg ${f.sev}">${f.sev === "hi" ? "HIGH" : "MEDIUM"}</span>
    </div>`
  ).join("");

  const evRow = e =>
    `<div class="row" data-ev="${esc(e.name)}">
      <span class="ic">${esc(e.ic)}</span>
      <div class="t">
        <b>${esc(e.name)}</b>
        <small>${esc(e.meta)}</small>
      </div>
      <span class="tg ok">${esc(e.tag)}</span>
    </div>`;

  $("#evlist").innerHTML = evidence.map(evRow).join("");
  $("#evdrawer").innerHTML = evidence.map(evRow).join("");

  $("#timeline").innerHTML = timeline.map(t =>
    `<li>
      <time>${esc(t[0])}</time>
      <div>${esc(t[1])}<small>${esc(t[2])}</small></div>
    </li>`
  ).join("");

  table($("#ctable"), ["Time (UTC)", "Action", "Evidence", "By", "Note"], custody);

  /* ---------- filterable tables ---------- */

  function filtered(rows, q, f, col) {
    q = q.toLowerCase();

    return rows.filter(
      r => (!f || r[col] === f) &&
        r.join(" ").toLowerCase().includes(q)
    );
  }


  /* ---------- Registry API integration ---------- */

  let registryEvidenceId = null;
  let registryArtifacts = [];
  let registryRequestId = 0;
  let registryAnalysisInProgress = false;

  async function registryFetchJson(url, options = {}) {
    const response = await fetch(url, options);
    let data;

    try {
      data = await response.json();
    } catch {
      throw new Error("The Registry backend returned an invalid response.");
    }

    if (!response.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : data.detail?.message || "The Registry request could not be completed.";
      throw new Error(detail);
    }

    return data;
  }

  function registryStatus(message) {
    $("#registry-status").textContent = message;
  }

  function registryUpdateButton() {
    const selected = Number(registryEvidenceId);
    const hasTool = $("#registry-run-recmd").checked ||
      $("#registry-run-sbecmd").checked;

    $("#registry-analyze").disabled =
      !Number.isSafeInteger(selected) ||
      selected <= 0 ||
      !hasTool ||
      registryAnalysisInProgress;
  }

  function registryUpdateStats() {
    const hives = new Set(
      registryArtifacts
        .map(item => String(item.hive_type || "").trim())
        .filter(Boolean)
    );

    $("#registry-stat-hives").textContent = hives.size;
    $("#registry-stat-artifacts").textContent = registryArtifacts.length;
    $("#registry-stat-recmd").textContent =
      registryArtifacts.filter(item => item.source_tool === "RECmd").length;
    $("#registry-stat-sbecmd").textContent =
      registryArtifacts.filter(item => item.source_tool === "SBECmd").length;
  }

  function registryDrawArtifacts() {
    const query = $("#rsearch").value.trim().toLowerCase();
    const selectedHive = $("#rfilter").value;

    const rows = registryArtifacts
      .filter(item => {
        const hive = String(item.hive_type || "");
        const searchable = [
          item.timestamp_raw,
          item.timestamp,
          item.hive_type,
          item.key_path,
          item.folder_path,
          item.value_name,
          item.value_data,
          item.folder_name,
          item.description,
          item.source_tool
        ].map(value => String(value ?? "")).join(" ").toLowerCase();

        return (!selectedHive || hive === selectedHive) &&
          searchable.includes(query);
      })
      .map(item => [
        item.timestamp_raw || item.timestamp || "",
        item.hive_type || "",
        item.key_path || item.folder_path || "",
        item.value_data ?? item.folder_name ?? item.value_name ?? item.description ?? "",
        item.source_tool || ""
      ]);

    table(
      $("#rtable"),
      ["Timestamp", "Hive", "Key path", "Value", "Source tool"],
      rows
    );
  }

  function registryUpdateHiveFilter() {
    const filter = $("#rfilter");
    const previous = filter.value;

    const hives = [...new Set(
      registryArtifacts
        .map(item => String(item.hive_type || "").trim())
        .filter(Boolean)
    )].sort((a, b) => a.localeCompare(b));

    filter.innerHTML =
      '<option value="">All hives</option>' +
      hives.map(hive =>
        `<option value="${esc(hive)}">${esc(hive)}</option>`
      ).join("");

    if (hives.includes(previous)) {
      filter.value = previous;
    }
  }

  async function registryLoadArtifacts() {
    if (!registryEvidenceId) {
      registryArtifacts = [];
      registryUpdateHiveFilter();
      registryUpdateStats();
      registryDrawArtifacts();
      $("#registry-source").textContent =
        "Select evidence to view Registry artifacts.";
      return true;
    }

    const evidenceId = registryEvidenceId;
    const requestId = ++registryRequestId;

    registryStatus("Loading Registry artifacts...");

    try {
      const data = await registryFetchJson(
        `/api/registry/evidence/${encodeURIComponent(evidenceId)}/artifacts`
      );

      if (requestId !== registryRequestId ||
          evidenceId !== registryEvidenceId) {
        return false;
      }

      if (!Array.isArray(data)) {
        throw new Error("The Registry artifact response has an unexpected format.");
      }

      registryArtifacts = data;
      registryUpdateHiveFilter();
      registryUpdateStats();
      registryDrawArtifacts();

      $("#registry-source").textContent =
        `${registryArtifacts.length} Registry artifact(s) loaded for evidence ID ${evidenceId}.`;

      registryStatus(
        registryArtifacts.length
          ? "Registry artifacts loaded."
          : "No Registry artifacts have been imported for this evidence record yet."
      );

      return true;
    } catch (error) {
      if (requestId !== registryRequestId) return false;

      registryArtifacts = [];
      registryUpdateHiveFilter();
      registryUpdateStats();
      registryDrawArtifacts();
      registryStatus(error.message);

      return false;
    }
  }

  async function registryLoadEvidence() {
    const select = $("#registry-evidence");

    select.disabled = true;
    select.innerHTML = '<option value="">Loading evidence records...</option>';
    registryEvidenceId = null;
    registryArtifacts = [];
    registryRequestId++;

    registryUpdateHiveFilter();
    registryUpdateStats();
    registryDrawArtifacts();
    registryUpdateButton();

    try {
      const data = await registryFetchJson("/api/evidence/");

      if (!Array.isArray(data)) {
        throw new Error("The evidence response has an unexpected format.");
      }

      const validEvidence = data.filter(item => {
        const id = Number(item.id);
        return Number.isSafeInteger(id) && id > 0;
      });

      select.innerHTML =
        '<option value="">Select an evidence record...</option>' +
        validEvidence.map(item => {
          const label = item.evidence_name ||
            item.file_name ||
            `Evidence ${item.id}`;

          const description = item.evidence_type ||
            item.source_tool ||
            "Evidence record";

          return `<option value="${esc(item.id)}">${esc(label)} — ${esc(description)} (ID: ${esc(item.id)})</option>`;
        }).join("");

      registryStatus(
        validEvidence.length
          ? "Select exported Windows Registry evidence or a directory containing Registry hives. Evidence type is not automatically verified."
          : "No evidence records are available. Import evidence before running Registry analysis."
      );
    } catch (error) {
      select.innerHTML = '<option value="">Unable to load evidence</option>';
      registryStatus(error.message);
    } finally {
      select.disabled = false;
      registryUpdateButton();
    }
  }

  async function registryAnalyze() {
    const evidenceId = registryEvidenceId;
    const runRecmd = $("#registry-run-recmd").checked;
    const runSbecmd = $("#registry-run-sbecmd").checked;

    if (!evidenceId || registryAnalysisInProgress) return;

    if (!runRecmd && !runSbecmd) {
      registryStatus("Select at least one Registry analysis tool.");
      return;
    }

    registryAnalysisInProgress = true;
    $("#registry-evidence").disabled = true;
    $("#registry-run-recmd").disabled = true;
    $("#registry-run-sbecmd").disabled = true;
    registryUpdateButton();

    registryStatus("Registry analysis is running. This may take several minutes.");

    try {
      const result = await registryFetchJson(
        `/api/registry/evidence/${encodeURIComponent(evidenceId)}/analyze`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            run_recmd: runRecmd,
            run_sbecmd: runSbecmd,
            batch_file: "DFIRBatch.reb",
            timeout_seconds: 300
          })
        }
      );

      const sourceTools = Array.isArray(result.source_tools)
        ? result.source_tools.join(", ")
        : "None";

      $("#ralerts").textContent =
        `Analysis completed. Run ID: ${result.run_id || "Not supplied"}. ` +
        `Tools: ${sourceTools}. ` +
        `Imported artifacts: ${result.imported_artifacts ?? 0}. ` +
        `Rows skipped: ${result.rows_skipped ?? 0}.`;

      registryStatus("Analysis completed. Refreshing imported artifacts...");

      const artifactsRefreshed = await registryLoadArtifacts();

      if (artifactsRefreshed) {
        registryStatus("Analysis and artifact refresh completed successfully.");
        toast("Registry analysis completed.");
      } else {
        registryStatus(
          "Analysis completed, but refreshing artifacts failed. Check the error and reload the artifacts."
        );
        toast("Analysis completed, but artifact refresh failed.");
      }
    } catch (error) {
      registryStatus(`Analysis failed: ${error.message}`);
      $("#ralerts").textContent =
        "Registry analysis did not complete successfully. Review the error above.";
    } finally {
      registryAnalysisInProgress = false;
      $("#registry-evidence").disabled = false;
      $("#registry-run-recmd").disabled = false;
      $("#registry-run-sbecmd").disabled = false;
      registryUpdateButton();
    }
  }
  let androidEvidenceId = null;
  let androidImports = [];
  let androidImportOffset = 0;
  let androidImportTotal = 0;
  const androidImportLimit = 50;
  let androidSelectedImport = null;
  let androidArtifacts = [];
  let androidOffset = 0;
  let androidTotal = 0;
  let androidSearchTimer = null;
  let androidImportRequestId = 0;
  let androidArtifactRequestId = 0;
  const androidLimit = 50;

  async function androidFetchJson(url, options = {}) {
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
        : data.detail?.message || "The Android request could not be completed.";
      throw new Error(detail);
    }

    return data;
  }

  function androidStatus(message) {
    $("#android-status").textContent = message;
  }

  function androidUpdateStats() {
    $("#astat-evidence").textContent = androidEvidenceId ?? "â€”";
    $("#astat-imports").textContent = androidImports.length;
    $("#astat-records").textContent =
      androidSelectedImport ? androidSelectedImport.record_count : "â€”";

    const hash = androidSelectedImport?.source_sha256 || "";
    $("#astat-hash").textContent = hash ? hash.slice(0, 12) + "â€¦" : "â€”";
    $("#astat-hash").title = hash;
  }

  function androidRenderImports() {
    const container = $("#aalerts");
    const pagination = $("#android-import-pagination");

    if (!androidImports.length) {
      container.innerHTML =
        '<p class="sub">No Android CSV imports exist for this evidence record yet.</p>';
    } else {
      container.innerHTML = androidImports.map(item => `
        <div class="row">
          <div class="t">
            <b>${esc(item.source_filename)}</b>
            <small>${esc(item.record_count)} records ? ${esc(item.imported_at || "Date unavailable")}</small>
          </div>
          <button class="btn" type="button" data-android-import="${esc(item.id)}">
            ${androidSelectedImport?.id === item.id ? "Selected" : "View"}
          </button>
        </div>
      `).join("");

      container.querySelectorAll("[data-android-import]").forEach(button => {
        button.addEventListener("click", async () => {
          const selected = androidImports.find(
            item => String(item.id) === button.dataset.androidImport
          );

          if (!selected) return;

          androidSelectedImport = selected;
          androidUpdateStats();
          androidRenderImports();

          try {
            await androidLoadArtifacts(false);
          } catch (error) {
            androidStatus(error.message);
          }
        });
      });
    }

    if (!pagination) return;

    const start = androidImportTotal ? androidImportOffset + 1 : 0;
    const end = androidImportOffset + androidImports.length;

    pagination.innerHTML =
      `Showing ${start} to ${end} of ${androidImportTotal} imports.` +
      (androidImportOffset > 0
        ? ' <button class="btn" type="button" id="android-import-previous">Previous</button>'
        : "") +
      (androidImportOffset + androidImports.length < androidImportTotal
        ? ' <button class="btn" type="button" id="android-import-next">Next</button>'
        : "");

    const previous = $("#android-import-previous");
    const next = $("#android-import-next");

    if (previous) {
      previous.addEventListener("click", async () => {
        androidImportOffset = Math.max(
          0,
          androidImportOffset - androidImportLimit
        );

        try {
          await androidLoadImports();
        } catch (error) {
          androidStatus(error.message);
        }
      });
    }

    if (next) {
      next.addEventListener("click", async () => {
        androidImportOffset += androidImportLimit;

        try {
          await androidLoadImports();
        } catch (error) {
          androidStatus(error.message);
        }
      });
    }
  }

  async function androidLoadArtifacts(append = false) {
    if (!androidEvidenceId || !androidSelectedImport) return;

    const evidenceId = androidEvidenceId;
    const importId = androidSelectedImport.id;
    const requestId = ++androidArtifactRequestId;

    if (!append) {
      androidOffset = 0;
      androidArtifacts = [];
    }

    const params = new URLSearchParams({
      evidence_id: String(evidenceId),
      limit: String(androidLimit),
      offset: String(androidOffset)
    });

    const search = $("#asearch").value.trim();
    const artifactType = $("#afilter").value;

    if (search) params.set("search", search);
    if (artifactType) params.set("artifact_type", artifactType);

    let data;

    try {
      data = await androidFetchJson(
        `/api/android/imports/${importId}/artifacts?${params}`
      );
    } catch (error) {
      if (
        requestId !== androidArtifactRequestId ||
        evidenceId !== androidEvidenceId ||
        String(androidSelectedImport?.id) !== String(importId)
      ) {
        return;
      }

      throw error;
    }

    if (
      requestId !== androidArtifactRequestId ||
      evidenceId !== androidEvidenceId ||
      String(androidSelectedImport?.id) !== String(importId)
    ) {
      return;
    }

    androidTotal = data.total;
    androidArtifacts = append
      ? androidArtifacts.concat(data.results)
      : data.results;

    const isMessageRecord = item => {
      const raw = item.raw_data || {};
      const sourceName = String(raw["Source Name"] ?? "").trim().toLowerCase();
      const messageType = String(raw["Message Type"] ?? "").trim().toLowerCase();

      return sourceName === "mmssms.db" &&
        ["android message", "sms messages", "mms messages"].includes(messageType);
    };

    if (
      androidArtifacts.length > 0 &&
      androidArtifacts.every(isMessageRecord)
    ) {
      const messageHtml = androidArtifacts.map(item => {
        const raw = item.raw_data || {};
        const direction = String(raw["Direction"] ?? "").trim();
        const outgoing = direction.toLowerCase() === "outgoing";
        const timestamp = raw["Date/Time"] || "Unknown date/time";
        const sender = raw["From Phone Number"] || "Unknown";
        const recipient = raw["To Phone Number"] || "Unknown";
        const messageText = raw["Text"] || "(No message text)";

        const forensicFields = Object.entries(raw)
          .filter(([key]) => key !== "Text")
          .map(([key, value]) => `
            <div class="android-forensic-field">
              <dt>${esc(key)}</dt>
              <dd>${esc(value)}</dd>
            </div>
          `)
          .join("");

        return `
          <article class="m ${outgoing ? "me" : "ai"} android-message">
            <div class="android-message-heading">
              <small>${esc(direction || "Unknown direction")}</small>
              <small>${esc(timestamp)}</small>
            </div>

            <div class="android-message-text">${esc(messageText)}</div>

            <div class="android-message-endpoints">
              ${outgoing ? "To" : "From"}: ${esc(outgoing ? recipient : sender)}
            </div>

            <details class="android-message-details">
              <summary>Forensic details · CSV row ${esc(item.source_row_number)}</summary>
              <dl>${forensicFields}</dl>
            </details>
          </article>
        `;
      }).join("");

      $("#atable").innerHTML = `
        <div class="msgs android-msgs" aria-label="Android messages">
          ${messageHtml}
        </div>
      `;
    } else {
      const rows = androidArtifacts.map(item => [
        item.source_row_number,
        item.artifact_type,
        JSON.stringify(item.raw_data, null, 2)
      ]);

      table(
        $("#atable"),
        ["CSV row", "Artifact type", "Original CSV fields (JSON)"],
        rows
      );
    }

    const shown = androidArtifacts.length;

    $("#android-pagination").innerHTML =
      `Showing ${shown ? 1 : 0}â€“${shown} of ${androidTotal} records.` +
      (shown < androidTotal
        ? ' <button class="btn" type="button" id="android-load-more">Load more</button>'
        : "");

    const moreButton = $("#android-load-more");

    if (moreButton) {
      moreButton.addEventListener("click", async () => {
        androidOffset = androidArtifacts.length;

        try {
          moreButton.disabled = true;
          moreButton.textContent = "Loading...";
          await androidLoadArtifacts(true);
        } catch (error) {
          androidStatus(error.message);
        }
      });
    }

    $("#android-source").textContent =
      `${androidSelectedImport.source_filename} Â· SHA-256: ${androidSelectedImport.source_sha256}`;

    androidStatus(`Loaded ${shown} of ${androidTotal} Android records.`);
  }

  async function androidLoadImports(resetOffset = false) {
    if (!androidEvidenceId) return;

    // Invalidate artifact requests belonging to the previously selected import.
    androidArtifactRequestId += 1;

    if (resetOffset) {
      androidImportOffset = 0;
    }

    const evidenceId = androidEvidenceId;
    const requestId = ++androidImportRequestId;

    const params = new URLSearchParams({
      evidence_id: String(evidenceId),
      limit: String(androidImportLimit),
      offset: String(androidImportOffset)
    });

    let data;

    try {
      data = await androidFetchJson(
        `/api/android/imports?${params}`
      );
    } catch (error) {
      if (
        requestId !== androidImportRequestId ||
        evidenceId !== androidEvidenceId
      ) {
        return;
      }

      throw error;
    }

    if (
      requestId !== androidImportRequestId ||
      evidenceId !== androidEvidenceId
    ) {
      return;
    }

    androidImports = Array.isArray(data.results) ? data.results : [];
    androidImportTotal = Number(data.total) || 0;
    androidSelectedImport = androidImports[0] || null;

    androidUpdateStats();
    androidRenderImports();

    if (androidSelectedImport) {
      await androidLoadArtifacts(false);
    } else {
      androidArtifacts = [];
      androidTotal = 0;
      table($("#atable"), ["CSV row", "Artifact type", "Original CSV fields (JSON)"], []);
      $("#android-source").textContent = "No Android imports for this evidence record.";
      $("#android-pagination").textContent = "";
      androidStatus("No Android imports exist for this evidence record yet.");
    }
  }

  async function androidLoadEvidence() {
    androidStatus("Loading evidence records...");

    try {
      const data = await androidFetchJson("/api/evidence/");
      const records = Array.isArray(data) ? data : (data.results || []);

      const selector = $("#android-evidence");

      selector.innerHTML = '<option value="">Select evidence...</option>' +
        records.map(item => `
          <option value="${esc(item.id)}">
            ${esc(item.evidence_name || item.file_name || "Evidence")} Â· ID ${esc(item.id)}
          </option>
        `).join("");

      if (!records.length) {
        androidStatus("No evidence records are available. Create an evidence record first.");
        return;
      }

      selector.value = "";
      androidEvidenceId = null;

      androidImports = [];
      androidSelectedImport = null;
      androidArtifacts = [];
      androidTotal = 0;

      androidUpdateStats();
      androidRenderImports();
      table($("#atable"), ["CSV row", "Artifact type", "Original CSV fields (JSON)"], []);
      $("#android-source").textContent = "Select an evidence record to view Android imports.";
      $("#android-pagination").textContent = "";

      androidStatus("Evidence records loaded. Select an evidence record to continue.");
    } catch (error) {
      androidStatus(error.message);
    }
  }

  $("#android-evidence").addEventListener("change", async event => {
    androidImportRequestId += 1;
    androidArtifactRequestId += 1;
    androidImportOffset = 0;
    androidImportTotal = 0;
    androidEvidenceId = event.target.value ? Number(event.target.value) : null;
    androidSelectedImport = null;
    androidImports = [];
    androidArtifacts = [];

    androidUpdateStats();
    androidRenderImports();
    table($("#atable"), ["CSV row", "Artifact type", "Original CSV fields (JSON)"], []);
    $("#android-source").textContent = "Loading selected evidence...";
    $("#android-pagination").textContent = "";

    if (!androidEvidenceId) return;

    try {
      await androidLoadImports();
    } catch (error) {
      androidStatus(error.message);
    }
  });

  function androidSetMode(mode) {
    const isNew = mode === "new";

    $("#android-existing-panel").hidden = isNew;
    $("#android-upload-panel").hidden = !isNew;

    if (isNew) {
      androidImportRequestId += 1;
      androidArtifactRequestId += 1;
      androidEvidenceId = null;
      androidSelectedImport = null;
      androidImports = [];
      androidArtifacts = [];
      androidImportTotal = 0;
      androidTotal = 0;

      androidUpdateStats();
      androidRenderImports();
      table($("#atable"), ["CSV row", "Artifact type", "Original CSV fields (JSON)"], []);
      $("#android-source").textContent = "Upload a new Autopsy CSV to create an evidence record.";
      $("#android-pagination").textContent = "";
      androidStatus("Choose an Autopsy Android CSV to create a new evidence record.");
    } else {
      androidStatus("Select an existing evidence record to view its Android imports.");
    }
  }

  $("#android-mode-existing").addEventListener("change", () => {
    if ($("#android-mode-existing").checked) {
      androidSetMode("existing");
    }
  });

  $("#android-mode-new").addEventListener("change", () => {
    if ($("#android-mode-new").checked) {
      androidSetMode("new");
    }
  });

  $("#androidform").addEventListener("submit", async event => {
    event.preventDefault();

    if (!$("#android-mode-new").checked) {
      androidStatus("Select Upload a new CSV to import a new Autopsy export.");
      return;
    }

    const file = $("#androidcsv").files[0];

    if (!file) {
      androidStatus("Choose an Autopsy CSV file first.");
      return;
    }

    const formData = new FormData();
    formData.append("csv_file", file);

    const button = $("#android-import-btn");
    button.disabled = true;
    button.textContent = "Importing...";
    androidStatus("Uploading CSV and creating its evidence record...");

    try {
      const result = await androidFetchJson("/api/android/import", {
        method: "POST",
        body: formData
      });

      if (!result.evidence_id) {
        throw new Error("Import succeeded but the response did not include an evidence ID.");
      }

      $("#androidcsv").value = "";

      // Return to existing-evidence mode and select the newly created record.
      $("#android-mode-existing").checked = true;
      androidSetMode("existing");

      await androidLoadEvidence();

      const selector = $("#android-evidence");
      selector.value = String(result.evidence_id);

      if (selector.value !== String(result.evidence_id)) {
        throw new Error("The new evidence record was created but could not be selected.");
      }

      selector.dispatchEvent(new Event("change", { bubbles: true }));

      androidStatus(
        `Imported ${result.record_count} records from ${result.source_filename}.`
      );
    } catch (error) {
      androidStatus(error.message);
    } finally {
      button.disabled = false;
      button.textContent = "Import CSV";
    }
  });
  $("#asearch").addEventListener("input", () => {
    if (!androidSelectedImport) return;

    clearTimeout(androidSearchTimer);
    androidSearchTimer = setTimeout(() => {
      androidLoadArtifacts(false).catch(error => androidStatus(error.message));
    }, 300);
  });

  $("#afilter").addEventListener("change", () => {
    if (androidSelectedImport) {
      androidLoadArtifacts(false).catch(error => androidStatus(error.message));
    }
  });

  const drawFs = () =>
    table(
      $("#ftable"),
      ["Time (UTC)", "MACB", "File path", "Size", "File system"],
      filtered(macb, $("#fsearch").value, $("#ffilter").value, 1)
    );

  $("#rsearch").addEventListener("input", registryDrawArtifacts);
  $("#rfilter").addEventListener("change", registryDrawArtifacts);

  $("#registry-evidence").addEventListener("change", async () => {
    const selectedId = Number($("#registry-evidence").value);

    registryEvidenceId =
      Number.isSafeInteger(selectedId) && selectedId > 0
        ? selectedId
        : null;

    registryArtifacts = [];
    registryRequestId++;

    registryUpdateHiveFilter();
    registryUpdateStats();
    registryDrawArtifacts();
    registryUpdateButton();

    if (!registryEvidenceId) {
      $("#registry-source").textContent =
        "Select evidence to view Registry artifacts.";
      $("#ralerts").textContent =
        "No Registry analysis has been loaded.";
      registryStatus("Select an evidence record.");
      return;
    }

    $("#ralerts").textContent =
      "Loading Registry artifacts for the selected evidence record.";

    await registryLoadArtifacts();
  });

  $("#registry-run-recmd").addEventListener("change", registryUpdateButton);
  $("#registry-run-sbecmd").addEventListener("change", registryUpdateButton);
  $("#registry-analyze").addEventListener("click", registryAnalyze);

  ["fsearch", "ffilter"].forEach(id =>
    $("#" + id).addEventListener("input", drawFs)
  );

  registryLoadEvidence();
  drawFs();
  androidLoadEvidence();

  /* ---------- AI chat (simulated) ---------- */

  const answers = [
    [
      /link|correlate|android.*registry|apk.*registry/i,
      "I've correlated the case evidence. The sideloaded APK <b>com.sys.updater</b> was installed at 04:10:02 and read 312 contacts at 04:14:05. A USB device then appeared in the registry at 04:15:10, followed by a Run key for <b>update.exe</b> at 04:19:44.",
      ["android_extract.tar:pkg-884", "NTUSER.DAT:Run", "SYSTEM:USBSTOR"]
    ],
    [
      /\bexe\b|executable|files?\b|ntfs/i,
      "<b>/Windows/Temp/update.exe</b> (1.2 MB) had its metadata changed at 04:19:44 on the NTFS image, the same minute the Run key was added.",
      ["ntfs_partition.dd:MFT-3381"]
    ],
    [
      /android|apk|sms|contact|phone/i,
      "The Android extraction shows <b>com.sys.updater</b> was sideloaded from an unknown source, then read 312 contacts and sent an SMS to an unrecognised number.",
      ["android_extract.tar:pkg-884", "android_extract.tar:contacts.db"]
    ],
    [
      /registry|run key|persist|usb|service/i,
      "NTUSER.DAT has a new Run entry for <b>update.exe</b> (04:19:44). The SYSTEM hive adds a matching service, <b>WinUpd</b>, and shows a USB storage device connected at 04:15:10.",
      ["NTUSER.DAT:Run", "SYSTEM:Services-WinUpd", "SYSTEM:USBSTOR"]
    ],
    [
      /summary|summar|timeline|what happened/i,
      "Sequence of events (UTC): APK sideloaded 04:10 Ã¢â€ â€™ USB connected 04:15 Ã¢â€ â€™ Run key and executable change 04:19 Ã¢â€ â€™ NTFS metadata change 04:21. All findings need analyst validation before release.",
      ["android_extract.tar:pkg-884", "NTUSER.DAT:Run", "ntfs_partition.dd:MFT-3381"]
    ]
  ];

  const fallback = [
    "I couldn't find a strong match in the indexed evidence. Try asking about the Android app, registry persistence or file changes.",
    []
  ];

  function say(who, html, srcs = []) {
    const m = document.createElement("div");
    m.className = "m " + who;

    m.innerHTML =
      `<small>${who === "ai" ? "DARKTRACE AI Ã‚Â· demo response" : "Analyst"}</small>` +
      html +
      srcs.map((s, i) =>
        `<button class="src" data-s="${esc(s.split(":")[0])}">[${i + 1}] ${esc(s)}</button>`
      ).join("");

    $("#msgs").append(m);
    $("#msgs").scrollTop = 1e6;
  }

  function ask(q) {
    say("me", esc(q));

    const hit = answers.find(a => a[0].test(q)) || [0, ...fallback];
    const p = cur();

    setTimeout(() =>
      say(
        "ai",
        hit[1] +
          (p.instr
            ? `<em class="note">Project instructions applied Ã‚Â· scoped to ${esc(P.activeCase || p.name)}</em>`
            : ""),
        hit[2]
      ),
      600
    );

    p.chats.push({ q, a: hit[1], s: hit[2], c: P.activeCase });
    touch(p);
    renderProjects();
    renderNav();
  }

  $("#askform").onsubmit = e => {
    e.preventDefault();

    const q = $("#ask").value.trim();

    if (q) {
      ask(q);
      $("#ask").value = "";
    }
  };

  $("#suggest").innerHTML = [
    "Link the Android APK to registry persistence",
    "Which files changed after the USB was connected?",
    "Summarize the timeline"
  ].map(s => `<button type="button">${s}</button>`).join("");

  $("#suggest").onclick = e => {
    if (e.target.tagName === "BUTTON") ask(e.target.textContent);
  };

  $("#msgs").onclick = e => {
    const n = e.target.dataset.s;
    if (!n) return;

    $$("#evdrawer .row").forEach(r =>
      r.classList.toggle("hot", r.dataset.ev === n)
    );
  };

  $("#topk").oninput = e =>
    $("#kv").textContent = e.target.value;

  $("#sendaia").onclick = () => {
    location.hash = "ai";
    setTimeout(() => ask("Which Android artifacts look suspicious?"), 150);
  };


  /* ---------- reports ---------- */

  const sec = () =>
    Object.fromEntries(
      $$("#v-reports fieldset input").map(i => [i.dataset.s, i.checked])
    );

  function paper() {
    const s = sec();
    const t = esc($("#rtitle").value || "Incident Report");
    const aud = esc($("#raud").value);

    return `<img src="assets/logo.png" alt="Darktrace">
      <small>CONFIDENTIAL Ã‚Â· ${aud}</small>
      <h2>${t}</h2>
      <p>Project ${esc(cur().name)} Ã‚Â· Case ${esc($("#case").value)} Ã‚Â· Draft</p>
      <hr>` +
      (s.summary
        ? `<h5>Executive summary</h5>
           <p>The investigation identified a suspicious sideloaded Android application and Windows registry persistence pointing to the same executable name. Findings require analyst validation before final release.</p>`
        : "") +
      (s.findings
        ? `<h5>Key findings</h5>
           <ul>
             ${[
               "Sideloaded Android app com.sys.updater read contacts and sent an SMS",
               "Run-key and service persistence pointing to update.exe",
               "Modified executable in the NTFS filesystem image"
             ].map(x => `<li>${x}</li>`).join("")}
           </ul>
           <p class="ref">Evidence references: android_extract.tar:pkg-884 Ã‚Â· NTUSER.DAT:Run Ã‚Â· ntfs_partition.dd:MFT-3381</p>`
        : "") +
      (s.timeline
        ? `<h5>Unified UTC timeline</h5>
           <ul>${timeline.map(x => `<li>${x[0]} Ã¢â‚¬â€œ ${esc(x[1])}</li>`).join("")}</ul>`
        : "") +
      (s.custody
        ? `<h5>Chain of custody</h5>
           <ul>${custody.map(x => `<li>${x[0]} ${x[1]} ${x[2]}</li>`).join("")}</ul>`
        : "");
  }

  const drawPaper = () => $("#paper").innerHTML = paper();

  $$("#v-reports input, #v-reports select").forEach(el =>
    el.addEventListener("input", drawPaper)
  );

  $("#gen").onclick = () => {
    drawPaper();
    $("#genmsg").textContent =
      "Draft generated " + new Date().toUTCString().slice(17, 25) + " UTC";
    toast("Draft report generated");
  };

  drawPaper();

  const doc = () =>
    `<!doctype html><meta charset="utf-8"><title>${esc($("#rtitle").value)}</title><body style="font-family:sans-serif;max-width:760px;margin:40px auto">${paper().replace("assets/logo.png", "")}`;

  $("#xhtml").onclick = () => {
    download("darktrace-report.html", doc(), "text/html");
    toast("HTML report exported");
  };

  $("#xpdf").onclick = () => {
    location.hash = "reports";
    setTimeout(() => print(), 100);
  };

  $("#xjson").onclick = () => {
    download(
      "findings.json",
      JSON.stringify({
        case: $("#case").value,
        findings,
        timeline,
        evidence: evidence.map(e => e.name)
      }, null, 2),
      "application/json"
    );
  };

  /* ---------- FTK CSV import, hash analysis and file triage ---------- */

  const ftkForm = $("#ftkform");
  const FTK_PAGE_SIZE = 50;

  let ftkEvidenceSummary = null;
  let ftkArtifactTotal = 0;
  let ftkTriageSummary = null;
  let ftkTriageRows = [];
  let ftkTriageOffset = 0;
  let ftkTriageTotal = 0;
  let ftkSelectedArtifacts = new Map();

  let ftkFilters = {
    category: "",
    extension_status: "",
    recommendation: "",
    search: ""
  };

  function ftkQueryString() {
    const params = new URLSearchParams();

    params.set("limit", String(FTK_PAGE_SIZE));
    params.set("offset", String(ftkTriageOffset));

    if (ftkFilters.category) {
      params.set("category", ftkFilters.category);
    }

    if (ftkFilters.extension_status) {
      params.set("extension_status", ftkFilters.extension_status);
    }

    if (ftkFilters.recommendation) {
      params.set("recommendation", ftkFilters.recommendation);
    }

    if (ftkFilters.search.trim()) {
      params.set("search", ftkFilters.search.trim());
    }

    return params.toString();
  }

  async function ftkFetchJson(url) {
    const response = await fetch(url);

    let data;

    try {
      data = await response.json();
    } catch {
      throw new Error("The backend returned an invalid response.");
    }

    if (!response.ok) {
      const detail = typeof data.detail === "string"
        ? data.detail
        : data.detail?.message || "The FTK request could not be completed.";

      throw new Error(detail);
    }

    return data;
  }

  function ftkCountEntries(counts) {
    if (!counts || typeof counts !== "object") return [];

    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1]);
  }

  function ftkSummaryCards(title, counts) {
    const entries = ftkCountEntries(counts);

    if (!entries.length) {
      return `<p class="sub">No ${esc(title.toLowerCase())} data available.</p>`;
    }

    return `
      <div class="stats">
        ${entries.map(([name, count]) => `
          <div class="card">
            <span>${esc(name.replaceAll("_", " "))}</span>
            <strong>${esc(count)}</strong>
          </div>
        `).join("")}
      </div>
    `;
  }

  function ftkOptions(counts, selected, placeholder) {
    const entries = ftkCountEntries(counts);

    return `
      <option value="">${esc(placeholder)}</option>
      ${entries.map(([name, count]) => `
        <option value="${esc(name)}" ${name === selected ? "selected" : ""}>
          ${esc(name.replaceAll("_", " "))} (${esc(count)})
        </option>
      `).join("")}
    `;
  }

  function ftkRenderTriageSummary() {
    const summary = ftkTriageSummary;

    if (!summary) return "";

    return `
      <h4>File triage overview</h4>
      <p class="sub">
        Extension-based classification of imported FTK records.
        This is metadata triage, not malware detection.
      </p>

      <div class="stats">
        <div class="card">
          <span>Total records</span>
          <strong>${esc(summary.total_artifacts ?? ftkArtifactTotal)}</strong>
        </div>
        <div class="card">
          <span>Known extensions</span>
          <strong>${esc(summary.extension_status_counts?.known ?? 0)}</strong>
        </div>
        <div class="card">
          <span>Unknown extensions</span>
          <strong>${esc(summary.extension_status_counts?.unknown ?? 0)}</strong>
        </div>
        <div class="card">
          <span>No extension</span>
          <strong>${esc(summary.extension_status_counts?.no_extension ?? 0)}</strong>
        </div>
      </div>

      <h4>File categories</h4>
      ${ftkSummaryCards("File categories", summary.category_counts)}

      <h4>Export review priority</h4>
      ${ftkSummaryCards("Recommendations", summary.recommendation_counts)}

      <h4>Extension status</h4>
      ${ftkSummaryCards("Extension status", summary.extension_status_counts)}
    `;
  }

  function ftkRenderResults() {
    if (!ftkEvidenceSummary) return;

    const evidence = ftkEvidenceSummary;
    const currentPage = Math.floor(ftkTriageOffset / FTK_PAGE_SIZE) + 1;
    const totalPages = Math.max(
      1,
      Math.ceil(ftkTriageTotal / FTK_PAGE_SIZE)
    );

    const selectedCount = ftkSelectedArtifacts.size;

    const rows = ftkTriageRows.length
      ? ftkTriageRows.map(artifact => {
          const selected = ftkSelectedArtifacts.has(artifact.id);

          const extensionLabel = artifact.extension
            ? "." + artifact.extension
            : "No extension";

          const statusLabel = artifact.extension_status === "known"
            ? "Known"
            : artifact.extension_status === "unknown"
              ? "Unknown extension"
              : "No extension";

          const alternatives = Array.isArray(artifact.alternative_categories)
            && artifact.alternative_categories.length
            ? `<small>Alternative: ${esc(artifact.alternative_categories.join(", "))}</small>`
            : "";

          return `
            <tr>
              <td>
                <input
                  type="checkbox"
                  class="ftk-select-artifact"
                  data-artifact-id="${esc(artifact.id)}"
                  ${selected ? "checked" : ""}
                  aria-label="Select ${esc(artifact.filename)}"
                />
              </td>
              <td>
                <b>${esc(artifact.filename)}</b>
                <small>CSV row ${esc(artifact.source_row_number)}</small>
              </td>
              <td>
                ${esc(extensionLabel)}
                <small>${esc(statusLabel)}</small>
              </td>
              <td>
                ${esc(artifact.category || "Unclassified")}
                ${alternatives}
              </td>
              <td>
                <span class="tg ${
                  artifact.recommendation === "High"
                    ? "hi"
                    : artifact.recommendation === "Review"
                      ? "md"
                      : "ok"
                }">${esc(artifact.recommendation || "Review")}</span>
                <small>${esc(artifact.recommendation_reason || "")}</small>
              </td>
              <td><code class="ftk-hash">${esc(artifact.md5)}</code></td>
              <td><code class="ftk-hash">${esc(artifact.sha1)}</code></td>
              <td class="ftk-path">${esc(artifact.file_path)}</td>
            </tr>
          `;
        }).join("")
      : `<tr><td colspan="8">No artifacts match the selected filters.</td></tr>`;

    $("#ftkresult").innerHTML = `
      <div class="row">
        <div class="t">
          <b>${esc(evidence.evidence_name)}</b>
          <small>Evidence ID: ${esc(evidence.id)}</small>
        </div>
        <span class="tg ok">IMPORTED</span>
      </div>

      <p>Source: ${esc(evidence.source_tool)}</p>
      <p>CSV file: ${esc(evidence.file_name)}</p>
      <p>Artifacts imported: <b>${esc(ftkArtifactTotal)}</b></p>

      <h4>Uploaded CSV integrity</h4>
      <p class="sub">
        SHA-256 calculated from the uploaded CSV file itself:
      </p>
      <code class="ftk-hash">${esc(evidence.file_hash || "Not available")}</code>

      ${ftkRenderTriageSummary()}

      <h4>File triage and recorded hashes</h4>
      <p class="sub">
        Select files for export from FTK Imager. The file paths below are
        the original paths recorded in the FTK CSV.
      </p>

      <div class="filters">
        <input
          type="search"
          id="ftktriagesearch"
          placeholder="Search filename, path or hash..."
          value="${esc(ftkFilters.search)}"
        />

        <select id="ftktriagecategory">
          ${ftkOptions(
            ftkTriageSummary?.category_counts,
            ftkFilters.category,
            "All categories"
          )}
        </select>

        <select id="ftktriagestatus">
          ${ftkOptions(
            ftkTriageSummary?.extension_status_counts,
            ftkFilters.extension_status,
            "All extension statuses"
          )}
        </select>

        <select id="ftktriagerecommendation">
          ${ftkOptions(
            ftkTriageSummary?.recommendation_counts,
            ftkFilters.recommendation,
            "All recommendations"
          )}
        </select>
      </div>

      <div class="row">
        <span class="sub">
          Showing ${ftkTriageRows.length} of ${ftkTriageTotal} matching records.
        </span>
        <span class="sub">
          ${selectedCount} selected across pages.
        </span>
      </div>

      <div class="acts" style="margin: 10px 0;">
        <button type="button" class="btn ghost" id="ftkselectpage">
          Select current page
        </button>
        <button type="button" class="btn ghost" id="ftkdeselectpage">
          Deselect current page
        </button>
        <button type="button" class="btn" id="ftkexportselected" ${selectedCount === 0 ? "disabled" : ""}>
          Export selected paths (${selectedCount})
        </button>
        <button type="button" class="btn ghost" id="ftkclearselection" ${selectedCount === 0 ? "disabled" : ""}>
          Clear selection
        </button>
      </div>

      <div class="tw">
        <table>
          <thead>
            <tr>
              <th>Select</th>
              <th>Filename</th>
              <th>Extension</th>
              <th>Category</th>
              <th>Recommendation</th>
              <th>Recorded MD5</th>
              <th>Recorded SHA1</th>
              <th>Original FTK path</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>

      <div class="row ftk-pagination">
        <button
          type="button"
          class="btn ghost"
          id="ftkprevious"
          ${ftkTriageOffset === 0 ? "disabled" : ""}
        >
          Previous
        </button>

        <span class="sub">Page ${currentPage} of ${totalPages}</span>

        <button
          type="button"
          class="btn ghost"
          id="ftknext"
          ${ftkTriageOffset + ftkTriageRows.length >= ftkTriageTotal ? "disabled" : ""}
        >
          Next
        </button>
      </div>

      <div class="card" style="margin-top: 14px;">
        <h4>Important forensic limitations</h4>
        <p class="sub">
          MD5 and SHA1 values shown here are recorded values imported from
          the FTK CSV. DARKTRACE has not independently recalculated these
          hashes against the original files.
        </p>
        <p class="sub">
          File paths are metadata references from the forensic export.
          They are not automatically accessible files on this computer.
          Use FTK Imager to export selected files before analysing their
          actual contents with Magika.
        </p>
        <p class="sub">
          Recommendations prioritise files for analyst review. They do not
          establish that a file is malicious.
        </p>
      </div>
    `;

    $("#ftkprevious").onclick = () => {
      if (ftkTriageOffset >= FTK_PAGE_SIZE) {
        loadFtkTriage(ftkEvidenceSummary.id, ftkTriageOffset - FTK_PAGE_SIZE);
      }
    };

    $("#ftknext").onclick = () => {
      if (ftkTriageOffset + ftkTriageRows.length < ftkTriageTotal) {
        loadFtkTriage(ftkEvidenceSummary.id, ftkTriageOffset + FTK_PAGE_SIZE);
      }
    };

    $("#ftktriagesearch").onchange = e => {
      ftkFilters.search = e.target.value.trim();
      loadFtkTriage(ftkEvidenceSummary.id, 0);
    };

    $("#ftktriagesearch").onkeydown = e => {
      if (e.key === "Enter") {
        e.preventDefault();
        ftkFilters.search = e.target.value.trim();
        loadFtkTriage(ftkEvidenceSummary.id, 0);
      }
    };

    $("#ftktriagecategory").onchange = e => {
      ftkFilters.category = e.target.value;
      loadFtkTriage(ftkEvidenceSummary.id, 0);
    };

    $("#ftktriagestatus").onchange = e => {
      ftkFilters.extension_status = e.target.value;
      loadFtkTriage(ftkEvidenceSummary.id, 0);
    };

    $("#ftktriagerecommendation").onchange = e => {
      ftkFilters.recommendation = e.target.value;
      loadFtkTriage(ftkEvidenceSummary.id, 0);
    };

    $$(".ftk-select-artifact").forEach(input => {
      input.onchange = e => {
        const id = Number(e.target.dataset.artifactId);
        const artifact = ftkTriageRows.find(item => item.id === id);

        if (!artifact) return;

        if (e.target.checked) {
          ftkSelectedArtifacts.set(id, artifact);
        } else {
          ftkSelectedArtifacts.delete(id);
        }

        ftkRenderSelectionState();
      };
    });

    $("#ftkselectpage").onclick = () => {
      ftkTriageRows.forEach(artifact =>
        ftkSelectedArtifacts.set(artifact.id, artifact)
      );

      ftkRenderResults();
    };

    $("#ftkdeselectpage").onclick = () => {
      ftkTriageRows.forEach(artifact =>
        ftkSelectedArtifacts.delete(artifact.id)
      );

      ftkRenderResults();
    };

    $("#ftkclearselection").onclick = () => {
      ftkSelectedArtifacts.clear();
      ftkRenderResults();
      toast("Selection cleared");
    };

    $("#ftkexportselected").onclick = () => {
      ftkExportSelected();
    };
  }

  function ftkRenderSelectionState() {
    const count = ftkSelectedArtifacts.size;

    const selectedLabel = $("#ftkresult .row .sub:nth-child(2)");

    if (selectedLabel) {
      selectedLabel.textContent = `${count} selected across pages.`;
    }

    const exportButton = $("#ftkexportselected");
    const clearButton = $("#ftkclearselection");

    if (exportButton) {
      exportButton.disabled = count === 0;
      exportButton.textContent = `Export selected paths (${count})`;
    }

    if (clearButton) {
      clearButton.disabled = count === 0;
    }
  }

  function ftkCsvEscape(value) {
    const text = String(value ?? "");
    return `"${text.replace(/"/g, '""')}"`;
  }

  function ftkExportSelected() {
    const selected = [...ftkSelectedArtifacts.values()];

    if (!selected.length) {
      toast("Select at least one file first");
      return;
    }

    const header = [
      "Filename",
      "Original FTK Path",
      "Extension",
      "Category",
      "Recommendation",
      "Recorded MD5",
      "Recorded SHA1",
      "CSV Row Number"
    ];

    const lines = [
      header.map(ftkCsvEscape).join(","),
      ...selected.map(item => [
        item.filename,
        item.file_path,
        item.extension || "",
        item.category || "",
        item.recommendation || "",
        item.md5,
        item.sha1,
        item.source_row_number
      ].map(ftkCsvEscape).join(","))
    ];

    download(
      `darktrace_ftk_export_candidates_${ftkEvidenceSummary.id}.csv`,
      lines.join("\r\n"),
      "text/csv;charset=utf-8"
    );

    toast(`${selected.length} selected record(s) exported`);
  }

  async function loadFtkTriage(evidenceId, offset = 0) {
    ftkTriageOffset = offset;

    $("#ftkresult").innerHTML =
      '<p class="sub">Loading file triage results...</p>';

    try {
      const query = ftkQueryString();

      const data = await ftkFetchJson(
        `/api/ftk/evidence/${encodeURIComponent(evidenceId)}/triage?${query}`
      );

      if (!Array.isArray(data.results)) {
        throw new Error("The triage response did not contain a results list.");
      }

      ftkTriageRows = data.results;
      ftkTriageTotal = Number(data.total || 0);
      ftkTriageOffset = Number(data.offset || 0);

      ftkRenderResults();

    } catch (error) {
      $("#ftkresult").innerHTML = `
        <div class="row">
          <b>Could not load file triage</b>
          <span class="tg hi">ERROR</span>
        </div>
        <p class="sub">${esc(error.message)}</p>
      `;
    }
  }

  async function loadFtkTriageSummary(evidenceId) {
    const summary = await ftkFetchJson(
      `/api/ftk/evidence/${encodeURIComponent(evidenceId)}/triage/summary`
    );

    ftkTriageSummary = summary;
  }

  async function loadFtkResults(evidenceId) {
    try {
      await loadFtkTriageSummary(evidenceId);
      await loadFtkTriage(evidenceId, 0);
    } catch (error) {
      $("#ftkresult").innerHTML = `
        <div class="row">
          <b>Import completed, but triage could not be loaded</b>
          <span class="tg md">PARTIAL</span>
        </div>
        <p class="sub">${esc(error.message)}</p>
        <p class="sub">
          The imported evidence records remain in the database.
          You can retry by refreshing the page and importing only if needed
          after checking the existing evidence record.
        </p>
      `;
    }
  }

  ftkForm.addEventListener("submit", async event => {
    event.preventDefault();

    const status = $("#ftkstatus");
    const result = $("#ftkresult");
    const submitButton = ftkForm.querySelector('button[type="submit"]');

    const evidenceName = $("#ftkevidencename").value.trim();
    const description = $("#ftkdescription").value.trim();
    const csvFile = $("#ftkcsv").files[0];

    if (!evidenceName || !csvFile) {
      status.textContent = "Please provide an evidence name and CSV file.";
      return;
    }

    if (!csvFile.name.toLowerCase().endsWith(".csv")) {
      status.textContent = "Only CSV files are accepted.";
      return;
    }

    const formData = new FormData();

    formData.append("evidence_name", evidenceName);
    formData.append("description", description);
    formData.append("csv_file", csvFile);

    submitButton.disabled = true;
    status.textContent = "Uploading and processing FTK CSV...";
    result.textContent = "Import in progress...";

    ftkEvidenceSummary = null;
    ftkArtifactTotal = 0;
    ftkTriageSummary = null;
    ftkTriageRows = [];
    ftkTriageOffset = 0;
    ftkTriageTotal = 0;
    ftkSelectedArtifacts.clear();

    ftkFilters = {
      category: "",
      extension_status: "",
      recommendation: "",
      search: ""
    };

    try {
      const response = await fetch("/api/ftk/import", {
        method: "POST",
        body: formData
      });

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error("The backend returned an invalid response.");
      }

      if (!response.ok) {
        let error = data.detail || data;

        if (typeof error === "string") {
          try {
            const parsed = JSON.parse(error);

            if (parsed && typeof parsed === "object") {
              error = parsed;
            }
          } catch {
            // Keep the original error message.
          }
        }

        const message = typeof error === "string"
          ? error
          : error.message || "The FTK import could not be completed.";

        const errors = Array.isArray(error.errors)
          ? error.errors
          : [];

        status.textContent = `Import failed (HTTP ${response.status}).`;

        result.innerHTML = `
          <div class="row">
            <b>Import failed</b>
            <span class="tg hi">HTTP ${response.status}</span>
          </div>

          <p class="sub">${esc(message)}</p>

          ${
            errors.length
              ? `
                <h4>Validation errors</h4>
                ${errors.map(issue => `
                  <div class="card">
                    <div class="row">
                      <b>${esc(issue.field || "Unknown field")}</b>
                      <span class="tg hi">
                        Row ${esc(issue.row_number ?? "Unknown")}
                      </span>
                    </div>
                    <p class="sub">
                      ${esc(issue.message || "Validation failed.")}
                    </p>
                  </div>
                `).join("")}
              `
              : ""
          }
        `;

        return;
      }

      ftkEvidenceSummary = data.evidence;
      ftkArtifactTotal = data.imported_artifacts;

      status.textContent =
        "FTK CSV imported. Loading hash analysis and file triage...";

      toast("FTK CSV imported successfully");

      await loadFtkResults(data.evidence.id);

      if (ftkTriageSummary) {
        status.textContent =
          "Import, recorded hash review and file triage completed.";
      }

    } catch (error) {
      status.textContent = "FTK import or triage request failed.";

      result.innerHTML = `
        <div class="row">
          <b>Request failed</b>
          <span class="tg hi">ERROR</span>
        </div>
        <p class="sub">${esc(error.message || "Could not connect to the backend.")}</p>
      `;

    } finally {
      submitButton.disabled = false;
    }
  });

  /* ---------- Magika file type analysis ---------- */

  const magikaForm = $("#magikaform");

  function renderMagikaResults(results) {
    const resultContainer = $("#magikaresult");

    if (!results.length) {
      resultContainer.innerHTML =
        '<p class="sub">No analysis results were returned.</p>';
      return;
    }

    const successful = results.filter(item => item.status === "success");
    const mismatches = successful.filter(item => item.mismatch === true);
    const errors = results.filter(item => item.status !== "success");

    const resultCards = results.map(item => {
      if (item.status !== "success") {
        return `
          <div class="card" style="margin-top: 12px;">
            <div class="row">
              <div class="t">
                <b>${esc(item.filename || "Unknown file")}</b>
                <small>File analysis could not be completed.</small>
              </div>
              <span class="tg hi">ERROR</span>
            </div>
            <p class="sub">${esc(item.error || "Unknown analysis error.")}</p>
          </div>
        `;
      }

      const matches = item.extension_matches;

      const statusBadge = matches === true
        ? '<span class="tg ok">EXTENSION MATCH</span>'
        : matches === false
          ? '<span class="tg hi">EXTENSION MISMATCH</span>'
          : '<span class="tg md">UNCONFIRMED</span>';

      const actualExtension = item.actual_extension
        ? `.${esc(item.actual_extension)}`
        : "No extension";

      const validExtensions =
        Array.isArray(item.valid_extensions) && item.valid_extensions.length
          ? item.valid_extensions.map(ext => `.${esc(ext)}`).join(", ")
          : "Not specified";

      const confidence = typeof item.confidence === "number"
        ? `${(item.confidence * 100).toFixed(2)}%`
        : "Not available";

      return `
        <div class="card" style="margin-top: 12px;">
          <div class="row">
            <div class="t">
              <b>${esc(item.filename)}</b>
              <small>${esc(item.detected_label || "Unknown format")}</small>
            </div>
            ${statusBadge}
          </div>

          <h4>${esc(item.detected_type || "Unknown file type")}</h4>

          <dl class="kv">
            <dt>Detected MIME type</dt>
            <dd>${esc(item.mime_type || "Not available")}</dd>

            <dt>File group</dt>
            <dd>${esc(item.group || "Not available")}</dd>

            <dt>Actual extension</dt>
            <dd>${actualExtension}</dd>

            <dt>Valid extensions</dt>
            <dd>${validExtensions}</dd>

            <dt>Detection confidence</dt>
            <dd>${confidence}</dd>
          </dl>

          ${
            matches === false
              ? `
                <p class="sub">
                  <strong>Warning:</strong>
                  The file content does not match its filename extension.
                  Review this file as a potential extension spoofing case.
                </p>
              `
              : matches === true
                ? `
                  <p class="sub">
                    The detected file type is consistent with its filename extension.
                  </p>
                `
                : `
                  <p class="sub">
                    Extension compatibility could not be confirmed.
                    Manual review is recommended.
                  </p>
                `
          }
        </div>
      `;
    }).join("");

    resultContainer.innerHTML = `
      <div class="stats" style="margin-top: 16px;">
        <div class="card">
          <span>Files analysed</span>
          <strong>${results.length}</strong>
        </div>

        <div class="card">
          <span>Successful</span>
          <strong>${successful.length}</strong>
        </div>

        <div class="card">
          <span>Extension mismatches</span>
          <strong>${mismatches.length}</strong>
        </div>

        <div class="card">
          <span>Errors</span>
          <strong>${errors.length}</strong>
        </div>
      </div>

      <h4>Analysis results</h4>
      ${resultCards}
    `;
  }

  magikaForm.addEventListener("submit", async event => {
    event.preventDefault();

    const status = $("#magikastatus");
    const result = $("#magikaresult");
    const submitButton = magikaForm.querySelector('button[type="submit"]');
    const selectedFiles = $("#magikafiles").files;

    if (!selectedFiles.length) {
      status.textContent = "Please select at least one file.";
      return;
    }

    const formData = new FormData();

    for (const file of selectedFiles) {
      formData.append("files", file);
    }

    submitButton.disabled = true;

    status.textContent =
      `Analysing ${selectedFiles.length} file(s) with local Magika...`;

    result.innerHTML =
      '<p class="sub">Analysing file contents. Please wait...</p>';

    try {
      const response = await fetch("/api/magika/analyze", {
        method: "POST",
        body: formData
      });

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error("The backend returned an invalid response.");
      }

      if (!response.ok) {
        const detail = typeof data.detail === "string"
          ? data.detail
          : "Magika analysis request failed.";

        throw new Error(detail);
      }

      if (!Array.isArray(data.results)) {
        throw new Error("The backend response did not contain analysis results.");
      }

      renderMagikaResults(data.results);

      const mismatchCount = data.results.filter(
        item => item.status === "success" && item.mismatch === true
      ).length;

      const errorCount = data.results.filter(
        item => item.status !== "success"
      ).length;

      status.textContent =
        `Analysis completed: ${data.total_files} file(s), ` +
        `${mismatchCount} extension mismatch(es), ${errorCount} error(s).`;

      toast("Magika analysis completed");

    } catch (error) {
      status.textContent = "Magika analysis failed.";

      result.innerHTML = `
        <div class="row">
          <b>Analysis failed</b>
          <span class="tg hi">ERROR</span>
        </div>
        <p class="sub">${esc(error.message || "Could not connect to the backend.")}</p>
      `;

    } finally {
      submitButton.disabled = false;
    }
  });


  /* ---------- YARA rule management and scanning ---------- */

  const yaraStatus = $("#yarastatus");
  const yaraRulesContainer = $("#yararules");
  const yaraRuleForm = $("#yararuleform");
  const yaraRuleFile = $("#yararulefile");
  const yaraScanForm = $("#yarascanform");
  const yaraFiles = $("#yarafiles");
  const yaraScanStatus = $("#yarascanstatus");
  const yaraResult = $("#yararesult");

  async function yaraFetchJson(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(
        data.detail || `YARA request failed (${response.status}).`
      );
    }

    return data;
  }

  function yaraFormatBytes(bytes) {
    if (!Number.isFinite(Number(bytes))) return "Unknown size";
    const value = Number(bytes);

    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;

    return `${(value / (1024 * 1024)).toFixed(2)} MB`;
  }

  function renderYaraRules(rules) {
    const ruleCount = $("#yararulecount");
    const count = Array.isArray(rules) ? rules.length : 0;

    if (ruleCount) {
      ruleCount.textContent = count === 0
        ? "No detection rules loaded"
        : `${count} local detection rule(s) installed`;
    }

    if (!yaraRulesContainer) return;

    if (!Array.isArray(rules) || rules.length === 0) {
      yaraRulesContainer.innerHTML =
        '<p class="sub">No local YARA rules uploaded yet.</p>';
      return;
    }

    yaraRulesContainer.innerHTML = `
      <div class="tw">
        <table>
          <thead>
            <tr>
              <th>Rule file</th>
              <th>Size</th>
            </tr>
          </thead>
          <tbody>
            ${rules.map(rule => `
              <tr>
                <td>${esc(rule.filename)}</td>
                <td>${esc(yaraFormatBytes(rule.size_bytes))}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  async function refreshYaraRules() {
    const data = await yaraFetchJson("/api/yara/rules");
    renderYaraRules(data.rules);
    return data;
  }

  async function initialiseYara() {
    if (!yaraStatus) return;

    try {
      const [, rules] = await Promise.all([
        yaraFetchJson("/api/yara/health"),
        yaraFetchJson("/api/yara/rules")
      ]);

      yaraStatus.textContent = "Available";

      renderYaraRules(rules.rules);
    } catch (error) {
      yaraStatus.textContent = "Unavailable";

      const ruleCount = $("#yararulecount");
      if (ruleCount) {
        ruleCount.textContent = "Rule information unavailable";
      }

      if (yaraRulesContainer) {
        yaraRulesContainer.innerHTML =
          `<p class="sub">${esc(error.message)}</p>`;
      }
    }
  }

  if (yaraRuleForm) {
    yaraRuleForm.addEventListener("submit", async event => {
      event.preventDefault();

      const file = yaraRuleFile?.files?.[0];

      if (!file) {
        alert("Please select a YARA rule file.");
        return;
      }

      const formData = new FormData();
      formData.append("file", file);

      const submitButton = yaraRuleForm.querySelector('button[type="submit"]');
      if (submitButton) submitButton.disabled = true;

      try {
        const result = await yaraFetchJson("/api/yara/rules", {
          method: "POST",
          body: formData
        });

        if (yaraStatus) {
          yaraStatus.textContent =
            `Rule uploaded: ${result.filename}`;
        }

        yaraRuleForm.reset();
        await refreshYaraRules();
      } catch (error) {
        if (yaraStatus) {
          yaraStatus.textContent = `Rule upload failed: ${error.message}`;
        }
      } finally {
        if (submitButton) submitButton.disabled = false;
      }
    });
  }

  function renderYaraResults(data) {
    if (!yaraResult) return;

    if (!Array.isArray(data.results) || data.results.length === 0) {
      yaraResult.innerHTML =
        '<p class="sub">No scan results were returned.</p>';
      return;
    }

    yaraResult.innerHTML = `
      <div class="stats">
        <div class="stat">
          <span class="sub">Files scanned</span>
          <strong>${esc(data.total_files)}</strong>
        </div>
        <div class="stat">
          <span class="sub">Files with matches</span>
          <strong>${data.results.filter(item =>
            item.status === "success" && item.scan_result === "match"
          ).length}</strong>
        </div>
        <div class="stat">
          <span class="sub">Errors</span>
          <strong>${data.results.filter(item =>
            item.status === "error"
          ).length}</strong>
        </div>
      </div>

      ${data.results.map(item => {
        if (item.status !== "success") {
          return `
            <div class="card" style="margin-top:12px">
              <strong>${esc(item.filename)}</strong>
              <p class="sub">Error: ${esc(item.error || "Scan failed.")}</p>
            </div>
          `;
        }

        const matched = item.scan_result === "match";

        return `
          <div class="card" style="margin-top:12px">
            <h4>${esc(item.filename)}</h4>
            <p>
              <strong>${matched ? "Match detected" : "No match"}</strong>
              â€” ${esc(item.match_count)} matching rule(s)
            </p>

            ${Array.isArray(item.matches) && item.matches.length
              ? item.matches.map(match => `
                <div style="margin-top:12px">
                  <strong>Rule: ${esc(match.rule)}</strong>
                  <p class="sub">Namespace: ${esc(match.namespace)}</p>

                  ${match.tags?.length
                    ? `<p class="sub">Tags: ${esc(match.tags.join(", "))}</p>`
                    : ""}

                  ${match.metadata && Object.keys(match.metadata).length
                    ? `
                      <div style="margin-top:12px">
                        <strong>Rule Metadata</strong>
                        <div style="display:grid;gap:6px;margin-top:8px">
                          ${Object.entries(match.metadata).map(([key, value]) => `
                            <div style="display:flex;gap:8px;flex-wrap:wrap">
                              <span class="sub" style="min-width:100px;text-transform:capitalize">${esc(key.replace(/_/g, " "))}:</span>
                              <span>${esc(value)}</span>
                            </div>
                          `).join("")}
                        </div>
                      </div>
                    `
                    : ""}

                  ${Array.isArray(match.matched_strings) &&
                    match.matched_strings.length
                    ? `
                      <div class="tw">
                        <table>
                          <thead>
                            <tr>
                              <th>Identifier</th>
                              <th>Offset</th>
                              <th>Length</th>
                            </tr>
                          </thead>
                          <tbody>
                            ${match.matched_strings.map(stringMatch => `
                              <tr>
                                <td>${esc(stringMatch.identifier)}</td>
                                <td>${esc(stringMatch.offset)}</td>
                                <td>${esc(stringMatch.length)}</td>
                              </tr>
                            `).join("")}
                          </tbody>
                        </table>
                      </div>
                    `
                    : ""}
                </div>
              `).join("")
              : ""}

            <p class="sub">
              ${esc(item.interpretation ||
                "YARA matches are investigative indicators, not proof that a file is malicious.")}
            </p>
          </div>
        `;
      }).join("")}
    `;
  }

  if (yaraScanForm) {
    yaraScanForm.addEventListener("submit", async event => {
      event.preventDefault();

      const files = Array.from(yaraFiles?.files || []);

      if (files.length === 0) {
        alert("Please select at least one file to scan.");
        return;
      }

      const formData = new FormData();

      files.forEach(file => {
        formData.append("files", file);
      });

      const submitButton = yaraScanForm.querySelector('button[type="submit"]');
      if (submitButton) submitButton.disabled = true;

      if (yaraScanStatus) {
        yaraScanStatus.textContent =
          `Scanning ${files.length} file(s) with local YARA rules...`;
      }

      if (yaraResult) {
        yaraResult.innerHTML = "";
      }

      try {
        const data = await yaraFetchJson("/api/yara/scan", {
          method: "POST",
          body: formData
        });

        renderYaraResults(data);

        if (yaraScanStatus) {
          yaraScanStatus.textContent =
            `YARA scan completed. ${data.total_files} file(s) processed.`;
        }
      } catch (error) {
        if (yaraScanStatus) {
          yaraScanStatus.textContent =
            `YARA scan failed: ${error.message}`;
        }
      } finally {
        if (submitButton) submitButton.disabled = false;
      }
    });
  }

  initialiseYara();

/* ---------- evidence ingestion ---------- */

  async function sha(file) {
    const b = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());

    return [...new Uint8Array(b)]
      .map(x => x.toString(16).padStart(2, "0"))
      .join("");
  }

  async function ingest(files) {
    for (const f of files) {
      const h = f.size < 5e8 && crypto.subtle
        ? await sha(f)
        : "file too large to hash in browser";

      $("#ingested").insertAdjacentHTML(
        "afterbegin",
        `<div class="row">
          <span class="ic">${esc(f.name.split(".").pop().slice(0, 3).toUpperCase())}</span>
          <div class="t">
            <b>${esc(f.name)}</b>
            <small>${(f.size / 1024).toFixed(1)} KB Ã‚Â· SHA-256 ${esc(h.slice(0, 32))}Ã¢â‚¬Â¦</small>
          </div>
          <span class="tg ok">NEW</span>
        </div>`
      );

      custody.unshift([
        new Date().toISOString().slice(11, 19),
        "Ingested",
        f.name,
        "Analyst",
        "Hash recorded"
      ]);

      addFile(f.name);
    }

    table(
      $("#ctable"),
      ["Time (UTC)", "Action", "Evidence", "By", "Note"],
      custody
    );

    toast(files.length + " file(s) ingested locally");
  }

  const drop = $("#drop");

  $("#file").onchange = e => ingest(e.target.files);

  drop.ondragover = e => {
    e.preventDefault();
    drop.classList.add("over");
  };

  drop.ondragleave = () => drop.classList.remove("over");

  drop.ondrop = e => {
    e.preventDefault();
    drop.classList.remove("over");
    ingest(e.dataTransfer.files);
  };

  $("#ingested").innerHTML = evidence.map(evRow).join("");

  initMacb();
  renderAll();
  route();
}


