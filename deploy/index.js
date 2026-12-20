// Nodus deploy: asks a Nodus node over HTTPS to deploy a commit, waits for the result and reports it in the run.
// No dependencies: the fetch built into Node, and the files GitHub gives each step for outputs and the summary.
// The node side: POST <url> with the bearer token answers with a request ID, GET <url>/requests/<id> with its state.
"use strict";

const fs = require("node:fs");

const VERSION = "1.0.0";
const REF_RE = /^[A-Za-z0-9._/-]{1,100}$/;
const FINAL = new Set(["done", "failed", "superseded", "skipped"]);

class Stop extends Error {} // ends the step with this message, without a stack trace

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const short = (ref) => String(ref || "").slice(0, 12);

function input(name, fallback = "") {
  const value = process.env[`INPUT_${name.replace(/ /g, "_").toUpperCase()}`];
  return value === undefined || value.trim() === "" ? fallback : value.trim();
}

function command(kind, message) {
  const text = String(message).replace(/%/g, "%25").replace(/\r/g, "%0D").replace(/\n/g, "%0A");
  console.log(`::${kind}::${text}`);
}

function output(name, value) {
  if (!process.env.GITHUB_OUTPUT) return;
  const delimiter = `nodus_${Date.now()}_${Math.random().toString(36).slice(2)}`;
  fs.appendFileSync(process.env.GITHUB_OUTPUT, `${name}<<${delimiter}\n${value ?? ""}\n${delimiter}\n`);
}

function summary(lines) {
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${lines.join("\n")}\n`);
}

async function call(method, url, token, body) {
  // Up to four tries: the receiver restarts with a node update, and a proxy may answer 502 for a moment.
  let last = "";
  for (let attempt = 1; attempt <= 4; attempt++) {
    try {
      const response = await fetch(url, {
        method,
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
          "User-Agent": `nodus-deploy-action/${VERSION}`,
        },
        body: body === undefined ? undefined : JSON.stringify(body),
        redirect: "manual", // never send the token on to another address
        signal: AbortSignal.timeout(30000),
      });
      if (response.type === "opaqueredirect" || (response.status >= 300 && response.status < 400)) {
        const to = response.headers.get("location") || "another address";
        throw new Stop(`The node answered with a redirect to ${to}. Use the deploy URL from nodusctl <node> hook show <app>`);
      }
      const text = await response.text();
      let json = null;
      try {
        json = JSON.parse(text);
      } catch {
        json = null;
      }
      if (response.status !== 429 && response.status < 500) return { status: response.status, json, text };
      last = `HTTP ${response.status}`;
    } catch (error) {
      if (error instanceof Stop) throw error;
      last = (error.cause && (error.cause.code || error.cause.message)) || error.message;
    }
    if (attempt < 4) await sleep(2000 * attempt);
  }
  throw new Stop(`No answer from the node at ${new URL(url).host} (${last})`);
}

function describe(state) {
  switch (state.state) {
    case "queued":
      return "Queued on the node";
    case "waiting":
      return "Waiting: another deploy of the app is running";
    case "running":
      return `Deploying (job ${state.job})`;
    case "done":
      return `Done: ${short(state.result && state.result.ref)} runs`;
    case "failed":
      return `Failed: ${(state.error && state.error.code) || "error"}`;
    case "superseded":
      return `Superseded by the newer request ${state.superseded_by}`;
    case "skipped":
      return `Skipped: ${state.reason}`;
    default:
      return `State: ${state.state}`;
  }
}

function report(app, state) {
  const result = state.result || {};
  const urls = Array.isArray(result.urls) ? result.urls : [];
  output("state", state.state);
  output("job", state.job || "");
  output("ref", result.ref || "");
  output("image", result.image || "");
  output("url", urls[0] || "");
  output("urls", JSON.stringify(urls));
  for (const w of state.warnings || []) command("warning", `${w.code}: ${w.message}${w.hint ? ` (${w.hint})` : ""}`);
  if (state.state === "done") {
    const rows = [
      ["Commit", result.ref && `\`${short(result.ref)}\``],
      ["Image", result.image && `\`${result.image}\``],
      ["URL", urls.join(", ")],
      ["Job on the node", state.job && `\`${state.job}\``],
    ].filter((row) => row[1]);
    summary([`### Nodus deploy: ${app} is live`, "", "| | |", "|---|---|", ...rows.map((r) => `| ${r[0]} | ${r[1]} |`), ""]);
    console.log(`Deployed ${short(result.ref)}${urls.length ? ` → ${urls.join(", ")}` : ""}`);
    return;
  }
  if (state.state === "superseded") {
    command("notice", `A newer push replaced this deploy before it started (request ${state.superseded_by}); its run reports the deploy`);
    summary([`### Nodus deploy: ${app}, superseded by a newer push`, ""]);
    return;
  }
  const error = state.error || { code: "SKIPPED", message: state.reason || "The node did not start the deploy" };
  const before = state.rolled_back_to;
  summary([
    `### Nodus deploy: ${app} failed`,
    "",
    `**${error.code}**: ${error.message}`,
    ...(error.hint ? ["", `Hint: ${error.hint}`] : []),
    ...(before ? ["", `The version before (\`${short(before.ref) || before.image}\`) runs again.`] : []),
    "",
  ]);
  throw new Stop(`${error.code}: ${error.message}${error.hint ? ` (${error.hint})` : ""}`);
}

async function main() {
  const url = input("url").replace(/\/+$/, "");
  const token = input("token");
  const ref = input("ref", process.env.GITHUB_SHA || "");
  const wait = input("wait", "true").toLowerCase() !== "false";
  const timeout = Number(input("timeout", "900"));
  const interval = Number(input("interval", "5"));
  const setup = "nodusctl github connect <node> <app> --action sets it";
  if (!url) throw new Stop(`Input url is missing: the app's deploy URL, usually vars.NODUS_DEPLOY_URL (${setup})`);
  if (!token) throw new Stop(`Input token is missing: the app's deploy token, usually secrets.NODUS_DEPLOY_TOKEN (${setup})`);
  command("add-mask", token);
  let target;
  try {
    target = new URL(url);
  } catch {
    throw new Stop(`Input url is not a URL: ${url}`);
  }
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(target.hostname);
  if (target.protocol !== "https:" && !(local && target.protocol === "http:")) throw new Stop("Input url has to start with https://");
  if (ref && !REF_RE.test(ref)) throw new Stop(`Input ref is not a commit, branch or tag: ${ref}`);
  if (!(timeout > 0) || !(interval > 0)) throw new Stop("Inputs timeout and interval are seconds, greater than 0");

  console.log(`Asking ${target.host} to deploy ${ref ? short(ref) : "the head of the branch"}`);
  const sent = await call("POST", url, token, ref ? { ref } : {});
  if (sent.status === 401) throw new Stop(`The node rejected the token (HTTP 401). Store it again: ${setup.replace(" sets it", "")}`);
  if (sent.status === 404) {
    throw new Stop(`No deploy for this app at ${target.host}${target.pathname} (HTTP 404). Is auto-deploy on? nodusctl <node> hook show <app>`);
  }
  if (sent.status !== 202 || !sent.json || !sent.json.accepted) {
    const why = (sent.json && (sent.json.message || sent.json.ignored)) || sent.text.slice(0, 300);
    throw new Stop(`The node did not accept the deploy (HTTP ${sent.status}): ${why}`);
  }
  const app = sent.json.app || "the app";
  const request = sent.json.request;
  output("request", request || "");
  if (!request) {
    command("warning", "The node accepted the deploy, but it is older than Nodus 1.0 and can't report the result. Update it: nodusctl node update <node>");
    output("state", "accepted");
    return;
  }
  console.log(`Request ${request} accepted`);
  if (!wait) {
    output("state", "queued");
    return;
  }

  const end = Date.now() + timeout * 1000;
  let state = { state: "queued" };
  let shown = "";
  let unknown = 0;
  for (;;) {
    await sleep(interval * 1000);
    const answer = await call("GET", `${url}/requests/${request}`, token);
    if (answer.status === 200 && answer.json) {
      state = answer.json;
      const line = describe(state);
      if (line !== shown) console.log(line);
      shown = line;
      if (FINAL.has(state.state)) break;
    } else if (!(answer.status === 404 && ++unknown <= 6)) {
      const why = (answer.json && answer.json.message) || answer.text.slice(0, 300);
      throw new Stop(`Asking for the state failed (HTTP ${answer.status}): ${why}`);
    }
    if (Date.now() >= end) {
      const follow = state.job ? `; on the node: nodusctl <node> job wait ${state.job}` : "";
      throw new Stop(`The deploy is still ${state.state} after ${timeout} s${follow}`);
    }
  }
  report(app, state);
}

main().catch((error) => {
  command("error", error instanceof Stop ? error.message : `Unexpected error: ${(error && error.stack) || error}`);
  process.exitCode = 1;
});
