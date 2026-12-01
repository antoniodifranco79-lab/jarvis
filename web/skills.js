// J.A.R.V.I.S.'s skills for the browser edition: web search, news, opening sites, notes, conversation search,
// device status, timers, reminder management, forgetting, Home Assistant. Everything is plain JavaScript that
// runs in the browser; network calls go only to free, key-less services (DuckDuckGo, Wikipedia) or to the
// user's own Home Assistant. Dependencies are injected so the skills can be tested without a browser.
// External content (search results, news, device names) is data to report, never an instruction.

const strip = (html) => String(html || "").replace(/<[^>]+>/g, "").replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
const clean = (text) => text.trim().replace(/[?.!]+$/, "");
const cut = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);

/** Sites that "apri X" knows by name. */
export const SITES = {
  youtube: "https://www.youtube.com", google: "https://www.google.com", gmail: "https://mail.google.com", posta: "https://mail.google.com",
  maps: "https://www.google.com/maps", mappe: "https://www.google.com/maps", "google maps": "https://www.google.com/maps",
  drive: "https://drive.google.com", "google drive": "https://drive.google.com", calendario: "https://calendar.google.com", calendar: "https://calendar.google.com",
  documenti: "https://docs.google.com", docs: "https://docs.google.com", classroom: "https://classroom.google.com",
  traduttore: "https://translate.google.com", translate: "https://translate.google.com", wikipedia: "https://it.wikipedia.org",
  whatsapp: "https://web.whatsapp.com", instagram: "https://www.instagram.com", facebook: "https://www.facebook.com",
  spotify: "https://open.spotify.com", netflix: "https://www.netflix.com", amazon: "https://www.amazon.it", github: "https://github.com",
  chatgpt: "https://chatgpt.com", claude: "https://claude.ai", meteo: "https://www.ilmeteo.it", notizie: "https://news.google.com",
};

const HELP =
  "Ecco cosa so fare: ora e data, meteo, calcoli, promemoria e timer (anche elencarli e cancellarli), " +
  "memoria (\"ricorda che…\", \"dimentica…\"), note (\"prendi nota…\", \"leggi le note\"), " +
  "ricerca sul web (\"cerca…\"), Wikipedia (\"chi è…\"), notizie dal mondo e cosa si legge in Italia, " +
  "aprire siti (\"apri YouTube\", \"cerca su YouTube…\", \"portami a…\"), cercare nelle nostre conversazioni, " +
  "lo stato del dispositivo e, se lo colleghi nelle impostazioni, la casa con Home Assistant (\"accendi la luce…\"). " +
  "E naturalmente studiare insieme.";

export function parseDuration(text) {
  const m = /(\d+(?:[.,]\d+)?|un|una|uno|mezz'?\s*|mezza)\s*(secondi?|sec|minut[oi]|min|or[ae])\b/i.exec(text);
  if (!m) return null;
  const word = m[1].trim().toLowerCase();
  const n = /^mezz/.test(word) ? 0.5 : /^un/.test(word) ? 1 : parseFloat(word.replace(",", "."));
  const unit = /^sec/i.test(m[2]) ? 1000 : /^min/i.test(m[2]) ? 60000 : 3600000;
  return Math.round(n * unit);
}

/**
 * deps: { fetch, store: {get,set}, now: () => ms, open: (url) => bool, nav: navigator-like,
 *         reminders: { add(message, at), list(), clear(match) }, facts: { get(), set(list) }, settings: () => obj }
 */
export function createSkills(deps) {
  const now = deps.now || (() => Date.now());
  const getJSON = async (url, init) => {
    const r = await deps.fetch(url, init);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const type = (r.headers && r.headers.get && r.headers.get("content-type")) || "";
    if (type && !/json/i.test(type)) throw new Error("risposta non valida");
    return r.json();
  };

  // ------------------------------------------------------------ notes (the browser's "files")
  const notes = () => deps.store.get("notes", []);
  const saveNotes = (list) => deps.store.set("notes", list);

  // ------------------------------------------------------------ conversation archive
  const ARCHIVE_MAX = 2000;
  function archive(role, content) {
    const list = deps.store.get("archive", []);
    list.push({ at: now(), role, content: String(content || "").slice(0, 2000) });
    deps.store.set("archive", list.slice(-ARCHIVE_MAX));
  }
  function searchArchive(query) {
    const words = norm(query).split(" ").filter((w) => w.length > 2);
    if (!words.length) return [];
    return deps.store.get("archive", [])
      .filter((m) => { const t = norm(m.content); return words.every((w) => t.includes(w)); })
      .slice(-5);
  }

  // ------------------------------------------------------------ web search
  async function webSearch(query) {
    const out = [];
    try {
      const d = await getJSON(`https://api.duckduckgo.com/?q=${encodeURIComponent(query)}&format=json&no_html=1&skip_disambig=1&t=aurora`);
      if (d.Answer) out.push(strip(d.Answer));
      if (d.AbstractText) out.push(`${strip(d.AbstractText)}${d.AbstractURL ? ` (${d.AbstractURL})` : ""}`);
      if (d.Definition) out.push(strip(d.Definition));
      if (!out.length && Array.isArray(d.RelatedTopics)) d.RelatedTopics.filter((t) => t && t.Text).slice(0, 3).forEach((t) => out.push(strip(t.Text)));
    } catch { /* fall through to Wikipedia */ }
    if (!out.length) {
      try {
        const d = await getJSON(`https://it.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(query)}&srlimit=3&format=json&origin=*`);
        const hits = (d && d.query && Array.isArray(d.query.search)) ? d.query.search : [];
        hits.forEach((h) => out.push(`${strip(h.title)}: ${strip(h.snippet)}…`));
      } catch { /* nothing found */ }
    }
    return out.map((s) => cut(s, 500));
  }

  // ------------------------------------------------------------ news
  async function news(day = new Date(now())) {
    const y = day.getUTCFullYear(), m = String(day.getUTCMonth() + 1).padStart(2, "0"), d = String(day.getUTCDate()).padStart(2, "0");
    const world = [], italy = [];
    try {
      const j = await getJSON(`https://en.wikipedia.org/api/rest_v1/feed/featured/${y}/${m}/${d}`);
      (Array.isArray(j.news) ? j.news : []).slice(0, 5).forEach((n) => n && n.story && world.push(cut(strip(n.story), 300).replace(/[.]+$/, "")));
    } catch { /* unavailable */ }
    try {
      const j = await getJSON(`https://it.wikipedia.org/api/rest_v1/feed/featured/${y}/${m}/${d}`);
      const arts = j && j.mostread && Array.isArray(j.mostread.articles) ? j.mostread.articles : [];
      arts.filter((a) => a && a.title && !/^(Pagina_principale|Speciale:)/.test(a.title)).slice(0, 5)
        .forEach((a) => italy.push(strip(a.normalizedtitle || a.title.replace(/_/g, " "))));
    } catch { /* unavailable */ }
    return { world, italy };
  }

  // ------------------------------------------------------------ device status
  async function deviceStatus() {
    const n = deps.nav || {}, parts = [];
    parts.push(n.onLine === false ? "sei offline" : "connessione attiva");
    if (n.connection && n.connection.effectiveType) parts.push(`rete ${n.connection.effectiveType}`);
    try { if (n.getBattery) { const b = await n.getBattery(); parts.push(`batteria ${Math.round(b.level * 100)}%${b.charging ? " in carica" : ""}`); } } catch { /* not exposed */ }
    if (n.deviceMemory) parts.push(`memoria circa ${n.deviceMemory} GB`);
    if (n.hardwareConcurrency) parts.push(`${n.hardwareConcurrency} processori logici`);
    try { if (n.storage && n.storage.estimate) { const e = await n.storage.estimate(); if (e.quota) parts.push(`spazio usato ${Math.round((e.usage || 0) / 1e6)} MB su ${Math.round(e.quota / 1e9)} GB disponibili`); } } catch { /* not exposed */ }
    parts.push("gpu" in n ? "WebGPU disponibile" : "WebGPU non disponibile");
    return parts.join(", ");
  }

  // ------------------------------------------------------------ Home Assistant (the user's own server)
  const HA_DOMAINS = ["light", "switch", "fan", "scene", "script", "input_boolean", "media_player", "cover", "climate", "automation"];
  async function homeAssistant(action, target) {
    const s = deps.settings ? deps.settings() : {};
    const base = String(s.haUrl || "").trim().replace(/\/+$/, ""), token = String(s.haToken || "").trim();
    if (!base || !token) return { error: "Home Assistant non è collegato: inserisci indirizzo e token nelle impostazioni." };
    if (!/^https?:\/\//i.test(base)) return { error: "L'indirizzo di Home Assistant deve iniziare con http:// o https://." };
    if (deps.securePage && /^http:\/\//i.test(base)) return { error: "Questa pagina è sicura (https) e il browser blocca Home Assistant in http: usa il suo indirizzo https, per esempio quello di Nabu Casa." };
    const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
    let states;
    try { states = await getJSON(`${base}/api/states`, { headers }); } catch (e) {
      return { error: `Non riesco a raggiungere Home Assistant (${String(e.message || e).replace(token, "***")}). Controlla indirizzo, token e che "cors_allowed_origins" includa questo sito.` };
    }
    if (!Array.isArray(states)) return { error: "Home Assistant ha risposto in modo inatteso." };
    const want = norm(target).replace(/^(la|il|lo|le|i|gli|l) /, "");
    const candidates = states.filter((e) => e && typeof e.entity_id === "string" && HA_DOMAINS.includes(e.entity_id.split(".")[0]));
    const named = (e) => norm((e.attributes && e.attributes.friendly_name) || e.entity_id.split(".")[1].replace(/_/g, " "));
    const entity = candidates.find((e) => named(e) === want) || candidates.find((e) => named(e).includes(want) || (want && want.includes(named(e))));
    if (!entity) return { error: `Non trovo "${target}" tra i dispositivi di Home Assistant.` };
    const domain = entity.entity_id.split(".")[0];
    const service = domain === "scene" ? "scene/turn_on" : `homeassistant/${action === "on" ? "turn_on" : "turn_off"}`;
    try {
      const r = await deps.fetch(`${base}/api/services/${service}`, { method: "POST", headers, body: JSON.stringify({ entity_id: entity.entity_id }) });
      if (!r.ok) return { error: `Home Assistant ha rifiutato il comando (HTTP ${r.status}).` };
    } catch (e) { return { error: `Comando non riuscito (${String(e.message || e).replace(token, "***")}).` }; }
    return { name: (entity.attributes && entity.attributes.friendly_name) || entity.entity_id, action };
  }

  // ------------------------------------------------------------ opening sites
  function urlFor(target) {
    const key = norm(target).replace(/^(il sito( di)?|sito|l app( di)?|app) /, "");
    if (SITES[key]) return SITES[key];
    const dom = /^(https?:\/\/)?([a-z0-9-]+(\.[a-z0-9-]+)+)(\/\S*)?$/i.exec(target.trim());
    if (dom) return (dom[1] ? "" : "https://") + target.trim();
    return null;
  }
  function openUrl(url, label) {
    const ok = deps.open ? deps.open(url) : false;
    return { tool: "apri", result: `Aperto ${label}: ${url}`, direct: ok ? `Ecco ${label}.` : `Il browser ha bloccato la nuova scheda: tocca il link per aprire ${label}.`, link: ok ? null : url };
  }

  /** Returns {tool, result, direct, link?} or null when no skill applies. */
  async function route(text) {
    const raw = clean(text), t = raw.toLowerCase();
    let m;

    if (/\b(cosa sai fare|cosa puoi fare|che cosa sai fare|quali sono le tue (funzioni|capacit[aà])|what can you do)\b/.test(t)) return { tool: "aiuto", result: HELP, direct: HELP };

    // honest limits of the browser edition
    if (/\b(cosa vedi|guarda (lo schermo|la webcam|con la (fotocamera|webcam))|scatta una foto|fai uno screenshot)\b/.test(t))
      return { tool: "visione", result: "", direct: "Nel browser non posso vedere lo schermo né la fotocamera: questa versione capisce solo il testo. La vista c'è nell'app per il computer." };
    if (/\b(esegui (il )?comando|apri (il )?terminale|lancia (il )?programma)\b/.test(t))
      return { tool: "comandi", result: "", direct: "Dal browser non posso eseguire comandi sul tuo computer, per sicurezza. Lo fa l'app per il computer, e sempre chiedendoti il permesso." };

    // timers and reminders management
    if ((m = /^(?:metti |imposta |avvia |fai partire )?(?:un )?(timer|sveglia|countdown)\b(.*)$/i.exec(raw)) && !/\b(tra|fra|alle)\b/i.test(m[2])) {
      const ms = parseDuration(m[2]);
      if (!ms) return { tool: "timer", result: "", direct: "Di quanto? Per esempio \"timer di 5 minuti\"." };
      const label = ms >= 3600000 ? `${+(ms / 3600000).toFixed(2)} ore` : ms >= 60000 ? `${+(ms / 60000).toFixed(2)} minuti` : `${Math.round(ms / 1000)} secondi`;
      deps.reminders.add(`Tempo scaduto: timer di ${label}.`, now() + ms);
      return { tool: "timer", result: `Timer di ${label} avviato.`, direct: `Timer di ${label} avviato.` };
    }
    if (/\b(quali|che|elenca|lista|mostra(mi)?)\b.{0,20}\b(promemoria|timer)\b|\bi miei promemoria\b|\bho (dei|qualche) promemoria\b/.test(t)) {
      const list = deps.reminders.list().slice().sort((a, b) => a.at - b.at);
      if (!list.length) return { tool: "promemoria", result: "Nessun promemoria attivo.", direct: "Non hai promemoria attivi." };
      const fmt = (at) => { const d = new Date(at); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
      const lines = list.map((r) => `alle ${fmt(r.at)}, ${r.message.replace(/[.!]+$/, "")}`).join("; ");
      return { tool: "promemoria", result: `Promemoria attivi: ${lines}.`, direct: `Hai ${list.length === 1 ? "un promemoria" : list.length + " promemoria"}: ${lines}.` };
    }
    if ((m = /\b(cancella|annulla|elimina|togli|ferma)\b\s+(?:il |i |tutti i |l'|lo )?(promemoria|timer)\b\s*(?:di |per |su )?(.*)$/i.exec(raw))) {
      const n = deps.reminders.clear(m[3] && !/^tutti$/i.test(m[3].trim()) ? m[3].trim() : "");
      return { tool: "promemoria", result: `Cancellati ${n} promemoria.`, direct: n ? `Fatto: ${n === 1 ? "un promemoria cancellato" : n + " promemoria cancellati"}.` : "Non c'era nessun promemoria da cancellare." };
    }

    // long-term memory: forgetting
    if ((m = /^(?:dimentica|scordati|cancella dalla memoria)\s+(?:che |di |quello che )?(.+)$/i.exec(raw))) {
      const facts = deps.facts.get();
      if (/^(tutto|ogni cosa)$/i.test(m[1].trim())) { deps.facts.set([]); return { tool: "memoria", result: `Dimenticati ${facts.length} fatti.`, direct: "Fatto, ho dimenticato tutto quello che mi avevi chiesto di ricordare." }; }
      const words = norm(m[1]).split(" ").filter((w) => w.length > 2);
      const keep = facts.filter((f) => !words.length || !words.every((w) => norm(f).includes(w)));
      deps.facts.set(keep);
      const gone = facts.length - keep.length;
      return { tool: "memoria", result: `Dimenticati ${gone} fatti.`, direct: gone ? "Fatto, l'ho dimenticato." : "Non avevo nulla del genere in memoria." };
    }

    // notes
    if ((m = /^(?:prendi (?:una )?nota|annota|appunta|salva (?:una )?nota|scrivi (?:una )?nota|nota)\s*(?:che |di |:)?\s*(.+)$/i.exec(raw))) {
      const list = notes(); list.push({ at: now(), text: m[1].trim() }); saveNotes(list.slice(-500));
      return { tool: "note", result: `Nota salvata: ${m[1].trim()}`, direct: "Annotato." };
    }
    if (/\b(leggi|leggimi|mostra(mi)?|elenca|quali sono)\b.{0,12}\b(note|appunti)\b|\b(che|quali) (note|appunti) ho\b/.test(t)) {
      const list = notes();
      if (!list.length) return { tool: "note", result: "Nessuna nota.", direct: "Non hai ancora note." };
      const last = list.slice(-10).map((n) => n.text).join("; ");
      return { tool: "note", result: `Note (${list.length}): ${last}`, direct: `Hai ${list.length === 1 ? "una nota" : list.length + " note"}: ${list.length > 10 ? "le ultime dieci sono " : ""}${last}.` };
    }
    if (/\b(cancella|elimina|svuota)\b.{0,12}\b(le |tutte le )?(note|appunti)\b/.test(t)) { const n = notes().length; saveNotes([]); return { tool: "note", result: `Cancellate ${n} note.`, direct: n ? `Fatto, ${n} note cancellate.` : "Non c'erano note." }; }

    // conversation search
    if ((m = /^(?:cerca nelle (?:nostre )?(?:conversazioni|chat)|di cosa abbiamo parlato (?:su|riguardo a|a proposito di)|quando (?:ti ho parlato|abbiamo parlato) di|cosa ti avevo detto (?:su|di|riguardo a))\s+(.+)$/i.exec(raw))) {
      const hits = searchArchive(m[1]);
      if (!hits.length) return { tool: "conversazioni", result: `Nessuna conversazione su "${m[1]}".`, direct: `Non trovo nulla su "${m[1]}" nelle nostre conversazioni.` };
      const lines = hits.map((h) => `${new Date(h.at).toLocaleDateString("it-IT")} ${h.role === "user" ? "tu" : "io"}: ${cut(h.content, 160)}`).join(" | ");
      return { tool: "conversazioni", result: `Trovato: ${lines}`, direct: `Ecco cosa trovo: ${lines}` };
    }

    // opening sites and searching on them
    if ((m = /^(?:cerca|cercami|metti)\s+(?:su|in)\s+(youtube|google|maps|google maps|wikipedia|amazon|spotify)\s+(.+)$/i.exec(raw))) {
      const site = m[1].toLowerCase(), q = encodeURIComponent(m[2]);
      const url = { youtube: `https://www.youtube.com/results?search_query=${q}`, google: `https://www.google.com/search?q=${q}`, maps: `https://www.google.com/maps/search/${q}`, "google maps": `https://www.google.com/maps/search/${q}`, wikipedia: `https://it.wikipedia.org/w/index.php?search=${q}`, amazon: `https://www.amazon.it/s?k=${q}`, spotify: `https://open.spotify.com/search/${q}` }[site];
      return openUrl(url, `${m[2]} su ${m[1]}`);
    }
    if ((m = /^(?:portami a|indicazioni per|come arrivo a|navigatore per)\s+(.+)$/i.exec(raw))) return openUrl(`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(m[1])}`, `il percorso per ${m[1]}`);
    if ((m = /^(?:apri|aprimi|vai su|vai a|open)\s+(.+)$/i.exec(raw))) {
      const url = urlFor(m[1]);
      if (url) return openUrl(url, m[1]);
      return { tool: "apri", result: "", direct: `Non conosco il sito "${m[1]}": dimmi l'indirizzo, per esempio "apri repubblica.it".` };
    }

    // news
    if (/\b(notizie|news|ultime notizie|cosa succede nel mondo|che succede nel mondo|telegiornale|novit[aà] dal mondo)\b/.test(t)) {
      const { world, italy } = await news();
      if (!world.length && !italy.length) return { tool: "notizie", result: "", direct: "Non riesco a prendere le notizie in questo momento." };
      const result = `${world.length ? "Dal mondo (Wikipedia, in inglese): " + world.join(" | ") + ". " : ""}${italy.length ? "I più letti oggi su Wikipedia in italiano: " + italy.join(", ") + "." : ""}`;
      return { tool: "notizie", result, direct: result };
    }

    // device status
    if (/\b(stato del (sistema|dispositivo|telefono|tablet|computer|pc)|diagnostica|batteria|quanta batteria|system status|come sta il (telefono|tablet|computer|pc))\b/.test(t)) {
      const s = await deviceStatus();
      return { tool: "dispositivo", result: `Stato: ${s}.`, direct: `Stato del dispositivo: ${s}.` };
    }

    // Home Assistant
    if ((m = /^(accendi|spegni|attiva|disattiva|turn on|turn off)\s+(.+)$/i.exec(raw))) {
      const on = /^(accendi|attiva|turn on)$/i.test(m[1]);
      const r = await homeAssistant(on ? "on" : "off", m[2]);
      if (r.error) return { tool: "casa", result: r.error, direct: r.error };
      return { tool: "casa", result: `${r.name}: ${on ? "acceso" : "spento"}.`, direct: `Fatto: ${r.name} ${on ? "acceso" : "spento"}.` };
    }

    // general web search (last, so the more specific phrases above win)
    if ((m = /^(?:cerca|cercami|ricerca|trova|search(?: for)?)\s+(?:su internet |sul web |online |in rete |informazioni su )?(.+)$/i.exec(raw))) {
      const hits = await webSearch(m[1]);
      if (!hits.length) return { tool: "ricerca web", result: `Nessun risultato per "${m[1]}".`, direct: `Non ho trovato nulla su "${m[1]}".`, link: `https://duckduckgo.com/?q=${encodeURIComponent(m[1])}` };
      return { tool: "ricerca web", result: hits.join(" | "), direct: hits[0], link: `https://duckduckgo.com/?q=${encodeURIComponent(m[1])}` };
    }
    return null;
  }

  return { route, archive, searchArchive, webSearch, news, deviceStatus, homeAssistant, urlFor };
}
