// Run with: node --test tests/web
import { test } from "node:test";
import assert from "node:assert/strict";
import { createSkills, parseDuration } from "../../web/skills.js";

const json = (body, { status = 200, type = "application/json" } = {}) => ({ ok: status < 400, status, headers: { get: () => type }, json: async () => body });

function harness({ fetchMap = {}, settings = {}, nav = {}, openOk = true } = {}) {
  const data = {}, calls = [], opened = [];
  let reminders = [], facts = ["mi chiamo Antonio", "studio medicina"];
  const deps = {
    now: () => Date.UTC(2026, 11, 1, 10, 0, 0),
    store: { get: (k, f) => (k in data ? structuredClone(data[k]) : f), set: (k, v) => { data[k] = structuredClone(v); } },
    fetch: async (url, init) => { calls.push({ url, init }); for (const [k, v] of Object.entries(fetchMap)) if (url.includes(k)) return typeof v === "function" ? v(url, init) : v; throw new Error("offline"); },
    open: (url) => { opened.push(url); return openOk; },
    nav,
    reminders: { add: (message, at) => reminders.push({ id: reminders.length + 1, message, at }), list: () => reminders, clear: (match) => { const before = reminders.length; reminders = match ? reminders.filter((r) => !r.message.toLowerCase().includes(match.toLowerCase())) : []; return before - reminders.length; } },
    facts: { get: () => facts.slice(), set: (l) => { facts = l; } },
    settings: () => settings,
  };
  return { skills: createSkills(deps), data, calls, opened, get reminders() { return reminders; }, get facts() { return facts; } };
}

test("parseDuration understands Italian numbers and units", () => {
  assert.equal(parseDuration("di 5 minuti"), 300000);
  assert.equal(parseDuration("da mezz'ora"), 1800000);
  assert.equal(parseDuration("di un minuto"), 60000);
  assert.equal(parseDuration("30 secondi"), 30000);
  assert.equal(parseDuration("1,5 ore"), 5400000);
  assert.equal(parseDuration("per sempre"), null);
});

test("help lists the new skills", async () => {
  const r = await harness().skills.route("Cosa sai fare?");
  assert.match(r.direct, /notizie/); assert.match(r.direct, /Home Assistant/);
});

test("timer schedules a reminder; without a duration it asks", async () => {
  const h = harness();
  const r = await h.skills.route("timer di 5 minuti");
  assert.equal(h.reminders.length, 1);
  assert.equal(h.reminders[0].at, Date.UTC(2026, 11, 1, 10, 5, 0));
  assert.match(r.direct, /5 minuti/);
  const ask = await h.skills.route("metti un timer");
  assert.match(ask.direct, /Di quanto/); assert.equal(h.reminders.length, 1);
});

test("timer phrases with 'tra'/'alle' are left to the original reminder route", async () => {
  assert.equal(await harness().skills.route("timer tra 5 minuti"), null);
});

test("reminders can be listed and cancelled", async () => {
  const h = harness();
  await h.skills.route("timer di 10 minuti");
  const list = await h.skills.route("quali promemoria ho?");
  assert.match(list.direct, /un promemoria: alle \d\d:\d\d, Tempo scaduto: timer di 10 minuti\./);
  const del = await h.skills.route("cancella tutti i promemoria");
  assert.match(del.direct, /cancellato/); assert.equal(h.reminders.length, 0);
  assert.match((await h.skills.route("quali promemoria ho")).direct, /Non hai promemoria/);
});

test("forget removes only matching facts, or everything", async () => {
  const h = harness();
  await h.skills.route("dimentica che studio medicina");
  assert.deepEqual(h.facts, ["mi chiamo Antonio"]);
  const none = await h.skills.route("dimentica il gatto");
  assert.match(none.direct, /nulla/); assert.deepEqual(h.facts, ["mi chiamo Antonio"]);
  await h.skills.route("dimentica tutto");
  assert.deepEqual(h.facts, []);
});

test("notes are saved, read back and cleared", async () => {
  const h = harness();
  await h.skills.route("prendi nota: comprare il libro di anatomia");
  await h.skills.route("annota che l'esame è il 15");
  const read = await h.skills.route("leggimi le note");
  assert.match(read.direct, /2 note:/);
  assert.doesNotMatch(read.direct, /\.\./); assert.match(read.direct, /anatomia/); assert.match(read.direct, /esame è il 15/);
  await h.skills.route("cancella tutte le note");
  assert.match((await h.skills.route("leggi le note")).direct, /Non hai ancora note/);
});

test("conversation search finds archived turns by all words", async () => {
  const h = harness();
  h.skills.archive("user", "Domani ripasso il ciclo di Krebs");
  h.skills.archive("assistant", "Ottimo, partiamo dal ciclo cardiaco");
  const r = await h.skills.route("cerca nelle conversazioni ciclo di Krebs");
  assert.match(r.direct, /Krebs/); assert.doesNotMatch(r.direct, /cardiaco/);
  assert.match((await h.skills.route("cerca nelle conversazioni mitocondri")).direct, /Non trovo/);
});

test("archive keeps a bounded history", () => {
  const h = harness();
  for (let i = 0; i < 2100; i++) h.skills.archive("user", "m" + i);
  assert.equal(h.data.archive.length, 2000); assert.equal(h.data.archive.at(-1).content, "m2099");
});

test("open known sites, domains and site searches; unknown names are not guessed", async () => {
  const h = harness();
  await h.skills.route("apri YouTube");
  await h.skills.route("apri repubblica.it");
  await h.skills.route("cerca su youtube lezioni di chimica");
  await h.skills.route("portami a Piazza Duomo, Milano");
  assert.deepEqual(h.opened, [
    "https://www.youtube.com", "https://repubblica.it",
    "https://www.youtube.com/results?search_query=lezioni%20di%20chimica",
    "https://www.google.com/maps/dir/?api=1&destination=Piazza%20Duomo%2C%20Milano",
  ]);
  const unknown = await h.skills.route("apri la porta del garage");
  assert.match(unknown.direct, /Non conosco/); assert.equal(h.opened.length, 4);
});

test("a blocked popup returns a link to tap", async () => {
  const r = await harness({ openOk: false }).skills.route("apri gmail");
  assert.equal(r.link, "https://mail.google.com"); assert.match(r.direct, /bloccato/);
});

test("only http(s) URLs are ever opened", async () => {
  const h = harness();
  await h.skills.route("apri javascript:alert(1)");
  assert.equal(h.opened.length, 0);
});

test("web search uses DuckDuckGo, then falls back to Wikipedia", async () => {
  const ddg = harness({ fetchMap: { "duckduckgo": json({ AbstractText: "La <b>fotosintesi</b> è un processo.", AbstractURL: "https://it.wikipedia.org/wiki/Fotosintesi" }) } });
  const r = await ddg.skills.route("cerca fotosintesi");
  assert.equal(r.tool, "ricerca web"); assert.match(r.direct, /^La fotosintesi è un processo/);
  const wiki = harness({ fetchMap: { "duckduckgo": json({ AbstractText: "", RelatedTopics: [] }), "wikipedia.org/w/api.php": json({ query: { search: [{ title: "Fotosintesi", snippet: "processo <span>chimico</span>" }] } }) } });
  assert.match((await wiki.skills.route("cerca sul web fotosintesi")).direct, /Fotosintesi: processo chimico/);
});

test("web search survives a proxy's HTML page and network errors", async () => {
  const html = harness({ fetchMap: { "duckduckgo": json("<html>", { type: "text/html" }), "wikipedia.org": () => { throw new Error("offline"); } } });
  const r = await html.skills.route("cerca qualcosa");
  assert.match(r.direct, /Non ho trovato/); assert.ok(r.link.startsWith("https://duckduckgo.com/"));
});

test("news combine world headlines and the Italian most-read list", async () => {
  const h = harness({ fetchMap: {
    "en.wikipedia.org/api/rest_v1/feed": json({ news: [{ story: "<a href='x'>Spain</a> holds an election." }] }),
    "it.wikipedia.org/api/rest_v1/feed": json({ mostread: { articles: [{ title: "Pagina_principale" }, { title: "Alessandro_Manzoni", normalizedtitle: "Alessandro Manzoni" }] } }),
  } });
  const r = await h.skills.route("dimmi le ultime notizie");
  assert.match(r.direct, /Spain holds an election\. I più letti/); assert.match(r.direct, /Alessandro Manzoni/); assert.doesNotMatch(r.direct, /Pagina_principale/);
  assert.ok(h.calls.some((c) => c.url.endsWith("/2026/12/01")));
  assert.match((await harness().skills.route("notizie")).direct, /Non riesco/);
});

test("device status reports what the browser exposes and tolerates missing APIs", async () => {
  const full = harness({ nav: { onLine: true, connection: { effectiveType: "4g" }, getBattery: async () => ({ level: 0.42, charging: true }), deviceMemory: 8, hardwareConcurrency: 8, gpu: {} } });
  const r = await full.skills.route("stato del dispositivo");
  assert.match(r.direct, /batteria 42% in carica/); assert.match(r.direct, /WebGPU disponibile/);
  const bare = await harness({ nav: { getBattery: async () => { throw new Error("denied"); } } }).skills.route("diagnostica");
  assert.match(bare.direct, /WebGPU non disponibile/);
});

test("Home Assistant: not configured, then switches the matching entity without leaking the token", async () => {
  assert.match((await harness().skills.route("accendi la luce della cucina")).direct, /non è collegato/);
  const token = "secret-token-123";
  const h = harness({ settings: { haUrl: "http://ha.local:8123/", haToken: token }, fetchMap: {
    "/api/states": json([{ entity_id: "sensor.temp", attributes: { friendly_name: "Luce cucina sensore" } }, { entity_id: "light.cucina", attributes: { friendly_name: "Luce della cucina" } }]),
    "/api/services/": json([]),
  } });
  const r = await h.skills.route("Accendi la luce della cucina");
  assert.match(r.direct, /Luce della cucina acceso/);
  const call = h.calls.find((c) => c.url.includes("/api/services/"));
  assert.equal(call.url, "http://ha.local:8123/api/services/homeassistant/turn_on");
  assert.deepEqual(JSON.parse(call.init.body), { entity_id: "light.cucina" });
  assert.equal(call.init.headers.Authorization, `Bearer ${token}`);
  const failing = harness({ settings: { haUrl: "http://ha.local", haToken: token }, fetchMap: { "/api/states": () => { throw new Error(`refused ${token}`); } } });
  const err = await failing.skills.route("spegni la tv");
  assert.doesNotMatch(err.direct, /secret-token/); assert.match(err.direct, /\*\*\*/);
});

test("vision and shell requests get an honest answer", async () => {
  assert.match((await harness().skills.route("cosa vedi?")).direct, /non posso vedere/);
  assert.match((await harness().skills.route("esegui il comando ls")).direct, /non posso eseguire/);
});

test("phrases owned by Aurora's original routes are not intercepted", async () => {
  const h = harness();
  for (const q of ["che ore sono", "che tempo fa a Roma", "ricordami di studiare tra 10 minuti", "ricorda che domani ho lezione", "cosa ricordi", "quanto fa 2+2", "chi è Dante", "spiegami la fotosintesi"])
    assert.equal(await h.skills.route(q), null, q);
});

test("Home Assistant over plain http is explained, not attempted, from an https page", async () => {
  const r = await createSkills({ fetch: async () => { throw new Error("must not be called"); }, store: { get: (k, f) => f, set() {} }, settings: () => ({ haUrl: "http://192.168.1.10:8123", haToken: "t" }), securePage: true, reminders: { add() {}, list: () => [], clear: () => 0 }, facts: { get: () => [], set() {} } }).route("accendi la luce");
  assert.match(r.direct, /https/);
});
