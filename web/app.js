const MAX_RENDERED_LOGS = 200;

const PRESETS = {
  bridge_pier: `# Bridge pier structural material simulation
construction bridge_pier {
    wall spans = 4;
    wall beams_per_span = 2 + 1 * 3;
    wall total_beams = spans * beams_per_span;
    wall reserve = total_beams + 0;

    meeting (reserve > 0) {
        check (reserve == 10) {
            report 999;
        } improvise {
            report reserve;
        }
        rework reserve = reserve - 5;
    }
}
`,
  live_demo: `# Live demo: Concrete slab pouring simulation
construction slab_pour {
    wall trucks = 3;
    wall batch_size = 2 + 2 * 2;
    wall concrete = trucks * batch_size + 0;

    meeting (concrete > 0) {
        check (concrete < 10) {
            report 111;
        } improvise {
            report concrete;
        }
        rework concrete = concrete - 6;
    }
}
`,
  custom: `# ConcreteSolve "Hello World" — Coffee & Bricks Site Simulator
construction hello_construction {
    wall coffee_cups = 1 + 2 * 1;
    wall bricks = (4 + 1) * 2;
    wall errors = 0 + 0;
    wall score = 100;

    report "Hello World! Welcome to ConcreteSolve!";

    meeting (coffee_cups > 0) {
        check (coffee_cups == 2) {
            report "Coffee break jackpot! (+50 score)";
            rework score = score + 50;
        } improvise {
            check (bricks < 8) {
                report "404: Running low on bricks!";
            } improvise {
                report bricks;
            }
        }
        rework bricks = bricks - 2;
        rework errors = errors + 1;
        rework coffee_cups = coffee_cups - 1;
    }

    report "Final site score:";
    report score;
}
`,
};

const state = {
  lastWasmBytes: null,
  activeTab: "wat",
  tabs: {
    wat: "Loading bridge_pier.wat...",
    trace: "Click 'Compile & Run' to view the full OOP step-by-step execution trace.",
    optDiff: "Click 'Compile & Run' to view AST optimizations (before vs. after).",
    cCode: "Click 'Compile & Run' to view transpiled C11 code.",
    pyCode: "Click 'Compile & Run' to view transpiled Python 3 code.",
    ast: "Click 'Compile & Run' to inspect the immutable OOP AST.",
  },
};

function decodeBase64ToBytes(b64) {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function hideError() {
  document.getElementById("error-banner").classList.add("hidden");
}

function showError(errorType, message, line = null, column = null) {
  const banner = document.getElementById("error-banner");
  const typeEl = document.getElementById("error-type");
  const locEl = document.getElementById("error-location");
  const msgEl = document.getElementById("error-message");

  typeEl.textContent = errorType || "Error";
  locEl.textContent = line != null && column != null ? `line ${line}, column ${column}` : "";
  msgEl.textContent = message || "Compilation failed.";
  banner.classList.remove("hidden");
}

function resetMetrics() {
  document.getElementById("output-summary").textContent = "—";
  document.getElementById("return-value").textContent = "—";
  document.getElementById("binary-size").textContent = "—";
  document.getElementById("opt-summary").textContent = "—";
  document.getElementById("exec-time").textContent = "";
  document.getElementById("report-log").innerHTML = "";
}

function renderInspector() {
  const pre = document.getElementById("inspector-view");
  pre.textContent = state.tabs[state.activeTab] || "(empty)";
}

function renderLogs(outputs) {
  const reportLog = document.getElementById("report-log");
  reportLog.innerHTML = "";

  if (!outputs.length) {
    const emptyItem = document.createElement("li");
    emptyItem.textContent = "(no report statements executed)";
    reportLog.appendChild(emptyItem);
    return;
  }

  const limit = Math.min(outputs.length, MAX_RENDERED_LOGS);
  for (let i = 0; i < limit; i += 1) {
    const item = document.createElement("li");
    item.textContent = `> ${outputs[i]}`;
    reportLog.appendChild(item);
  }
  if (outputs.length > MAX_RENDERED_LOGS) {
    const more = document.createElement("li");
    more.textContent = `... (${outputs.length - MAX_RENDERED_LOGS} additional outputs truncated to protect browser DOM)`;
    reportLog.appendChild(more);
  }
}

async function executeWasmBytes(bytes, label = "WASM Executed (OK)") {
  const statusPill = document.getElementById("status-pill");
  const outputSummary = document.getElementById("output-summary");
  const returnValueEl = document.getElementById("return-value");
  const binarySizeEl = document.getElementById("binary-size");
  const execTimeEl = document.getElementById("exec-time");

  state.lastWasmBytes = bytes;
  binarySizeEl.textContent = `${bytes.byteLength} bytes`;

  const outputs = [];
  const decoder = new TextDecoder("utf-8");
  let instanceRef = null;

  const imports = {
    env: {
      report(value) {
        outputs.push(value);
      },
      report_str(ptr, len) {
        if (!instanceRef || !instanceRef.exports.memory) {
          outputs.push("<missing wasm memory>");
          return;
        }
        const slice = new Uint8Array(instanceRef.exports.memory.buffer, ptr, len);
        outputs.push(decoder.decode(slice));
      },
    },
  };

  const start = performance.now();
  const { instance } = await WebAssembly.instantiate(bytes, imports);
  instanceRef = instance;
  const result = instance.exports.run();
  const elapsedMs = (performance.now() - start).toFixed(2);

  renderLogs(outputs);
  const formattedSummary = outputs
    .map((item) => (typeof item === "string" ? JSON.stringify(item) : String(item)))
    .join(", ");
  outputSummary.textContent =
    formattedSummary.length <= 34
      ? `[${formattedSummary}]`
      : `${outputs.length} lines printed`;
  returnValueEl.textContent = String(result);
  execTimeEl.textContent = `executed in ${elapsedMs} ms`;
  statusPill.className = "status-pill ok";
  statusPill.textContent = label;
}

async function compileAndRunFromEditor() {
  const editor = document.getElementById("source-editor");
  const compileBtn = document.getElementById("compile-btn");
  const statusPill = document.getElementById("status-pill");
  const optToggle = document.getElementById("opt-toggle");

  hideError();
  compileBtn.disabled = true;
  statusPill.className = "status-pill";
  statusPill.textContent = "Compiling...";

  try {
    const response = await fetch("/api/compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source: editor.value,
        optimize: optToggle.checked,
      }),
    });

    if (response.status === 404 || response.status === 405 || response.status === 501) {
      statusPill.className = "status-pill error";
      statusPill.textContent = "Static Mode";
      showError(
        "StaticServerMode",
        "Online compile API is inactive on a plain static server. Start the interactive server with `make serve-web` to compile custom blueprints live."
      );
      return;
    }

    const data = await response.json();
    if (!data.ok) {
      resetMetrics();
      statusPill.className = "status-pill error";
      statusPill.textContent = data.errorType || "Compile Error";
      showError(data.errorType, data.message, data.line, data.column);
      return;
    }

    state.tabs.wat = data.wat;
    state.tabs.trace = `${data.trace}\n\nFinal Return Value (${data.programName}): ${data.returnValue}`;
    state.tabs.optDiff = data.optDiff;
    state.tabs.cCode = data.cCode;
    state.tabs.pyCode = data.pyCode;
    state.tabs.ast = data.ast;
    renderInspector();

    const optSummaryEl = document.getElementById("opt-summary");
    optSummaryEl.textContent = data.optimized
      ? `${data.changesCount} applied`
      : `bypassed (${data.changesCount} avail.)`;

    const wasmBytes = decodeBase64ToBytes(data.wasmBase64);
    await executeWasmBytes(wasmBytes, "Compiled & Executed (OK)");
  } catch (error) {
    resetMetrics();
    statusPill.className = "status-pill error";
    statusPill.textContent = "Execution Failed";
    showError("RuntimeError", error.message);
  } finally {
    compileBtn.disabled = false;
  }
}

async function loadInitialStaticWasm() {
  const statusPill = document.getElementById("status-pill");
  const editor = document.getElementById("source-editor");
  try {
    const [srcRes, watRes, wasmRes] = await Promise.all([
      fetch("./bridge_pier.csol"),
      fetch("./bridge_pier.wat"),
      fetch("./bridge_pier.wasm"),
    ]);
    if (srcRes.ok) {
      editor.value = await srcRes.text();
    }
    if (watRes.ok) {
      state.tabs.wat = await watRes.text();
      renderInspector();
    }
    if (!wasmRes.ok) {
      throw new Error(`HTTP ${wasmRes.status} loading bridge_pier.wasm`);
    }
    const bytes = await wasmRes.arrayBuffer();
    await executeWasmBytes(bytes, "WASM Executed (OK)");
    document.getElementById("opt-summary").textContent = "pre-built";

    // Quietly hydrate all inspector tabs if the interactive compile API is available
    try {
      const apiRes = await fetch("/api/compile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source: editor.value, optimize: true }),
      });
      if (apiRes.ok) {
        const data = await apiRes.json();
        if (data.ok) {
          state.tabs.wat = data.wat;
          state.tabs.trace = `${data.trace}\n\nFinal Return Value (${data.programName}): ${data.returnValue}`;
          state.tabs.optDiff = data.optDiff;
          state.tabs.cCode = data.cCode;
          state.tabs.pyCode = data.pyCode;
          state.tabs.ast = data.ast;
          document.getElementById("opt-summary").textContent = `${data.changesCount} applied`;
          renderInspector();
        }
      }
    } catch {
      // Static-server fallback remains silent
    }
  } catch (error) {
    statusPill.className = "status-pill error";
    statusPill.textContent = "Load Failed";
    showError("LoadError", error.message);
  }
}

function wireEvents() {
  document.getElementById("compile-btn").addEventListener("click", compileAndRunFromEditor);

  document.getElementById("rerun-btn").addEventListener("click", async () => {
    hideError();
    if (!state.lastWasmBytes) {
      await compileAndRunFromEditor();
      return;
    }
    try {
      await executeWasmBytes(state.lastWasmBytes, "WASM Re-executed (OK)");
    } catch (error) {
      showError("RuntimeError", error.message);
    }
  });

  document.getElementById("opt-toggle").addEventListener("change", compileAndRunFromEditor);

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const key = btn.getAttribute("data-preset");
      if (key && PRESETS[key]) {
        document.getElementById("source-editor").value = PRESETS[key];
        await compileAndRunFromEditor();
      }
    });
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((other) => other.classList.remove("active"));
      btn.classList.add("active");
      state.activeTab = btn.getAttribute("data-tab") || "wat";
      renderInspector();
    });
  });

  const editor = document.getElementById("source-editor");
  editor.addEventListener("keydown", (event) => {
    if (event.key === "Tab") {
      event.preventDefault();
      const start = editor.selectionStart;
      const end = editor.selectionEnd;
      editor.value = `${editor.value.slice(0, start)}    ${editor.value.slice(end)}`;
      editor.selectionStart = editor.selectionEnd = start + 4;
    } else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      compileAndRunFromEditor();
    }
  });
}

window.addEventListener("DOMContentLoaded", () => {
  wireEvents();
  loadInitialStaticWasm();
});
