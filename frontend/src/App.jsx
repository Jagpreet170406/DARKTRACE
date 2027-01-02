
import { useEffect } from "react";
import { initApp } from "./app.js";

export default function App() {
  useEffect(() => {
    initApp();
  }, []);

  return (
    <>
      <div className="app">
        <aside className="side" id="side">
          <a className="brand" href="#dashboard" aria-label="Darktrace">
            <img src="assets/logo.png" alt="" />
            <span>ARKTRACE</span>
          </a>

          <p className="tag">Trace. Verify. Report.</p>

          <nav>
            <h6>Workspace</h6>
            <a href="#dashboard" data-v="dashboard"><i>â—§</i>Main dashboard</a>
            <a href="#ai" data-v="ai"><i>âœ¦</i>AI &amp; RAG<b>AI-01</b></a>
            <a href="#android" data-v="android"><i>â–£</i>Android Autopsy<b>AND-01</b></a>
            <a href="#registry" data-v="registry"><i>â–¤</i>Windows Registry<b>REG-01</b></a>
            <a href="#fs" data-v="fs"><i>â–¦</i>File system<b>FS-01</b></a>
            <a href="#reports" data-v="reports"><i>â</i>Reports<b>IR-01</b></a>
            <a href="#macb" data-v="macb"><i>MACB</i>Autopsy MACB<b>MACB-01</b></a>
            <a href="#ftk" data-v="ftk"><i>â–¨</i>FTK Imager<b>FTK-01</b></a>

            <div className="phead">
              <h6>Projects</h6>
              <button id="addproj" title="New project" aria-label="New project">+</button>
            </div>

            <div id="projnav"></div>
            <a href="#projects" data-v="projects"><i>â–¥</i>All projects</a>

            <h6>Case tools</h6>
            <a href="#ingest" data-v="ingest"><i>â‡ª</i>Evidence ingestion</a>
            <a href="#custody" data-v="custody"><i>â›“</i>Chain of custody</a>
          </nav>

          <div className="air">
            <strong>â— Air-gapped mode</strong>
            <span>Local inference. No external API. Ollama runtime simulated status.</span>
          </div>
        </aside>

        <main>
          <header className="top">
            <button className="menu" id="menu" aria-label="Toggle menu">â˜°</button>
            <div className="crumb">Workspace / <b id="crumb">Overview</b></div>
            <select id="proj" aria-label="Project"></select>
            <select id="case" aria-label="Case">
              <option>APT-2026-Incident</option>
              <option>INS-2026-Laptop</option>
            </select>
            <button className="btn ghost" id="newcase">+ New case</button>
            <button className="btn ghost" id="help" aria-label="Help">?</button>
          </header>

          {/* Dashboard */}
          <section className="view" id="v-dashboard">
            <div className="head">
              <div>
                <small>Case overview</small>
                <h1>Investigation dashboard</h1>
                <p>A consolidated view of evidence, detections and investigation progress.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="stats">
              <div className="card"><span>Evidence items</span><strong>04</strong><em>All hashes verified</em></div>
              <div className="card"><span>Events parsed</span><strong>412</strong><em>Across Android, Registry and filesystem evidence</em></div>
              <div className="card"><span>High severity</span><strong>03</strong><em>Requires analyst review</em></div>
              <div className="card"><span>AI vectors</span><strong>1,840</strong><em>Local ChromaDB index</em></div>
            </div>

            <div className="grid2">
              <div className="card"><h3>Priority findings</h3><p className="sub">Deterministic parser output Â· demo dataset</p><div id="findings"></div></div>
              <div className="card"><h3>Evidence register</h3><p className="sub">Files stored in local case workspace</p><div id="evlist"></div></div>
              <div className="card"><h3>Unified investigation timeline</h3><p className="sub">All timestamps normalized to UTC</p><ol className="tl" id="timeline"></ol></div>
              <div className="card">
                <h3>Investigation progress</h3>
                <p className="sub">Prototype status panel</p>
                <div className="bar"><span>Evidence ingestion</span><b>100%</b><i style={{ "--w": "100%" }}></i></div>
                <div className="bar"><span>Parsing &amp; extraction</span><b>100%</b><i style={{ "--w": "100%" }}></i></div>
                <div className="bar"><span>Analyst review</span><b>62%</b><i style={{ "--w": "62%" }}></i></div>
                <p className="ok">â— Local AI runtime ready</p>
                <p className="sub">Ollama Â· locally installed Qwen model Â· cloud disabled</p>
              </div>
            </div>
          </section>

          {/* AI & RAG */}
          <section className="view" id="v-ai">
            <div className="head">
              <div>
                <small>AI-01 Â· Local inference</small>
                <h1>Evidence interrogation</h1>
                <p>Ask natural-language questions across indexed case evidence. Responses cite source artifacts.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="grid2 ai">
              <div className="card chat">
                <div className="chathead">
                  <div>
                    <h3>âœ¦ DARKTRACE AI</h3>
                    <p className="sub">Local RAG assistant Â· Ollama + ChromaDB</p>
                  </div>
                  <span className="pill sm">Local model</span>
                </div>
                <p className="ctx" id="ctx"></p>
                <div className="msgs" id="msgs" aria-live="polite"></div>
                <form id="askform">
                  <input id="ask" placeholder="Ask about evidence in this caseâ€¦" autoComplete="off" />
                  <button className="btn">Ask AI</button>
                </form>
                <p className="sub">Prototype simulation: responses are sample content, not generated by a connected local model.</p>
                <div className="chips" id="suggest"></div>
              </div>

              <div className="card">
                <h3>Evidence drawer</h3>
                <p className="sub">Retrieved artifacts and indexed sources</p>
                <div id="evdrawer"></div>
              </div>
            </div>

            <div className="card ctl">
              <h3>Model &amp; retrieval controls</h3>
              <p className="sub">Controls shown for UI planning</p>
              <dl>
                <dt>Ollama status</dt><dd className="g">Active (demo)</dd>
                <dt>Model</dt><dd>Qwen (local model)</dd>
                <dt>Memory allocation</dt><dd>5.4 / 16 GB</dd>
                <dt>Internet</dt><dd className="g">Disabled</dd>
              </dl>
              <label>Retrieval top-k: <b id="kv">5</b><input type="range" id="topk" min="1" max="10" defaultValue="5" /></label>
            </div>
          </section>

          {/* Android */}
          <section className="view" id="v-android">
            <div className="head">
              <div>
                <small>AND-01 Â· Android artifact parser</small>
                <h1>Android Autopsy</h1>
                <p>Review original Android artifact records exported from Autopsy.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="stats">
              <div className="card">
                <span>Evidence</span>
                <strong id="astat-evidence">â€”</strong>
                <em>Selected evidence record</em>
              </div>
              <div className="card">
                <span>Imports</span>
                <strong id="astat-imports">â€”</strong>
                <em>Android CSV imports</em>
              </div>
              <div className="card">
                <span>Records</span>
                <strong id="astat-records">â€”</strong>
                <em>Records in selected import</em>
              </div>
              <div className="card">
                <span>SHA-256</span>
                <strong id="astat-hash">â€”</strong>
                <em>Uploaded CSV integrity hash</em>
              </div>
            </div>

            <div className="card">
              <h3>Android evidence source</h3>
              <p className="sub">Choose whether to view existing Android evidence or import a new Autopsy CSV.</p>

              <form id="androidform" autoComplete="off">
                <div className="filters">
                  <label>
                    <input type="radio" name="android-mode" id="android-mode-existing" value="existing" defaultChecked />
                    Use existing evidence
                  </label>
                  <label>
                    <input type="radio" name="android-mode" id="android-mode-new" value="new" />
                    Upload a new CSV
                  </label>
                </div>

                <div id="android-existing-panel">
                  <label htmlFor="android-evidence">Evidence record</label>
                  <select id="android-evidence" autoComplete="off">
                    <option value="">Loading evidence records...</option>
                  </select>
                </div>

                <div id="android-upload-panel" hidden>
                  <label htmlFor="androidcsv">Autopsy Android CSV export</label>
                  <div className="filters">
                    <input id="androidcsv" type="file" accept=".csv,text/csv" />
                    <button className="btn" type="submit" id="android-import-btn">
                      Import CSV
                    </button>
                  </div>
                  <p className="sub">A new evidence record will be created automatically using the CSV filename and SHA-256 hash.</p>
                </div>

                <p className="sub" id="android-status" role="status">
                  Select an existing evidence record to view its Android imports.
                </p>
              </form>
            </div>

            <div className="grid2 wide">
              <div className="card">
                <h3>Parsed Android artifacts</h3>
                <p className="sub" id="android-source">
                  Select evidence to view its Android imports.
                </p>
                <div className="filters">
                  <input id="asearch" placeholder="Search original CSV fieldsâ€¦" />
                  <select id="afilter">
                    <option value="">All artifact types</option>
                    <option value="unclassified">Unclassified</option>
                  </select>
                </div>
                <div className="tw">
                  <table id="atable"></table>
                </div>
                <p className="sub" id="android-pagination"></p>
              </div>

              <div className="card">
                <h3>Android imports</h3>
                <p className="sub">Imports belonging to the selected evidence record.</p>
                <div id="aalerts">
                  <p className="sub">Select evidence to load imports.</p>
                </div>
                <p className="sub" id="android-import-pagination"></p>
                <h4>Record handling</h4>
                <p className="sub">
                  Original CSV field names and values are preserved. Records remain
                  unclassified until a supported analysis feature is implemented.
                </p>
                <button className="btn" id="sendaia">
                  Android AI handoff (Grant integration pending)
                </button>
                <p className="sub">
                  Demo placeholder only: this opens the AI tab with a sample
                  question. Android evidence is not yet sent to RAG.
                </p>
              </div>
            </div>
          </section>

          {/* Registry */}
          <section className="view" id="v-registry">
            <div className="head">
              <div>
                <small>REG-01 · Registry hive parser</small>
                <h1>Windows Registry</h1>
                <p>Analyse exported Windows Registry evidence using RECmd and SBECmd.</p>
              </div>
              <span className="pill">Local environment</span>
            </div>

            <div className="card">
              <h3>Registry analysis</h3>
              <p className="sub">Select an existing evidence record before running Registry analysis.</p>

              <div className="filters">
                <select id="registry-evidence">
                  <option value="">Loading evidence records...</option>
                </select>
              </div>

              <div className="filters">
                <label>
                  <input type="checkbox" id="registry-run-recmd" defaultChecked />
                  Run RECmd
                </label>
                <label>
                  <input type="checkbox" id="registry-run-sbecmd" defaultChecked />
                  Run SBECmd
                </label>
              </div>

              <p className="sub">RECmd batch: DFIRBatch.reb</p>
              <button className="btn" id="registry-analyze" disabled>
                Run Registry analysis
              </button>
              <p className="sub" id="registry-status" role="status">
                Loading evidence records...
              </p>
            </div>

            <div className="stats">
              <div className="card">
                <span>Hives represented</span>
                <strong id="registry-stat-hives">0</strong>
                <em>In selected evidence</em>
              </div>
              <div className="card">
                <span>Artifacts</span>
                <strong id="registry-stat-artifacts">0</strong>
                <em>Imported Registry records</em>
              </div>
              <div className="card">
                <span>RECmd records</span>
                <strong id="registry-stat-recmd">0</strong>
                <em>Source tool</em>
              </div>
              <div className="card">
                <span>SBECmd records</span>
                <strong id="registry-stat-sbecmd">0</strong>
                <em>Source tool</em>
              </div>
            </div>

            <div className="grid2 wide">
              <div className="card">
                <h3>Parsed registry entries</h3>
                <p className="sub" id="registry-source">Select evidence to view Registry artifacts.</p>
                <div className="filters">
                  <input id="rsearch" placeholder="Search key path, value or hive..." />
                  <select id="rfilter">
                    <option value="">All hives</option>
                  </select>
                </div>
                <div className="tw">
                  <table id="rtable"></table>
                </div>
              </div>

              <div className="card">
                <h3>Registry analysis summary</h3>
                <p className="sub">Imported data from the selected evidence record.</p>
                <div id="ralerts">
                  <p className="sub">No Registry analysis has been loaded.</p>
                </div>
                <h4>Analyst review</h4>
                <p className="sub">
                  Imported artifacts are forensic records. Validate their context before treating them as indicators of compromise.
                </p>
                <button className="btn" id="sendair" disabled>
                  Send registry context to AI
                </button>
              </div>
            </div>
          </section>
          {/* File system */}
          <section className="view" id="v-fs">
            <div className="head">
              <div>
                <small>FS-01 Â· Metadata</small>
                <h1>FAT32 &amp; NTFS metadata timeline</h1>
                <p>Inspect file metadata across supported FAT32 and NTFS partition images, then export investigation artifacts.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="stats">
              <div className="card"><span>Total files</span><strong>1,240</strong><em>nt1_lab_disk.dd</em></div>
              <div className="card"><span>Modified</span><strong>82</strong><em>MACB: M</em></div>
              <div className="card"><span>Accessed</span><strong>146</strong><em>MACB: A</em></div>
              <div className="card"><span>Anomalies</span><strong>07</strong><em>Timestamp review</em></div>
            </div>

            <div className="grid2 wide">
              <div className="card">
                <h3>Unified MACB timeline</h3>
                <p className="sub">Source: nt1_lab_disk.dd Â· FAT32/NTFS</p>
                <div className="filters">
                  <input id="fsearch" placeholder="Search file path or extensionâ€¦" />
                  <select id="ffilter">
                    <option value="">All MACB events</option>
                    <option>M</option>
                    <option>A</option>
                    <option>C</option>
                    <option>B</option>
                  </select>
                </div>
                <div className="tw"><table id="ftable"></table></div>
                <p className="sub">Legend: M = Modified Â· A = Accessed Â· C = Changed Â· B = Created</p>
              </div>

              <div className="card">
                <h3>Artifact &amp; exports</h3>
                <p className="sub">Metadata-only analysis Â· no raw sector carving</p>
                <dl className="kv">
                  <dt>Disk format</dt><dd>FAT32</dd>
                  <dt>Evidence size</dt><dd>2.4 GB</dd>
                  <dt>Metadata records</dt><dd>1,240</dd>
                </dl>
                <h4>Reports (IR-01)</h4>
                <p className="sub">Generate a report from verified findings and evidence references.</p>
                <button className="btn block" id="xpdf">Export PDF report</button>
                <button className="btn ghost block" id="xhtml">Export HTML report</button>
                <button className="btn ghost" id="xjson">Export findings JSON</button>
              </div>
            </div>
          </section>

          {/* Reports */}
          <section className="view" id="v-reports">
            <div className="head">
              <div>
                <small>IR-02 Â· Reporting</small>
                <h1>Incident reports</h1>
                <p>Build a structured report using analyst-reviewed findings and traceable evidence references.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="grid2 wide">
              <div className="card">
                <h3>Report preview</h3>
                <p className="sub">Preview uses demonstration case data</p>
                <article className="paper" id="paper"></article>
              </div>

              <div className="card">
                <h3>Report configuration</h3>
                <p className="sub">PDF / HTML export UI Â· backend not connected</p>
                <label className="f">Report title<input id="rtitle" defaultValue="Incident Investigation Report" /></label>
                <label className="f">Intended audience
                  <select id="raud">
                    <option>Technical / SOC team</option>
                    <option>Management</option>
                    <option>Legal / compliance</option>
                  </select>
                </label>
                <fieldset>
                  <label><input type="checkbox" data-s="summary" defaultChecked /> Executive summary</label>
                  <label><input type="checkbox" data-s="findings" defaultChecked /> Findings &amp; evidence citations</label>
                  <label><input type="checkbox" data-s="timeline" defaultChecked /> Unified UTC timeline</label>
                  <label><input type="checkbox" data-s="custody" defaultChecked /> Chain of custody</label>
                </fieldset>
                <button className="btn block" id="gen">Generate draft report</button>
                <p className="sub" id="genmsg"></p>
              </div>
            </div>
          </section>

          {/* Projects */}
          <section className="view" id="v-projects">
            <div className="head">
              <div>
                <small>Projects</small>
                <h1>Investigation projects</h1>
                <p>Group related cases, evidence and AI conversations. Selecting a project keeps you in your current workspace tool.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="ptools">
              <input id="psearch" placeholder="Search projects, cases, instructions and AI conversationsâ€¦" />
              <label className="chk"><input type="checkbox" id="parch" /> Show archived</label>
              <button className="btn" id="pnew">+ New project</button>
            </div>

            <div className="pgrid" id="pgrid"></div>

            <div className="grid2 wide">
              <div className="card">
                <h3 id="pdname"></h3>
                <p className="sub" id="pddesc"></p>
                <h4>Project instructions</h4>
                <textarea id="pinst" rows="7" aria-label="Project instructions"></textarea>
                <button className="btn" id="psave">Save instructions</button>
                <p className="sub">The local AI follows these in AI &amp; RAG for this project only.</p>
              </div>

              <div className="card">
                <h3>Cases</h3>
                <div id="pcases"></div>
                <form id="pcaseform" className="inline">
                  <input id="pcasename" placeholder="New case name" />
                  <button className="btn ghost">Add case</button>
                </form>
                <h4>Project files</h4>
                <div id="pfiles"></div>
                <h4>AI conversations</h4>
                <div id="pchats"></div>
              </div>
            </div>
          </section>

          {/* FTK Imager */}
          <section className="view" id="v-ftk">
            <div className="head">
              <div>
                <small>FTK-01 Â· Forensic CSV Import</small>
                <h1>FTK Imager Analysis</h1>
                <p>Import exported FTK hash lists for validation, normalisation and forensic analysis.</p>
              </div>
              <span className="pill">Local backend processing</span>
            </div>

            <div className="grid2 wide">
              <div className="card">
                <h3>Import FTK hash list</h3>
                <p className="sub">Upload a CSV exported from FTK Imager.</p>

                <form id="ftkform">
                  <label className="f">
                    Evidence name
                    <input
                      type="text"
                      id="ftkevidencename"
                      placeholder="e.g. Suspect Laptop Evidence"
                      required
                      maxLength="150"
                    />
                  </label>

                  <label className="f">
                    Description (optional)
                    <textarea
                      id="ftkdescription"
                      rows="3"
                      placeholder="Investigation notes..."
                    ></textarea>
                  </label>

                  <label className="f">
                    FTK CSV export
                    <input
                      type="file"
                      id="ftkcsv"
                      accept=".csv,text/csv"
                      required
                    />
                  </label>

                  <button className="btn block" type="submit">
                    Import FTK CSV
                  </button>
                </form>

                <p className="sub" id="ftkstatus" role="status">
                  Waiting for CSV upload.
                </p>
              </div>

              <div className="card">
                <h3>Import results</h3>
                <p className="sub">Backend validation and database import results.</p>
                <div id="ftkresult">
                  <p className="sub">No FTK import performed yet.</p>
                </div>
              </div>
            </div>

            {/* Magika File Type Analysis */}
            <div className="card" style={{ marginTop: "20px" }}>
              <h3>File Type Analysis (Magika)</h3>
              <p className="sub">
                Analyse actual file contents locally and detect potential
                filename extension mismatches.
              </p>

              <form id="magikaform">
                <label className="f">
                  Select files for analysis
                  <input
                    type="file"
                    id="magikafiles"
                    multiple
                    required
                  />
                </label>

                <button className="btn" type="submit">
                  Analyse Files
                </button>
              </form>

              <p className="sub" id="magikastatus" role="status">
                Waiting for files.
              </p>

              <div id="magikaresult">
                <p className="sub">
                  No file analysis performed yet.
                </p>
              </div>
            </div>

{/* YARA Rule Scanning */}
<div className="card" style={{ marginTop: "20px" }}>
  <h3>YARA Rule Scanning</h3>
  <p className="sub">
    Scan exported forensic files against locally stored YARA rules.
    YARA matches are investigative indicators, not proof that a file is malicious.
  </p>

  <div style={{ marginBottom: "16px" }}>
  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
    <span style={{ fontSize: "13px", fontWeight: 600 }}>Detection Engine</span>
    <span id="yarastatus" style={{ fontSize: "12px", fontWeight: 500 }}>
      Checking availability...
    </span>
  </div>
  <p id="yararulecount" className="sub" style={{ fontSize: "12px", marginTop: "4px" }}>
    Checking installed rules...
  </p>
</div>
<div className="card" style={{ marginBottom: "16px" }}>
    <h4>Local YARA Rules</h4>
    <p className="sub">Upload valid .yar or .yara rule files (maximum 1 MiB).</p>

    <form id="yararuleform">
      <div className="f">
        <label htmlFor="yararulefile">YARA rule file</label>
        <input
          id="yararulefile"
          type="file"
          accept=".yar,.yara"
          required
        />
      </div>
      <button className="btn primary" type="submit">Add Rule to Library</button>
    </form>

    <div id="yararules" style={{ marginTop: "14px" }}>
      <p className="sub">Loading rules...</p>
    </div>
  </div>

  <div className="card">
    <h4>Scan Exported Files</h4>
    <p className="sub">
      Export files from FTK Imager before scanning. This scanner accepts
      individual exported files, not FTK CSV paths or an entire E01 image.
    </p>

    <form id="yarascanform">
      <div className="f">
        <label htmlFor="yarafiles">Files to scan</label>
        <input
          id="yarafiles"
          type="file"
          multiple
          required
        />
      </div>
      <button className="btn primary" type="submit">Scan Selected Files</button>
    </form>

    <p className="sub" id="yarascanstatus" role="status">
      No YARA scan performed yet.
    </p>

    <div id="yararesult">
      <p className="sub">Scan results will appear here.</p>
    </div>
  </div>
</div></section>

          {/* Autopsy MACB */}
          <section className="view" id="v-macb">
            <div className="head">
              <div>
                <small>MACB-01 Â· Autopsy import</small>
                <h1>Autopsy MACB Analysis</h1>
                <p>Import exported Autopsy timestamps, review artifact metadata and investigate timestamp divergences.</p>
              </div>
              <span className="pill">Local analysis</span>
            </div>

            <div className="card">
              <h3>Import Autopsy CSV</h3>
              <p className="sub">Upload an Autopsy CSV containing Modified, Access, Change and Created timestamps.</p>
              <form id="macb-upload-form">
                <label className="f" htmlFor="macb-file">Autopsy MACB CSV file</label>
                <input id="macb-file" type="file" accept=".csv,text/csv" required />
                <button className="btn primary" type="submit">Import and analyse CSV</button>
              </form>
              <p className="sub" id="macb-upload-status" role="status">No import performed yet.</p>
            </div>

            <div className="card">
              <div className="row">
                <div className="t">
                  <h3>Import history</h3>
                  <p className="sub">Select an Autopsy import to inspect its records.</p>
                </div>
                <button className="btn ghost" id="macb-refresh" type="button">Refresh</button>
              </div>
              <label className="f" htmlFor="macb-import-select">Selected import</label>
              <select id="macb-import-select">
                <option value="">Loading imports...</option>
              </select>
              <div id="macb-import-summary">
                <p className="sub">Upload an Autopsy MACB CSV to begin.</p>
              </div>
            </div>

            <div className="card">
              <h3>MACB artifacts</h3>
              <p className="sub">Timestamps are displayed in UTC. Unavailable source timestamps remain unavailable.</p>
              <div className="filters">
                <input id="macb-artifact-search" type="search" placeholder="Search artifact name..." />
                <select id="macb-allocation-filter">
                  <option value="">All allocation states</option>
                  <option value="allocated">Allocated</option>
                  <option value="unallocated">Unallocated</option>
                </select>
              </div>
              <p className="sub" id="macb-artifact-status" role="status">Select an import to view artifacts.</p>
              <div className="tw">
                <table id="macb-artifact-table">
                  <tbody><tr><td>No MACB artifacts loaded.</td></tr></tbody>
                </table>
              </div>
              <div id="macb-artifact-pagination"></div>
            </div>

            <div className="card">
              <h3>Timestamp findings</h3>
              <p className="sub">Divergences are investigative leads, not proof of timestamp manipulation.</p>
              <div className="filters">
                <select id="macb-finding-severity">
                  <option value="">All severities</option>
                  <option value="info">Information</option>
                  <option value="review">Requires review</option>
                </select>
              </div>
              <p className="sub" id="macb-finding-status" role="status">Select an import to view findings.</p>
              <div className="tw">
                <table id="macb-finding-table">
                  <tbody><tr><td>No MACB findings loaded.</td></tr></tbody>
                </table>
              </div>
              <div id="macb-finding-pagination"></div>
            </div>
          </section>
          {/* Ingest */}
          <section className="view" id="v-ingest">
            <div className="head">
              <div>
                <small>Case tools</small>
                <h1>Evidence ingestion</h1>
                <p>Add files to the case. Each file is hashed locally and never leaves this machine.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <label className="drop" id="drop">
              <input type="file" id="file" multiple hidden />
              <strong>Drop evidence here or choose files</strong>
              <span>.tar, .ab, .dat, .dd, .img</span>
            </label>

            <div className="card">
              <h3>Ingested files</h3>
              <p className="sub">SHA-256 is computed in your browser</p>
              <div id="ingested"></div>
            </div>
          </section>

          {/* Custody */}
          <section className="view" id="v-custody">
            <div className="head">
              <div>
                <small>Case tools</small>
                <h1>Chain of custody</h1>
                <p>Every action on an evidence item, in order, with who did it and when.</p>
              </div>
              <span className="pill">â— Local environment</span>
            </div>

            <div className="card">
              <div className="tw"><table id="ctable"></table></div>
            </div>
          </section>
        </main>
      </div>

      <dialog id="pdlg">
        <form method="dialog" id="pform">
          <h3>Create a new project</h3>
          <p className="sub">Organise your forensic investigations in one workspace.</p>

          <label className="f">Project name<input id="pn" required maxLength="60" /></label>
          <label className="f">Description<textarea id="pd" rows="3" maxLength="200"></textarea></label>

          <label className="f">Project type
            <select id="pt">
              <option>Incident investigation</option>
              <option>Malware analysis</option>
              <option>Insider threat investigation</option>
              <option>Other</option>
            </select>
          </label>

          <div className="acts">
            <button className="btn ghost" value="cancel" formNoValidate>Cancel</button>
            <button className="btn" value="ok">Create project</button>
          </div>
        </form>
      </dialog>

      <div className="toast" id="toast" role="status"></div>
    </>
  );
}

