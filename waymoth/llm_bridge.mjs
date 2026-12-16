/**
 * Waymoth LLM bridge — persistent Node process over NDJSON stdio.
 *
 * Uses the pi-ai model runtime (same credentials / OAuth handling as pi and
 * omp) to stream vision-model responses. Python daemon talks to it:
 *   -> {"id":"1","type":"chat","system":"...","prompt":"...","images":[{"data":"<b64>","mimeType":"image/jpeg"}],"maxTokens":900,"model":"provider/id","effort":"low"}
 *   -> {"id":"1","type":"abort"}
 *   <- {"type":"ready","model":"provider/id"}
 *   <- {"id":"1","type":"delta","text":"..."}
 *   <- {"id":"1","type":"done","text":"...","ms":1234}
 *   <- {"id":"1","type":"error","message":"..."}
 */
import readline from "node:readline";
import { isAbsolute, join } from "node:path";
import { pathToFileURL } from "node:url";

const PI_ROOT = process.env.WAYMOTH_PI_ROOT;
const DEFAULT_MODEL = process.env.WAYMOTH_MODEL || "openai-codex/gpt-6.1-terra";
const DEFAULT_EFFORT = process.env.WAYMOTH_EFFORT || "low";

const send = (obj) => {
  try { process.stdout.write(JSON.stringify(obj) + "\n"); } catch (e) { /* broken pipe */ }
};

let ModelRuntime;
try {
  if (!PI_ROOT || !isAbsolute(PI_ROOT)) throw Error();
  ({ ModelRuntime } = await import(pathToFileURL(join(PI_ROOT, "dist/index.js"))));
} catch {
  send({ type: "fatal", message: "Check WAYMOTH_PI_ROOT and the Pi runtime installation" });
  process.exit(1);
}

let rt;
try {
  rt = await ModelRuntime.create({ refreshOnCreate: false });
} catch {
  send({ type: "fatal", message: "Pi runtime initialization failed" });
  process.exit(1);
}

const modelCache = new Map();
function resolveModel(spec) {
  if (modelCache.has(spec)) return modelCache.get(spec);
  const slash = spec.indexOf("/");
  if (slash <= 0) throw new Error(`bad model spec: ${spec}`);
  const provider = spec.slice(0, slash);
  const id = spec.slice(slash + 1);
  const model = rt.getModel(provider, id);
  if (!model) throw new Error(`model not found: ${spec}`);
  if (!Array.isArray(model.input) || !model.input.includes("image")) {
    throw new Error(`model does not accept images: ${spec}`);
  }
  modelCache.set(spec, model);
  return model;
}

const controllers = new Map();
const abortAll = () => {
  for (const c of controllers.values()) c.abort();
};

function finish(code = 0) {
  abortAll();
  try { rt.settleCredentialWrites?.(); } catch {}
  setTimeout(() => process.exit(code), 50);
}
process.on("SIGTERM", () => finish(0));
process.on("SIGINT", () => finish(0));

async function handleChat(req) {
  const id = String(req.id);
  const ac = new AbortController();
  controllers.set(id, ac);
  const t0 = Date.now();
  let reason, usage;
  try {
    const spec = req.model || DEFAULT_MODEL;
    const effort = req.effort || DEFAULT_EFFORT;
    const model = resolveModel(spec);
    const content = [{ type: "text", text: req.prompt || "" }];
    for (const img of (req.images || [])) {
      content.push({ type: "image", data: img.data, mimeType: img.mimeType || "image/jpeg" });
    }
    const context = {
      systemPrompt: req.system || "",
      messages: [{ role: "user", content }],
    };
    const opts = {
      reasoning: effort,
      maxTokens: req.maxTokens || 900,
      signal: ac.signal,
    };
    if (typeof req.temperature === "number") opts.temperature = req.temperature;
    const stream = rt.streamSimple(model, context, opts);
    for await (const ev of stream) {
      if (ac.signal.aborted) break;
      if (ev.type === "text_delta" && ev.delta) {
        send({ id, type: "delta", text: ev.delta });
      } else if (ev.type === "done") {
        reason = ev.reason;
        const u = ev.message?.usage;
        if (u) {
          const { input, output, cacheRead, cacheWrite, totalTokens } = u;
          usage = { input, output, cacheRead, cacheWrite, totalTokens };
        }
      } else if (ev.type === "error") {
        throw new Error("stream error");
      }
    }
    send({ id, type: "done", reason, usage, ms: Date.now() - t0, aborted: ac.signal.aborted });
  } catch {
    send({ id, type: "error", message: "model stream failed" });
  } finally {
    controllers.delete(id);
  }
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });
rl.on("line", (line) => {
  let req;
  try { req = JSON.parse(line); } catch { return; }
  if (!req || typeof req !== "object") return;
  if (req.type === "abort") {
    const c = controllers.get(String(req.id));
    if (c) c.abort();
    return;
  }
  if (req.type === "chat") {
    handleChat(req);
    return;
  }
});
rl.on("close", () => finish(0));

// Resolve the default model once at startup so the daemon learns about bad config early.
try {
  resolveModel(DEFAULT_MODEL);
  send({ type: "ready", model: DEFAULT_MODEL, effort: DEFAULT_EFFORT });
} catch (e) {
  send({ type: "fatal", message: String(e?.message || e) });
  finish(1);
}
