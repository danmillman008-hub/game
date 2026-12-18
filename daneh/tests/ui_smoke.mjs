import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
import { JSDOM, VirtualConsole } from "jsdom";

const root = fileURLToPath(new URL("../", import.meta.url));
const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "daneh-ui-"));
const python = process.env.PYTHON || (process.env.VIRTUAL_ENV
  ? path.join(process.env.VIRTUAL_ENV, process.platform === "win32" ? "Scripts/python.exe" : "bin/python")
  : "python3");
const env = { ...process.env, KONKOOR_HOME: temporary, KONKOOR_MAZE: "0", KONKOOR_PREVIEW: "1" };
for (const key of ["KONKOOR_API_KEY", "OPENAI_API_KEY", "KONKOOR_MODEL", "KONKOOR_COACH"]) delete env[key];
let server;
let dom;

async function waitFor(check, label, timeout = 15000) {
  const deadline = Date.now() + timeout;
  let lastError;
  while (Date.now() < deadline) {
    try {
      const value = await check();
      if (value) return value;
    } catch (error) {
      lastError = error;
    }
    await delay(60);
  }
  throw new Error(`Timed out: ${label}${lastError ? ` (${lastError})` : ""}`);
}

async function freePort() {
  const probe = net.createServer();
  await new Promise((resolve) => probe.listen(0, "127.0.0.1", resolve));
  const port = probe.address().port;
  await new Promise((resolve) => probe.close(resolve));
  return port;
}

try {
  const initialized = spawnSync(python, ["-m", "konkoor.cli", "demo"], {
    cwd: root,
    env,
    encoding: "utf8",
    timeout: 30000,
  });
  if (initialized.status !== 0) throw new Error(initialized.stderr || initialized.stdout);

  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  server = spawn(python, ["-m", "konkoor.cli", "web", "--port", String(port)], {
    cwd: root,
    env,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let serverLog = "";
  server.stdout.on("data", (chunk) => { serverLog += chunk; });
  server.stderr.on("data", (chunk) => { serverLog += chunk; });
  await waitFor(async () => (await fetch(base)).ok, `web server: ${serverLog}`);

  const errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", (error) => errors.push(error));
  const html = fs.readFileSync(path.join(root, "konkoor/index.html"), "utf8");
  dom = new JSDOM(html, {
    url: base,
    runScripts: "dangerously",
    pretendToBeVisual: true,
    virtualConsole,
    beforeParse(window) {
      window.fetch = (input, init) => fetch(new URL(String(input), base), init);
      window.confirm = () => true;
      window.scrollTo = () => {};
      window.addEventListener("error", (event) => errors.push(event.error || event.message));
      window.addEventListener("unhandledrejection", (event) => errors.push(event.reason));
    },
  });
  const { window } = dom;
  await waitFor(() => window.eval('typeof data !== "undefined" && data && document.querySelector("main").textContent.includes("مسیر یادگیری")'), "initial home");
  if (window.document.documentElement.dir !== "rtl") throw new Error("RTL root missing");
  const demoText = window.document.querySelector("#demo").textContent;
  if (!demoText.includes("۶ تست") || !demoText.includes("۳ درس") || demoText.includes("۷۳ تست")) {
    throw new Error(`Demo counts are not live: ${demoText}`);
  }

  await window.eval("home(3)");
  const reportText = window.document.querySelector("main").textContent;
  for (const subject of ["زیست", "شیمی", "فیزیک", "ریاضی"]) {
    if (!reportText.includes(subject)) throw new Error(`Missing coverage subject ${subject}`);
  }
  if (!reportText.includes("درصد پوشش: نامشخص")) throw new Error("Coverage caveat missing");

  await window.eval("home(5)");
  window.document.querySelector("#cycleTopic").value = "demo.cell";
  await window.eval('beginCycle("B")');
  const cid = window.eval("data.cycle.cycle");
  if (window.eval("data.cycle.stage") !== "diagnostic") throw new Error("B did not start diagnostic");
  await window.eval(`resumeCycle(${JSON.stringify(cid)})`);
  const diagnosticQid = window.eval("session.questions[0].id");
  if (window.eval("session.mode") !== "diagnostic" || diagnosticQid !== "demo.q0") {
    throw new Error("Unexpected diagnostic session");
  }
  window.eval("selectChoice(0)");
  window.document.querySelector("#confidence").value = "3";
  window.document.querySelector("#reason").value = "پاسخ ساختگی برای تست رابط";
  await window.eval("submitAnswer()");
  if (!window.eval("finalResult.closed")) throw new Error("Diagnostic did not close");

  await window.eval(`openCycle(${JSON.stringify(cid)})`);
  await window.eval(`advanceCycle(${JSON.stringify(cid)},"diagnostic_done",data.cycle.revision)`);
  if (window.eval("data.cycle.stage") !== "repair") throw new Error("Weakness was not diagnosed");
  const topicIndex = window.eval('nodes.findIndex(n=>n.id==="demo.cell")');
  await window.eval(`(async()=>{await lessonForCycle(${JSON.stringify(cid)},"demo.cell");await lesson(${topicIndex},"again");await lesson(${topicIndex},"next");await lesson(${topicIndex},"next");})()`);
  await window.eval(`openCycle(${JSON.stringify(cid)})`);
  await window.eval(`advanceCycle(${JSON.stringify(cid)},"repair_done",data.cycle.revision)`);
  const independentQid = window.eval("data.cycle.session_state.questions[0].id");
  if (independentQid === diagnosticQid || independentQid !== "demo.q1") {
    throw new Error("Independent question was not different");
  }

  await window.eval(`resumeCycle(${JSON.stringify(cid)})`);
  const hintVisible = [...window.document.querySelectorAll("button")].some((button) => button.textContent === "راهنما");
  if (hintVisible) throw new Error("Independent check exposed a hint");
  window.eval("selectChoice(2)");
  window.document.querySelector("#confidence").value = "3";
  await window.eval("submitAnswer()");
  await window.eval(`openCycle(${JSON.stringify(cid)})`);
  await window.eval(`advanceCycle(${JSON.stringify(cid)},"assessment_done",data.cycle.revision)`);
  if (window.eval("data.cycle.stage") !== "complete" || window.eval("data.cycle.excluded_qids.length") !== 2) {
    throw new Error("Cycle B did not complete with two distinct questions");
  }
  if (errors.length) throw new Error(`Browser-domain errors: ${errors.map(String).join(" | ")}`);

  console.log(JSON.stringify({
    result: "PASS",
    mode: "jsdom DOM E2E against real HTTP; not a graphical browser",
    rtl: true,
    live_demo_counts: true,
    coverage_subjects: 4,
    cycle: "B",
    diagnostic_qid: diagnosticQid,
    independent_qid: independentQid,
    final_stage: "complete",
  }, null, 2));
} finally {
  if (dom) dom.window.close();
  if (server && server.exitCode === null && server.signalCode === null) {
    const exited = once(server, "exit");
    server.kill("SIGTERM");
    await Promise.race([exited, delay(2000)]);
    if (server.exitCode === null && server.signalCode === null) server.kill("SIGKILL");
  }
  fs.rmSync(temporary, { recursive: true, force: true });
}
