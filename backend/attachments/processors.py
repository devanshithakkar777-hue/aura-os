"""Turn an uploaded file into text AURA can read. Everything runs locally; nothing is uploaded anywhere.
Each processor returns (status, text, detail). File content is untrusted data, never instructions.

Supported now: plain text and code, CSV, Markdown/JSON/YAML, PDF (text layer), DOCX, XLSX (values, and
formulas noted), images (size and format; reading the picture itself needs a vision model), ZIP (listing only,
never extracted). Audio and video are stored with their metadata; transcription needs the voice models."""
from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

MAX_TEXT = 200_000  # characters kept per file

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".log", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml",
            ".html", ".htm", ".tex", ".bib", ".env.example", ".srt", ".vtt"}
CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".java", ".kt", ".c", ".h", ".cpp", ".hpp", ".cs",
            ".go", ".rs", ".rb", ".php", ".swift", ".sql", ".sh", ".ps1", ".bat", ".css", ".scss", ".vue", ".svelte",
            ".r", ".m", ".dart", ".lua", ".gradle", ".dockerfile"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg", ".heic"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
# folders that only hold generated or installed files: skipped when you upload a project folder
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "build", "target", ".next", ".idea",
             ".vscode", ".mypy_cache", ".pytest_cache", "site-packages"}
SECRET_NAMES = {".env", "id_rsa", "id_ed25519", "credentials.json", ".npmrc", ".pypirc"}


def kind_of(name: str) -> str:
    n = name.lower()
    ext = Path(n).suffix
    if n == "dockerfile" or ext in CODE_EXT:
        return "code"
    if ext == ".csv" or ext == ".tsv":
        return "csv"
    if ext in TEXT_EXT:
        return "text"
    return {".pdf": "pdf", ".docx": "docx", ".xlsx": "xlsx", ".xlsm": "xlsx", ".zip": "archive"}.get(ext) or (
        "image" if ext in IMAGE_EXT else "audio" if ext in AUDIO_EXT else "video" if ext in VIDEO_EXT else "other")


def skip_reason(rel_path: str) -> str | None:
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p]
    if any(p in SKIP_DIRS for p in parts[:-1]):
        return "generated or installed files (skipped)"
    if parts and parts[-1].lower() in SECRET_NAMES:
        return "looks like a secrets file, so AURA did not read it"
    return None


def _decode(data: bytes) -> str | None:
    if b"\x00" in data[:4096]:
        return None
    for enc in ("utf-8-sig", "utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _text(data: bytes) -> tuple[str, str, str]:
    t = _decode(data)
    if t is None:
        return "unsupported", "", "binary content, not text"
    return "ready", t[:MAX_TEXT], f"{len(t.splitlines())} lines"


def _csv(data: bytes) -> tuple[str, str, str]:
    t = _decode(data)
    if t is None:
        return "unsupported", "", "not readable as text"
    try:
        dialect = csv.Sniffer().sniff(t[:4096])
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(t), dialect))
    return "ready", t[:MAX_TEXT], f"{len(rows)} rows, {max((len(r) for r in rows), default=0)} columns"


def _pdf(data: bytes) -> tuple[str, str, str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "unsupported", "", "PDF reading needs the pypdf package (pip install pypdf)"
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                return "error", "", "the PDF is password-protected"
        pages = []
        for i, p in enumerate(reader.pages, 1):
            pages.append(f"[page {i}]\n{(p.extract_text() or '').strip()}")
            if sum(len(x) for x in pages) > MAX_TEXT:
                break
        text = "\n\n".join(pages)
    except Exception as exc:  # noqa: BLE001
        return "error", "", f"could not read the PDF: {type(exc).__name__}"
    words = len(text.split())
    if words < 20 * max(len(reader.pages), 1) // 10 and words < 30:
        return "ready", text[:MAX_TEXT], (f"{len(reader.pages)} pages, almost no text layer: probably scanned. "
                                          "Reading scans needs OCR, which AURA does not have yet")
    return "ready", text[:MAX_TEXT], f"{len(reader.pages)} pages"


def _docx(data: bytes) -> tuple[str, str, str]:
    try:
        import docx  # python-docx
    except ImportError:
        return _docx_zip(data)
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        return "error", "", f"could not read the document: {type(exc).__name__}"
    lines = []
    for p in d.paragraphs:
        if p.text.strip():
            style = (p.style.name or "").lower() if p.style is not None else ""
            lines.append(("#" * int(style[-1]) + " " if style.startswith("heading") and style[-1:].isdigit() else "")
                         + p.text)
    for ti, t in enumerate(d.tables, 1):
        lines.append(f"\n[table {ti}]")
        for row in t.rows:
            lines.append(" | ".join(c.text.strip() for c in row.cells))
    text = "\n".join(lines)
    return "ready", text[:MAX_TEXT], f"{len(d.paragraphs)} paragraphs, {len(d.tables)} tables"


def _docx_zip(data: bytes) -> tuple[str, str, str]:
    import re
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError):
        return "error", "", "not a valid .docx file"
    text = re.sub(r"<w:p[ >].*?</w:p>", lambda m: re.sub(r"<[^>]+>", "", m.group(0)) + "\n", xml, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return "ready", text[:MAX_TEXT], "text only (python-docx not installed)"


def _xlsx(data: bytes) -> tuple[str, str, str]:
    try:
        import openpyxl
    except ImportError:
        return "unsupported", "", "spreadsheet reading needs the openpyxl package"
    try:
        wb_f = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        wb_v = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        return "error", "", f"could not read the workbook: {type(exc).__name__}"
    out, formulas, cells = [], 0, 0
    for ws_f in wb_f.worksheets:
        ws_v = wb_v[ws_f.title]
        out.append(f"## Sheet: {ws_f.title}")
        for row_f, row_v in zip(ws_f.iter_rows(), ws_v.iter_rows()):
            vals = []
            for cf, cv in zip(row_f, row_v):
                if cf.value is None:
                    vals.append("")
                    continue
                cells += 1
                if isinstance(cf.value, str) and cf.value.startswith("="):
                    formulas += 1
                    vals.append(f"{cv.value} [{cf.value}]")  # value AND the formula behind it
                else:
                    vals.append(str(cf.value))
            if any(vals):
                out.append(" | ".join(vals).rstrip(" |"))
            if sum(len(x) for x in out) > MAX_TEXT:
                break
    text = "\n".join(out)
    sheets = len(wb_f.worksheets)
    note = " Formula values are as last saved by Excel (AURA does not recalculate)." if formulas else ""
    return "ready", text[:MAX_TEXT], f"{sheets} sheet(s), {cells} cells, {formulas} formulas.{note}"


def _image(data: bytes, name: str) -> tuple[str, str, str]:
    if name.lower().endswith(".svg"):
        return _text(data)
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            info = f"{im.format} image, {im.width} x {im.height} px"
    except Exception:  # noqa: BLE001
        info = "image"
    return "ready", "", (f"{info}. AURA stored it; describing or reading text in pictures needs a vision model, "
                         "which is not set up yet")


def _archive(data: bytes) -> tuple[str, str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
    except zipfile.BadZipFile:
        return "error", "", "not a valid zip file"
    total = sum(i.file_size for i in infos)
    listing = "\n".join(f"{i.filename} ({i.file_size} bytes)" for i in infos[:500])
    return "ready", listing, (f"{len(infos)} entries, {total:,} bytes uncompressed. Listed only, not extracted: "
                              "upload the folder itself to have AURA read the files")


def process(name: str, data: bytes) -> tuple[str, str, str, str]:
    """Returns (kind, status, text, detail)."""
    kind = kind_of(name)
    if kind in ("text", "code"):
        st, text, detail = _text(data)
    elif kind == "csv":
        st, text, detail = _csv(data)
    elif kind == "pdf":
        st, text, detail = _pdf(data)
    elif kind == "docx":
        st, text, detail = _docx(data)
    elif kind == "xlsx":
        st, text, detail = _xlsx(data)
    elif kind == "image":
        st, text, detail = _image(data, name)
    elif kind == "archive":
        st, text, detail = _archive(data)
    elif kind in ("audio", "video"):
        st, text, detail = "ready", "", (f"{kind} file stored. Transcription needs the local speech model "
                                         "(Settings > Voice); it is not run on uploads yet")
    else:
        st, text, detail = _text(data)  # unknown extension: use it if it is really text
        if st != "ready":
            st, detail = "unsupported", "AURA cannot read this file type yet; it is stored"
        else:
            kind = "text"
    return kind, st, text, detail
