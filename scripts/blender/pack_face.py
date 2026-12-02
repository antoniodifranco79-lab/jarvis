"""Pack Aurora's Blender frames into one image and put it inside the page.

    python scripts/blender/pack_face.py RENDER_DIR

RENDER_DIR holds f0.png ... f5.png from aurora_face.py (mouth closed, a third, two thirds and fully open; eyes half
shut and shut), 512x640 with a transparent background. They are scaled to 400x500, placed side by side in one WebP
with alpha, saved as web/aurora-face.webp and embedded in web/aurora-claude.html as window.AURORA_FACE, so the page
keeps working as a single file inside Claude. Needs Pillow.
"""

from __future__ import annotations

import base64
import io
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "web" / "aurora-claude.html"
OUT = ROOT / "web" / "aurora-face.webp"
FRAMES, W, H = 6, 400, 500


def main() -> int:
    src = Path(sys.argv[1])
    frames = [Image.open(src / f"f{i}.png").convert("RGBA").resize((W, H), Image.LANCZOS) for i in range(FRAMES)]
    sheet = Image.new("RGBA", (W * FRAMES, H), (0, 0, 0, 0))
    for i, im in enumerate(frames):
        sheet.paste(im, (W * i, 0))
    buf = io.BytesIO()
    sheet.save(buf, "WEBP", quality=82, method=6, alpha_quality=90)
    OUT.write_bytes(buf.getvalue())
    uri = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    page = PAGE.read_text(encoding="utf-8")
    tag = f'<script id="auroraFace">window.AURORA_FACE = "{uri}";</script>'
    page, n = re.subn(r'<script id="auroraFace">.*?</script>', lambda _: tag, page, flags=re.S)
    if n != 1:
        raise SystemExit("pack_face: the page has no <script id=\"auroraFace\"> placeholder")
    PAGE.write_text(page, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(buf.getvalue()) // 1024} KB) and embedded it in {PAGE.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
