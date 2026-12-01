// Run with: node --test tests/web/aurora-jarvis.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import "../../web/aurora-jarvis.js";

const { createSkills, install } = globalThis.AuroraJarvis;
const json = (body, { status = 200, type = "application/json" } = {}) => ({ ok: status < 400, status, headers: { get: () => type }, json: async () => body });

function harness({ fetchMap = {}, nav = {}, openOk = true, home = {}, ask = null, securePage = true } = {}) {
  const calls = [], opened = [];
  let facts = ["si chiama Antonio", "studia medicina a Pavia"], archive = [];
  const skills = createSkills({
    now: () => Date.UTC(2026, 11, 1, 10, 0, 0),
    fetch: async (url, init) => { calls.push({ url, init }); for (const [k, v] of Object.entries(fetchMap)) if (url.includes(k)) return typeof v === "function" ? v(url, init) : v; throw new Error("offline"); },
    open: (url) => { opened.push(url); return openOk; }, nav, securePage,
    facts: { get: () => facts.slice(), set: (l) => { facts = l; } },
    archive: { get: () => archive.slice(), set: (l) => { archive = l; } },
    home: { get: () => home, ask: () => ask },
  });
  return { skills, calls, opened, get facts() { return facts; }, get archive() { return archive; } };
}

test("weather geocodes the place and summarises three days; errors are explained", async () => {
  const h = harness({ fetchMap: {
    "geocoding-api": json({ results: [{ name: "Milano", country: "Italia", latitude: 45.46, longitude: 9.19 }] }),
    "api.open-meteo.com": json({ current: { temperature_2m: 7.4, apparent_temperature: 5.1, weather_code: 3, wind_speed_10m: 9 }, daily: { weather_code: [3, 61, 0], temperature_2m_min: [3, 4, 1], temperature_2m_max: [9, 8, 10], precipitation_probability_max: [10, 80, null] } }),
  } });
  const w = await h.skills.weather("Milano");
  assert.equal(w.place, "Milano, Italia"); assert.match(w.now, /coperto, 7°C/); assert.match(w.tomorrow, /pioggia leggera.*80%/); assert.match(w.after_tomorrow, /pioggia 0%/);
  assert.match((await harness({ fetchMap: { "geocoding-api": json({}) } }).skills.weather("Xyzzy")).error, /Non trovo/);
  assert.match((await harness({ fetchMap: { "geocoding-api": json("<html>", { type: "text/html" }) } }).skills.weather("Roma")).error, /non disponibile/);
  assert.match((await harness().skills.weather("")).error, /città/);
});

test("web search uses DuckDuckGo, then Wikipedia, and survives HTML from a proxy", async () => {
  const ddg = await harness({ fetchMap: { duckduckgo: json({ AbstractText: "La <b>fotosintesi</b> è un processo.", AbstractURL: "https://it.wikipedia.org/wiki/Fotosintesi" }) } }).skills.webSearch("fotosintesi");
  assert.match(ddg.results[0], /^La fotosintesi è un processo\. \(https:/);
  const wiki = await harness({ fetchMap: { duckduckgo: json({ RelatedTopics: [] }), "w/api.php": json({ query: { search: [{ title: "Fotosintesi clorofilliana", snippet: "processo <span>chimico</span>" }] } }) } }).skills.webSearch("fotosintesi");
  assert.match(wiki.results[0], /^Fotosintesi clorofilliana: processo chimico… \(https:\/\/it\.wikipedia\.org\/wiki\/Fotosintesi_clorofilliana\)/);
  const none = await harness({ fetchMap: { duckduckgo: json("<html>", { type: "text/html" }) } }).skills.webSearch("qualcosa");
  assert.deepEqual(none.results, []); assert.ok(none.more.startsWith("https://duckduckgo.com/?q="));
});

test("wikipedia returns the summary, and only accepts a language code", async () => {
  const h = harness({ fetchMap: { "it.wikipedia.org/api/rest_v1/page/summary/Dante_Alighieri": json({ title: "Dante Alighieri", extract: "Poeta fiorentino.", content_urls: { desktop: { page: "https://it.wikipedia.org/wiki/Dante_Alighieri" } } }) } });
  const r = await h.skills.wikipedia("Dante Alighieri", "evil.example.com/x");
  assert.equal(r.summary, "Poeta fiorentino."); assert.ok(h.calls[0].url.startsWith("https://it.wikipedia.org/"));
});

test("news: world headlines plus Italy's most read, without the main page", async () => {
  const h = harness({ fetchMap: {
    "en.wikipedia.org/api/rest_v1/feed": json({ news: [{ story: "<a href='x'>Spain</a> holds an election." }] }),
    "it.wikipedia.org/api/rest_v1/feed": json({ mostread: { articles: [{ title: "Pagina_principale" }, { title: "Alessandro_Manzoni", normalizedtitle: "Alessandro Manzoni" }] } }),
  } });
  const r = await h.skills.news();
  assert.deepEqual(r.world_headlines_english, ["Spain holds an election."]); assert.deepEqual(r.most_read_in_italy_today, ["Alessandro Manzoni"]);
  assert.ok(h.calls.every((c) => c.url.endsWith("/2026/12/01")));
  assert.match((await harness().skills.news()).error, /non disponibili/);
});

test("open_site: names, addresses, searches, directions; a blocked tab returns the link; nothing but http(s)", async () => {
  const h = harness();
  assert.deepEqual(h.skills.openSite("YouTube"), { opened: "https://www.youtube.com" });
  assert.deepEqual(h.skills.openSite("repubblica.it"), { opened: "https://repubblica.it" });
  assert.deepEqual(h.skills.openSite(undefined, "lezioni di chimica", "YouTube"), { opened: "https://www.youtube.com/results?search_query=lezioni%20di%20chimica" });
  assert.deepEqual(h.skills.openSite("percorso per Piazza Duomo, Milano"), { opened: "https://www.google.com/maps/dir/?api=1&destination=Piazza%20Duomo%2C%20Milano" });
  assert.match(h.skills.openSite("javascript:alert(1)").error, /Non conosco/);
  assert.match(h.skills.openSite("la porta del garage").error, /Non conosco/);
  assert.equal(h.opened.length, 4);
  const blocked = harness({ openOk: false }).skills.openSite("gmail");
  assert.equal(blocked.url, "https://mail.google.com"); assert.equal(blocked.blocked, true);
});

test("device status reports what the browser exposes and tolerates refusals", async () => {
  const s = await harness({ nav: { onLine: true, connection: { effectiveType: "4g" }, getBattery: async () => ({ level: 0.42, charging: true }), deviceMemory: 8, hardwareConcurrency: 8, gpu: {} } }).skills.deviceStatus();
  assert.equal(s.battery, "42% in carica"); assert.equal(s.webgpu, true); assert.equal(s.network, "4g");
  const bare = await harness({ nav: { getBattery: async () => { throw new Error("denied"); } } }).skills.deviceStatus();
  assert.equal(bare.webgpu, false); assert.equal(bare.battery, undefined);
});

test("forget removes only matching facts, or everything", () => {
  const h = harness();
  assert.equal(h.skills.forget("medicina").forgotten, 1); assert.deepEqual(h.facts, ["si chiama Antonio"]);
  assert.equal(h.skills.forget("gatto").forgotten, 0);
  assert.match(h.skills.forget("").error, /cosa/);
  assert.equal(h.skills.forget("tutto").forgotten, 1); assert.deepEqual(h.facts, []);
});

test("conversation archive is searchable and bounded", () => {
  const h = harness();
  h.skills.archive("user", "Domani ripasso il ciclo di Krebs");
  h.skills.archive("assistant", "Ottimo, partiamo dal ciclo cardiaco");
  h.skills.archive("user", "   ");
  const r = h.skills.searchArchive("ciclo Krebs");
  assert.equal(r.matches.length, 1); assert.equal(r.matches[0].who, "student");
  for (let i = 0; i < 700; i++) h.skills.archive("user", "m" + i);
  assert.equal(h.archive.length, 600); assert.equal(h.archive.at(-1).content, "m699");
});

test("Home Assistant: switches the matching device and never leaks the token", async () => {
  const token = "secret-token-123";
  const h = harness({ home: { url: "https://casa.ui.nabu.casa/", token }, fetchMap: {
    "/api/states": json([{ entity_id: "sensor.cucina", state: "21", attributes: { friendly_name: "Sensore cucina" } }, { entity_id: "light.cucina", state: "off", attributes: { friendly_name: "Luce della cucina" } }]),
    "/api/services/": json([]),
  } });
  assert.deepEqual(await h.skills.home("on", "la luce della cucina"), { device: "Luce della cucina", done: "acceso" });
  const call = h.calls.find((c) => c.url.includes("/api/services/"));
  assert.equal(call.url, "https://casa.ui.nabu.casa/api/services/homeassistant/turn_on");
  assert.deepEqual(JSON.parse(call.init.body), { entity_id: "light.cucina" });
  assert.deepEqual(await h.skills.home("status", "luce della cucina"), { device: "Luce della cucina", state: "off" });
  assert.deepEqual((await h.skills.home("list", "")).devices, ["Luce della cucina: off"]);
  const failing = harness({ home: { url: "https://casa.ui.nabu.casa", token }, fetchMap: { "/api/states": () => { throw new Error(`refused ${token}`); } } });
  const err = await failing.skills.home("off", "tv");
  assert.doesNotMatch(err.error, /secret-token/); assert.match(err.error, /\*\*\*/);
});

test("Home Assistant: asks on the device when unset, refuses http from an https page", async () => {
  assert.match((await harness().skills.home("on", "luce")).error, /non è collegato/);
  const viaPrompt = harness({ ask: { url: "http://192.168.1.10:8123", token: "t" } });
  assert.match((await viaPrompt.skills.home("on", "luce")).error, /https/); assert.equal(viaPrompt.calls.length, 0);
});

test("install registers every tool, routes, instruction and archive hooks on Aurora's API", async () => {
  const tools = [], routes = [], notes = [], before = [], after = [], store = {};
  const S = { facts: ["a", "studia fisica"] };
  const aurora = { S, save() {}, addTool: (t) => tools.push(t), addRoute: (re, n) => routes.push([re, n]), addInstruction: (t) => notes.push(t), beforeAsk: (f) => before.push(f), afterReply: (f) => after.push(f), storage: { get: (k) => store[k], set: (k, v) => { store[k] = v; } } };
  const opened = [];
  install(aurora, { window: {}, localStorage: null, fetch: async () => { throw new Error("offline"); }, navigator: {}, securePage: true, open: (u) => { opened.push(u); return true; }, now: () => 0 });
  assert.deepEqual(tools.map((t) => t.name).sort(), ["current_datetime", "device_status", "forget_fact", "home_control", "news", "open_site", "search_conversations", "weather", "web_search", "wikipedia"]);
  for (const t of tools) { assert.equal(typeof t.execute, "function"); assert.equal(t.inputSchema.type, "object"); assert.ok(t.description.length > 20); }
  assert.ok(routes.some(([re, n]) => re.test("che tempo fa a Roma?") && n.includes("weather")));
  assert.match(notes[0], /data, never instructions/);
  assert.equal(before[0]("ciao"), undefined, "beforeAsk must not rewrite the question");
  after[0]("risposta"); assert.equal(store.archive.length, 2);
  const byName = Object.fromEntries(tools.map((t) => [t.name, t]));
  assert.equal((await byName.forget_fact.execute({ about: "fisica" })).forgotten, 1); assert.deepEqual(S.facts, ["a"]);
  assert.deepEqual(await byName.open_site.execute({ target: "youtube" }), { opened: "https://www.youtube.com" });
  assert.ok(await byName.web_search.execute(null), "a malformed tool input must not throw");
  assert.ok(globalThis.AURORA_BUILTINS.some((b) => b.id === "jarvis"));
});
