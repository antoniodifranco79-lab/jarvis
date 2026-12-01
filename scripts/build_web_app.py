"""Build the installable Aurora web app (web/index.html) from the page that runs inside Claude.

web/aurora-claude.html is the single source: inside Claude it gets its runtime from the artifact viewer;
as a standalone app (tablet, phone, computer: "Add to Home screen" / "Install app") web/aurora-shim.js
provides the same runtime on plain web APIs (Gemini or Claude as the brain, browser speech, local storage).

    python scripts/build_web_app.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

HEAD = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#060708">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; img-src 'self' data: blob:; media-src 'self' blob: mediastream:; connect-src 'self' https://generativelanguage.googleapis.com https://api.anthropic.com https://api.duckduckgo.com https://it.wikipedia.org https://en.wikipedia.org https://geocoding-api.open-meteo.com https://api.open-meteo.com https://*.ui.nabu.casa http://localhost:* http://127.0.0.1:* https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; worker-src 'self' blob: https://cdnjs.cloudflare.com; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Aurora">
<meta name="description" content="Aurora, sistema di studio a voce: spiega, interroga, disegna schemi e mappe 3D, crea flashcard.">
<link rel="manifest" href="manifest.json">
<link rel="icon" href="aurora-192.png" type="image/png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<style>html,body{margin:0;background:#060708}:root{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}[hidden]{display:none!important}</style>
<script src="aurora-shim.js"></script>
<script src="aurora-jarvis.js"></script>
</head>
<body>
"""

TAIL = """
<script>
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
</script>
</body>
</html>
"""

# Places where the page names Claude's runtime; as an app the brain is whatever the user picked.
PATCHES = [
    (
        '$("pCore").textContent = `Claude · ${',
        '$("pCore").textContent = `${window.claude.brainName ? window.claude.brainName() : "Claude"} · ${',
    ),
    (
        '$("pCore").textContent = "Claude · " +',
        '$("pCore").textContent = (window.claude.brainName ? window.claude.brainName() : "Claude") + " · " +',
    ),
    (
        "Non ho il permesso di usare Claude da questa pagina: consentilo nelle autorizzazioni dell'artifact.",
        "Manca la chiave del cervello: aprila in Impostazioni, Cervello e chiavi.",
    ),
    (
        '<div class="row"><h2>Impostazioni</h2><button class="btn" type="button" id="closeSet">Chiudi</button></div>',
        '<div class="row"><h2>Impostazioni</h2><button class="btn" type="button" id="closeSet">Chiudi</button></div>\n'
        '  <div class="row" style="justify-content:flex-start"><button class="btn primary" type="button" '
        'onclick="window.auroraBrainSetup && window.auroraBrainSetup()">Cervello e chiavi</button></div>',
    ),
]


def build() -> Path:
    page = (WEB / "aurora-claude.html").read_text(encoding="utf-8")
    for old, new in PATCHES:
        if old not in page:
            raise SystemExit(f"patch target not found: {old[:70]}")
        page = page.replace(old, new)
    out = WEB / "index.html"
    out.write_text(HEAD + page + TAIL, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(f"wrote {build().relative_to(ROOT)}")
