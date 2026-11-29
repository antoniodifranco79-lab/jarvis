from __future__ import annotations

import re
import zipfile
from pathlib import Path

from . import ToolContext
from .base import ToolRegistry, ToolResult

MAX_READ = 20_000


def resolve_in(root: Path, path: str) -> Path:
    """Resolve ``path`` inside ``root``; refuse anything that escapes it (``..``, absolute paths, symlinks)."""
    root = root.resolve()
    candidate = Path(path).expanduser()
    target = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if target != root and root not in target.parents:
        raise PermissionError(f"'{path}' is outside the workspace {root}")
    return target


def extract_text(target: Path) -> str:
    """Text of a workspace file: plain text, PDF (needs ``pypdf``) or Word ``.docx`` (standard library)."""
    suffix = target.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("reading PDFs needs pypdf: pip install pypdf") from exc
        reader = PdfReader(str(target))
        pages = []
        for number, page in enumerate(reader.pages, 1):
            pages.append(f"[page {number}]\n{page.extract_text() or ''}")
            if sum(len(p) for p in pages) > MAX_READ:
                break
        return "\n\n".join(pages)
    if suffix == ".docx":
        with zipfile.ZipFile(target) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return target.read_text(encoding="utf-8", errors="replace")


def register(registry: ToolRegistry, ctx: ToolContext) -> None:
    root = ctx.settings.workspace

    @registry.tool()
    def list_files(path: str = ".") -> dict:
        """List files and folders inside Jarvis' workspace (the only directory file tools can touch).
        Call it when the user asks what files exist, or before reading/writing to check names.

        Args:
            path: Folder relative to the workspace root.
        """
        target = resolve_in(root, path)
        if not target.exists():
            return {"path": path, "exists": False}
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        return {
            "workspace": str(root),
            "path": path,
            "entries": [
                {
                    "name": p.name,
                    "type": "dir" if p.is_dir() else "file",
                    "size": p.stat().st_size if p.is_file() else None,
                }
                for p in entries[:200]
            ],
        }

    @registry.tool()
    def read_file(path: str) -> ToolResult:
        """Read a file from the workspace: text, Markdown, PDF or Word (.docx). Call it when the user asks to open,
        read, summarise, explain or quiz them on a file (notes, slides exported to PDF, textbook chapters).

        Args:
            path: File path relative to the workspace root.
        """
        target = resolve_in(root, path)
        if not target.is_file():
            return ToolResult.error(f"No such file: {path}")
        text = extract_text(target)
        if len(text) > MAX_READ:
            text = text[:MAX_READ] + f"\n… [truncated, {len(text) - MAX_READ} more characters]"
        return ToolResult(text)

    @registry.tool()
    def write_file(path: str, content: str, append: bool = False) -> str:
        """Create or overwrite a text file in the workspace (notes, lists, drafts, scripts). Call it when the
        user asks you to save, write down, note, draft, or append something to a file.

        Args:
            path: File path relative to the workspace root; folders are created as needed.
            content: The full text to write.
            append: True to add to the end of an existing file instead of replacing it.
        """
        target = resolve_in(root, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a" if append else "w", encoding="utf-8") as fh:
            fh.write(content)
        return f"{'Appended to' if append else 'Wrote'} {target.relative_to(root.resolve())} ({len(content)} characters)."
