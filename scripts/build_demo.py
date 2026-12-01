"""Build the demo edition of Aurora (web/aurora-demo.html) from the owner's page (web/aurora-claude.html).

The demo edition is the one other students can try: oral-exam training for the Italian maturita, 18+ only, with no
trading, no camera that keeps watching, no code execution, no self-changes, no Telegram messages or calls, and none of
the owner's names, contacts or cloud ids in the source. The page switches all of that on its EDITION constant; this
script flips the constant and blanks the owner-specific strings, failing loudly if any anchor is missing.

    python scripts/build_demo.py            # write web/aurora-demo.html
    python scripts/build_demo.py --check    # fail if web/aurora-demo.html is out of date
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "aurora-claude.html"
OUT = ROOT / "web" / "aurora-demo.html"

# (text in the owner's page, text in the demo edition); each must occur exactly once
REPLACEMENTS = [
    ('const EDITION = "personal";', 'const EDITION = "demo";'),
    ("<title>Aurora</title>", "<title>Aurora · Orale di maturità</title>"),
    ('ENV_ID = "env_01CYzDZ5C5GCBDmcCsFXBZ1y"', 'ENV_ID = ""'),
    ('AURORA_URL = "https://claude.ai/artifact/QTrMVBR9QqX5zX5qXpumFW"', 'AURORA_URL = ""'),
    ('(app.isOwner ? "leonardo_di_franco" : "")', '""'),
    ('placeholder="per esempio Antonio"', 'placeholder="per esempio Giulia"'),
]

# strings that must not survive in the demo edition
FORBIDDEN = ["env_01", "QTrMVBR9QqX5zX5qXpumFW", "leonardo", "Antonio", 'EDITION = "personal"']


def build() -> str:
    text = SRC.read_text(encoding="utf-8")
    for old, new in REPLACEMENTS:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"build_demo: expected exactly one {old!r} in {SRC.name}, found {count}")
        text = text.replace(old, new)
    left = [s for s in FORBIDDEN if s in text]
    if left:
        raise SystemExit(f"build_demo: owner data left in the demo edition: {left}")
    return text


def main() -> int:
    text = build()
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("web/aurora-demo.html is out of date: run python scripts/build_demo.py")
            return 1
        print("web/aurora-demo.html is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
