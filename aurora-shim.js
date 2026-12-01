// Aurora as a standalone app (tablet, phone, computer): the same page that runs inside Claude, with the
// runtime it gets there replaced by plain web APIs. The "brain" is your choice:
//   - Google Gemini: free API key from aistudio.google.com (default);
//   - Claude: your Anthropic API key (paid, the strongest);
//   - Local: an Ollama server on your own computer (nothing leaves your machine);
// voice in uses the browser's speech recognition, voice out the device voices, data stays on the device.
(() => {
  const KEY = "aurora.brain";
  const CLAUDE_URL = "https://claude.ai/artifact/QTrMVBR9QqX5zX5qXpumFW";
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } };
  const saveCfg = (c) => { try { localStorage.setItem(KEY, JSON.stringify(c)); } catch {} };
  let cfg = Object.assign({ provider: "gemini", geminiKey: "", geminiModel: "gemini-2.5-flash", claudeKey: "", claudeModel: "claude-sonnet-5-5", ollamaUrl: "http://localhost:11434", ollamaModel: "qwen2.5:7b" }, load());

  // ------------------------------------------------------------ setup dialog
  const css = `.brainbox{position:fixed;inset:0;z-index:50;display:grid;place-items:center;background:rgba(0,0,0,.72);padding:16px}
  .brainbox form{width:min(560px,100%);max-height:90vh;overflow:auto;background:#0a0b0d;border:1px solid rgba(238,241,243,.3);padding:18px;display:grid;gap:12px;color:#eef1f3;font:400 15px "IBM Plex Sans Condensed",system-ui,sans-serif}
  .brainbox h2{margin:0;font:500 .74rem "IBM Plex Mono",monospace;letter-spacing:.26em;text-transform:uppercase}
  .brainbox p{margin:0;color:#9aa3ab;font-size:.92rem;line-height:1.45} .brainbox a{color:#ff6a5f}
  .brainbox label{display:grid;gap:5px;font:500 .62rem "IBM Plex Mono",monospace;letter-spacing:.16em;text-transform:uppercase;color:#9aa3ab}
  .brainbox input,.brainbox select{font:400 .95rem system-ui,sans-serif;letter-spacing:0;text-transform:none;color:#eef1f3;background:rgba(238,241,243,.05);border:1px solid rgba(238,241,243,.2);padding:9px 10px;border-radius:0}
  .brainbox .row{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
  .brainbox button{font:500 .7rem "IBM Plex Mono",monospace;letter-spacing:.14em;text-transform:uppercase;padding:9px 14px;border:1px solid rgba(238,241,243,.25);background:transparent;color:#eef1f3;cursor:pointer}
  .brainbox .claudego{display:block;text-align:center;text-decoration:none;font:500 .78rem "IBM Plex Mono",monospace;letter-spacing:.16em;text-transform:uppercase;padding:14px;border:1px solid #ff3b2f;background:rgba(255,59,47,.22);color:#fff}
  .brainbox button.go{border-color:#ff3b2f;background:rgba(255,59,47,.15)} .brainbox .msg{font:400 .8rem "IBM Plex Mono",monospace;color:#5ef0b4;min-height:1.2em}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  let open = null;
  const setup = (reason) => new Promise((resolve) => {
    if (open) return open.then(resolve);
    open = new Promise((done) => {
      const box = document.createElement("div"); box.className = "brainbox";
      box.innerHTML = `<form><h2>Cervello di Aurora</h2>
        <a class="claudego" href="${CLAUDE_URL}">Usa il mio account Claude · consigliato</a>
        <p>Apre Aurora dentro Claude: usa il tuo account e il tuo piano, alla massima potenza, senza chiavi. Serve aver fatto l'accesso a Claude in questo browser.</p>
        <p style="border-top:1px solid rgba(238,241,243,.15);padding-top:12px">${reason ? reason + " " : ""}Oppure, per usarla senza Claude, scegli un altro cervello. <b>Gemini è gratis</b>: apri <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey</a>, accedi con Google, tocca <i>Create API key</i>, copia e incolla qui. La chiave resta solo su questo dispositivo.</p>
        <label>Cervello <select name="provider"><option value="gemini">Google Gemini · gratis</option><option value="claude">Claude · chiave Anthropic a pagamento, il più forte</option><option value="local">Locale · Ollama sul tuo computer, niente esce dal dispositivo</option></select></label>
        <label class="o">Indirizzo di Ollama <input name="ollamaUrl" autocomplete="off" placeholder="http://localhost:11434"></label>
        <label class="o">Modello locale <input name="ollamaModel" autocomplete="off" placeholder="qwen2.5:7b"></label>
        <p class="o">Sul computer: installa Ollama da ollama.com, poi <code>ollama pull qwen2.5:7b</code> e avvialo con <code>OLLAMA_ORIGINS=* ollama serve</code>. Va su computer, non su telefono o tablet.</p>
        <label class="g">Chiave Gemini <input name="geminiKey" autocomplete="off" placeholder="AIza…"></label>
        <label class="g">Modello Gemini <select name="geminiModel"><option value="gemini-2.5-flash">Gemini 2.5 Flash · veloce, gratis</option><option value="gemini-2.5-pro">Gemini 2.5 Pro · più forte, limiti gratis bassi</option></select></label>
        <label class="c">Chiave Claude <input name="claudeKey" autocomplete="off" placeholder="sk-ant-…"></label>
        <label class="c">Modello Claude <select name="claudeModel"><option value="claude-sonnet-5-5">Claude Sonnet 5.5 · ottimo, costa meno</option><option value="claude-opus-5-5">Claude Opus 5.5 · massima potenza</option><option value="claude-haiku-5-5">Claude Haiku 5.5 · rapidissimo</option></select></label>
        <div class="msg"></div>
        <div class="row"><button type="button" class="test">Prova</button><button type="submit" class="go">Salva</button></div></form>`;
      const f = box.querySelector("form"); ["provider", "geminiKey", "geminiModel", "claudeKey", "claudeModel", "ollamaUrl", "ollamaModel"].forEach((k) => { f[k].value = cfg[k] || f[k].value; });
      const vis = () => { box.querySelectorAll(".g").forEach((e) => { e.hidden = f.provider.value !== "gemini"; }); box.querySelectorAll(".c").forEach((e) => { e.hidden = f.provider.value !== "claude"; }); box.querySelectorAll(".o").forEach((e) => { e.hidden = f.provider.value !== "local"; }); };
      f.provider.onchange = vis; vis();
      const read = () => ({ ...cfg, provider: f.provider.value, geminiKey: f.geminiKey.value.trim(), geminiModel: f.geminiModel.value, claudeKey: f.claudeKey.value.trim(), claudeModel: f.claudeModel.value, ollamaUrl: (f.ollamaUrl.value.trim() || "http://localhost:11434").replace(/\/+$/, ""), ollamaModel: f.ollamaModel.value.trim() || "qwen2.5:7b" });
      box.querySelector(".test").onclick = async () => { const msg = box.querySelector(".msg"); msg.style.color = "#9aa3ab"; msg.textContent = "prova in corso…"; const old = cfg; cfg = read();
        try { const r = await sample([{ role: "user", content: "Rispondi solo: ok" }], {}); msg.style.color = "#5ef0b4"; msg.textContent = "funziona: " + r.text.slice(0, 40); } catch (e) { msg.style.color = "#ff6b6b"; msg.textContent = "errore: " + (e.message || e.code); cfg = old; } };
      f.onsubmit = (e) => { e.preventDefault(); cfg = read(); saveCfg(cfg); box.remove(); open = null; done(); };
      document.body.appendChild(box);
    });
    open.then(resolve);
  });
  window.auroraBrainSetup = () => setup("");
  addEventListener("load", () => { if (!cfg.geminiKey && !cfg.claudeKey && cfg.provider !== "local") setTimeout(() => setup(""), 1800); });

  // ------------------------------------------------------------ the brain: a tool-use loop over Gemini or Claude
  const err = (code, message) => Object.assign(new Error(message), { code, message });
  const b64 = (blob) => new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.readAsDataURL(blob); });
  const geminiSchema = (s) => { if (!s || typeof s !== "object") return s; const o = {}; for (const [k, v] of Object.entries(s)) { if (k === "additionalProperties" || k === "default") continue; o[k] = Array.isArray(v) ? v.map(geminiSchema) : typeof v === "object" ? geminiSchema(v) : v; } return o; };
  async function gemini(messages, opts) {
    if (!cfg.geminiKey) { await setup("Manca la chiave di Gemini."); if (!cfg.geminiKey) throw err("not_granted", "missing key"); }
    const contents = []; let system = "";
    for (const [i, m] of messages.entries()) { if (i === 0 && m.role === "user" && messages.length > 2) { system = m.content; continue; } if (i === 1 && system && m.role === "assistant") continue; contents.push({ role: m.role === "assistant" ? "model" : "user", parts: [{ text: String(m.content) }] }); }
    if (opts.images) { const imgs = Array.isArray(opts.images) ? opts.images : [...opts.images]; const last = contents[contents.length - 1]; for (const im of imgs.slice(0, 5)) last.parts.push({ inlineData: { mimeType: im.type || "image/jpeg", data: await b64(im) } }); }
    const tools = (opts.tools || []).length ? [{ functionDeclarations: opts.tools.map((t) => ({ name: t.name, description: t.description, ...(t.inputSchema && Object.keys(t.inputSchema.properties || {}).length ? { parameters: geminiSchema(t.inputSchema) } : {}) })) }] : undefined;
    for (let round = 0; round < 10; round++) {
      const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${cfg.geminiModel}:generateContent`, { method: "POST", signal: opts.signal, headers: { "content-type": "application/json", "x-goog-api-key": cfg.geminiKey },
        body: JSON.stringify({ contents, ...(system ? { systemInstruction: { parts: [{ text: system }] } } : {}), ...(tools ? { tools } : {}), generationConfig: { temperature: 0.7 } }) });
      if (res.status === 429) throw err("rate_limited", "Gemini: troppe richieste, riprova tra poco");
      if (res.status === 400 || res.status === 401 || res.status === 403) { const j = await res.json().catch(() => ({})); throw err("upstream_error", "Gemini: " + (j.error && j.error.message || res.status)); }
      if (!res.ok) throw err("upstream_error", "Gemini " + res.status);
      const j = await res.json(); const parts = (j.candidates && j.candidates[0] && j.candidates[0].content && j.candidates[0].content.parts) || [];
      const calls = parts.filter((p) => p.functionCall); const text = parts.filter((p) => p.text).map((p) => p.text).join("");
      contents.push({ role: "model", parts: parts.length ? parts : [{ text: text || "…" }] });
      if (!calls.length) { opts.onText && opts.onText({ text, delta: text }); return { text, modelTierApplied: cfg.geminiModel.includes("pro") ? "complex" : "default" }; }
      const responses = [];
      for (const c of calls) { const t = (opts.tools || []).find((x) => x.name === c.functionCall.name); let out;
        try { out = t ? await t.execute(c.functionCall.args || {}, { signal: opts.signal }) : { error: "unknown tool" }; } catch (e) { out = { error: String(e.message || e) }; }
        responses.push({ functionResponse: { name: c.functionCall.name, response: { result: out == null ? "ok" : out } } }); }
      contents.push({ role: "user", parts: responses });
    }
    throw err("upstream_error", "too many tool rounds");
  }
  async function claudeApi(messages, opts) {
    if (!cfg.claudeKey) { await setup("Manca la chiave di Claude."); if (!cfg.claudeKey) throw err("not_granted", "missing key"); }
    let system = ""; const msgs = [];
    for (const [i, m] of messages.entries()) { if (i === 0 && messages.length > 2) { system = m.content; continue; } if (i === 1 && system && m.role === "assistant") continue; msgs.push({ role: m.role, content: String(m.content) }); }
    if (opts.images) { const imgs = Array.isArray(opts.images) ? opts.images : [...opts.images]; const last = msgs[msgs.length - 1]; const blocks = [{ type: "text", text: last.content }]; for (const im of imgs.slice(0, 5)) blocks.unshift({ type: "image", source: { type: "base64", media_type: im.type || "image/jpeg", data: await b64(im) } }); last.content = blocks; }
    const tools = (opts.tools || []).map((t) => ({ name: t.name, description: t.description, input_schema: t.inputSchema || { type: "object", properties: {} } }));
    for (let round = 0; round < 12; round++) {
      const res = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", signal: opts.signal, headers: { "content-type": "application/json", "x-api-key": cfg.claudeKey, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" },
        body: JSON.stringify({ model: cfg.claudeModel, max_tokens: 4096, system, messages: msgs, ...(tools.length ? { tools } : {}) }) });
      if (res.status === 429 || res.status === 529) throw err("rate_limited", "Claude: servizio carico, riprova");
      if (!res.ok) { const j = await res.json().catch(() => ({})); throw err("upstream_error", "Claude: " + (j.error && j.error.message || res.status)); }
      const j = await res.json(); msgs.push({ role: "assistant", content: j.content });
      const uses = j.content.filter((b) => b.type === "tool_use"); const text = j.content.filter((b) => b.type === "text").map((b) => b.text).join("");
      if (!uses.length || j.stop_reason !== "tool_use") { opts.onText && opts.onText({ text, delta: text }); return { text, modelTierApplied: cfg.claudeModel.includes("opus") ? "complex" : "default" }; }
      const results = [];
      for (const u of uses) { const t = (opts.tools || []).find((x) => x.name === u.name); let out, isErr = false;
        try { out = t ? await t.execute(u.input || {}, { signal: opts.signal }) : "unknown tool"; } catch (e) { out = String(e.message || e); isErr = true; }
        results.push({ type: "tool_result", tool_use_id: u.id, content: typeof out === "string" ? out : JSON.stringify(out == null ? "ok" : out), ...(isErr ? { is_error: true } : {}) }); }
      msgs.push({ role: "user", content: results });
    }
    throw err("upstream_error", "too many tool rounds");
  }
  async function ollama(messages, opts) {
    const base = (cfg.ollamaUrl || "http://localhost:11434").replace(/\/+$/, "");
    if (!/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(base)) throw err("not_granted", "per sicurezza il cervello locale accetta solo un indirizzo localhost");
    let system = ""; const msgs = [];
    for (const [i, m] of messages.entries()) { if (i === 0 && messages.length > 2) { system = m.content; continue; } if (i === 1 && system && m.role === "assistant") continue; msgs.push({ role: m.role, content: String(m.content) }); }
    if (system) msgs.unshift({ role: "system", content: system });
    if (opts.images) { const imgs = Array.isArray(opts.images) ? opts.images : [...opts.images]; const last = msgs[msgs.length - 1]; const parts = [{ type: "text", text: last.content }]; for (const im of imgs.slice(0, 3)) parts.push({ type: "image_url", image_url: { url: `data:${im.type || "image/jpeg"};base64,${await b64(im)}` } }); last.content = parts; }
    const tools = (opts.tools || []).map((t) => ({ type: "function", function: { name: t.name, description: t.description, parameters: t.inputSchema || { type: "object", properties: {} } } }));
    for (let round = 0; round < 10; round++) {
      let res;
      try { res = await fetch(base + "/v1/chat/completions", { method: "POST", signal: opts.signal, headers: { "content-type": "application/json" }, body: JSON.stringify({ model: cfg.ollamaModel || "qwen2.5:7b", messages: msgs, ...(tools.length ? { tools } : {}), stream: false }) }); }
      catch (e) { if (e.name === "AbortError") throw e; throw err("upstream_error", "Ollama non risponde su " + base + ": avvialo con OLLAMA_ORIGINS=* ollama serve"); }
      if (!res.ok) { const j = await res.json().catch(() => ({})); throw err("upstream_error", "Ollama: " + ((j.error && (j.error.message || j.error)) || res.status)); }
      const j = await res.json(); const msg = (j.choices && j.choices[0] && j.choices[0].message) || {};
      msgs.push({ role: "assistant", content: msg.content || "", ...(msg.tool_calls ? { tool_calls: msg.tool_calls } : {}) });
      if (!msg.tool_calls || !msg.tool_calls.length) { const text = msg.content || ""; opts.onText && opts.onText({ text, delta: text }); return { text, modelTierApplied: "default" }; }
      for (const c of msg.tool_calls) { const t = (opts.tools || []).find((x) => x.name === (c.function && c.function.name)); let args = {}, out;
        try { args = typeof c.function.arguments === "string" ? JSON.parse(c.function.arguments || "{}") : c.function.arguments || {}; } catch {}
        try { out = t ? await t.execute(args, { signal: opts.signal }) : { error: "unknown tool" }; } catch (e) { out = { error: String(e.message || e) }; }
        msgs.push({ role: "tool", tool_call_id: c.id, content: typeof out === "string" ? out : JSON.stringify(out == null ? "ok" : out) }); }
    }
    throw err("upstream_error", "too many tool rounds");
  }
  async function sample(input, opts = {}) {
    const messages = typeof input === "string" ? [{ role: "user", content: input }] : input;
    try { return await (cfg.provider === "claude" ? claudeApi : cfg.provider === "local" ? ollama : gemini)(messages, opts); }
    catch (e) { if (e.name === "AbortError") throw err("stopped", "stopped"); if (e.code) throw e; throw err("upstream_error", "rete: " + (e.message || e)); }
  }
  sample.limits = async () => ({ images: true });
  sample.json = async (input, opts) => JSON.parse((await sample(input, opts)).text.replace(/^```json|```$/g, ""));

  // ------------------------------------------------------------ voice in: the browser's speech recognition, kept open
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const dictation = SR ? (() => {
    const L = { p: [], f: [], s: [] }; let rec = null, want = false, state = "idle", lang = "it-IT";
    const emit = (k, v) => L[k].forEach((h) => { try { h(v); } catch {} });
    const setState = (s, reason) => { state = s; emit("s", { state: s, reason }); };
    const make = () => { const r = new SR(); r.lang = lang; r.continuous = true; r.interimResults = true;
      r.onresult = (ev) => { for (let i = ev.resultIndex; i < ev.results.length; i++) { const x = ev.results[i]; if (x.isFinal) emit("f", { text: x[0].transcript.trim() }); else emit("p", { text: x[0].transcript.trim() }); } };
      r.onerror = (e) => { if (e.error === "not-allowed" || e.error === "service-not-allowed") { want = false; setState("idle", "not_granted"); } };
      r.onend = () => { if (want) { try { r.start(); } catch { want = false; setState("idle", "stopped"); } } else setState("idle", "stopped"); };
      return r; };
    return {
      start: (o = {}) => new Promise((ok, ko) => { lang = o.language || lang; want = true; rec = make(); let started = false; setState("starting");
        rec.onstart = () => { started = true; setState("listening"); ok(); };
        const onErr = rec.onerror; rec.onerror = (e) => { onErr(e); if (!started) { want = false; ko(err(e.error === "not-allowed" || e.error === "service-not-allowed" ? "not_granted" : "no_gesture", String(e.error || "error"))); } };
        try { rec.start(); } catch (e) { want = false; setState("idle", "unavailable"); ko(err("no_gesture", String(e.message || e))); } }),
      stop: async () => { want = false; try { rec && rec.stop(); } catch {} },
      active: () => state === "listening",
      onPartial: (h) => { L.p.push(h); return () => {}; }, onFinal: (h) => { L.f.push(h); return () => {}; }, onState: (h) => { L.s.push(h); h({ state }); return () => {}; },
    };
  })() : null;

  // ------------------------------------------------------------ downloads
  const downloads = { save: async ({ filename, data }) => { const url = URL.createObjectURL(data instanceof Blob ? data : new Blob([data])); const a = document.createElement("a"); a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 4000); } };

  const brainName = () => (cfg.provider === "claude" ? "Claude" : cfg.provider === "local" ? "Locale" : "Gemini");
  window.claude = { use: async (name) => ({ sample, dictation, downloads }[name] || null), standalone: true, brainName };
})();
