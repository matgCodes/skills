#!/usr/bin/env python3
"""
convert_document.py - convert a source document to raw Markdown in the PRIVATE zone.

Implements the conversion contract (references/conversion-contract.md):
  - Selects an adapter by file type.
  - For PDFs uses the text-first ladder with two configurable per-page floors:
        hard_empty_floor_chars_per_page = 25 (default)  -> OCR (assume scanned)
        ocr_floor_chars_per_page        = 80 (default)  -> OCR (sparse, low trust)
  - Records all conversion-contract fields (text_origin, ocr_used, ocr_pages,
    confidence, requires_review, source_hash, known_conversion_warnings, ...).
  - Writes raw Markdown ONLY to the PRIVATE zone (plan.private.raw_markdown).
  - Writes a conversion-meta sidecar to plan.private.conversion_meta_private.
  - Never writes to the safe-to-send zone. That zone is populated by sanitize/
    canonicalize/report scripts AFTER the privacy layer runs.

v1 backends (local, no installs required on this host):
  pdftotext (poppler)    PDF text-layer extraction
  pdftoppm  (poppler)    PDF -> PNG rasterization (used only when OCR routes a page)
  pdfinfo   (poppler)    PDF page count (best-effort; falls back to form-feed count)
  tesseract              OCR for scanned pages and standalone images
  soffice  (LibreOffice) DOCX/PPTX/XLSX -> HTML (then minimal HTML->Markdown)
  openpyxl (Python)      multi-sheet XLSX -> Markdown tables (when present)
  direct text reader     CSV / TSV / JSON / XML / HTML / TXT / MD

OCR text is lower-trust by default (confidence=medium, requires_review=True).
If a required tool is missing for the chosen path, conversion FAILS LOUD (rc=2)
rather than emitting partial output that could be mistaken for a clean conversion.

Stdout policy:
  --json emits PRIVATE metadata (source_path, source_hash, real filename, full
  conversion warnings). Do NOT pipe --json output into cloud-model context, a
  public report, or any safe-to-send artifact. The on-disk sidecar at
  plan.private.conversion_meta_private is also PRIVATE.

Exit codes:
  0  converted (or dry-run resolved)
  2  usage error / required tool missing for chosen path
  3  conversion failed (backend exited non-zero, unreadable source, etc.)
"""

from __future__ import annotations

import argparse
import csv as _csv
import datetime as _dt
import hashlib
import html as _html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple

DEFAULT_OCR_FLOOR = 80
DEFAULT_HARD_EMPTY_FLOOR = 25
PDF_OCR_RENDER_DPI = 200
SOFFICE_TIMEOUT = 120
TESSERACT_TIMEOUT = 120
PDFTOTEXT_TIMEOUT = 60
CSV_ROW_CAP = 10000

PAGE_BREAK = "\x0c"  # pdftotext page separator

EXTENSION_MAP = {
    ".pdf": "pdf",
    ".docx": "docx", ".doc": "doc",
    ".pptx": "pptx", ".ppt": "ppt",
    ".xlsx": "xlsx", ".xls": "xls",
    ".csv": "csv", ".tsv": "tsv",
    ".json": "json",
    ".xml": "xml",
    ".html": "html", ".htm": "html",
    ".txt": "txt", ".md": "md", ".markdown": "md",
    ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".tiff": "image", ".tif": "image", ".bmp": "image",
}


# --- Tool helpers --------------------------------------------------------------

def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def version_of(tool: str) -> str:
    if not have(tool):
        return "absent"
    for args in (["--version"], ["-v"], ["-version"]):
        try:
            r = subprocess.run([tool, *args], capture_output=True, text=True, timeout=5)
            text = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
            line = text.splitlines()[0] if text else ""
            if line:
                return line[:160]
        except Exception:
            continue
    return "unknown"


def detect_file_type(path: Path) -> str:
    return EXTENSION_MAP.get(path.suffix.lower(), "unknown")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def fail(rc: int, msg: str) -> int:
    sys.stderr.write(msg.rstrip() + "\n")
    return rc


# --- Minimal HTML -> Markdown --------------------------------------------------
# Stdlib-only. Covers headings, paragraphs, lists, line breaks, tables, code.
# Known limitations (flagged by callers): nested lists, complex inline formatting,
# colspan/rowspan. Adequate for v1 raw-Markdown drafts; canonicalization is later.

def html_to_markdown(src: str) -> str:
    s = src
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.DOTALL)

    def render_table(m: re.Match) -> str:
        body = m.group(1)
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, flags=re.IGNORECASE | re.DOTALL)
        if not rows:
            return ""
        rendered = []
        first_is_header = "<th" in rows[0].lower()
        for i, row in enumerate(rows):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.IGNORECASE | re.DOTALL)
            cells = [
                re.sub(r"\s+", " ",
                       _html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()
                ).replace("|", r"\|") or " "
                for c in cells
            ]
            rendered.append("| " + " | ".join(cells) + " |")
            if i == 0:
                rendered.append("| " + " | ".join(["---"] * len(cells)) + " |")
        return "\n\n" + "\n".join(rendered) + "\n\n"

    s = re.sub(r"<table[^>]*>(.*?)</table>", render_table, s, flags=re.IGNORECASE | re.DOTALL)

    for level in range(6, 0, -1):
        s = re.sub(rf"<h{level}[^>]*>(.*?)</h{level}>",
                   rf"\n\n{'#' * level} \1\n\n", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<p[^>]*>(.*?)</p>", r"\n\n\1\n\n", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<br\s*/?>", "  \n", s, flags=re.IGNORECASE)
    s = re.sub(r"<li[^>]*>(.*?)</li>", r"- \1\n", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"</?(ul|ol)[^>]*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<a [^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>",
               r"[\2](\1)", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<pre[^>]*>(.*?)</pre>", r"\n\n```\n\1\n```\n\n", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<[^>]+>", "", s)
    s = _html.unescape(s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip() + "\n"


# --- Adapters: each returns (markdown_text, adapter_metadata) -------------------

def _pdftotext_full(src: Path) -> str:
    if not have("pdftotext"):
        raise RuntimeError("pdftotext not installed")
    r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(src), "-"],
                       capture_output=True, text=True, timeout=PDFTOTEXT_TIMEOUT)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext failed: {r.stderr.strip()}")
    return r.stdout


def _pdf_page_count(src: Path, page_text: list[str]) -> int:
    if have("pdfinfo"):
        try:
            r = subprocess.run(["pdfinfo", str(src)],
                               capture_output=True, text=True, timeout=15)
            for line in r.stdout.splitlines():
                if line.lower().startswith("pages:"):
                    return int(line.split(":", 1)[1].strip())
        except Exception:
            pass
    return len(page_text)


def _ocr_pdf_page(src: Path, page_num: int) -> str:
    if not have("pdftoppm"):
        raise RuntimeError("pdftoppm required for OCR fallback (not installed)")
    if not have("tesseract"):
        raise RuntimeError("tesseract required for OCR fallback (not installed)")
    with tempfile.TemporaryDirectory(prefix="dmi_ocr_") as td:
        prefix = os.path.join(td, "page")
        r = subprocess.run(
            ["pdftoppm", "-png", "-r", str(PDF_OCR_RENDER_DPI),
             "-f", str(page_num), "-l", str(page_num), str(src), prefix],
            capture_output=True, text=True, timeout=60,
        )
        if r.returncode != 0:
            raise RuntimeError(f"pdftoppm failed (page {page_num}): {r.stderr.strip()}")
        pngs = sorted(Path(td).glob("page-*.png"))
        if not pngs:
            raise RuntimeError(f"pdftoppm produced no image for page {page_num}")
        img = pngs[0]
        t = subprocess.run(["tesseract", str(img), "stdout", "--psm", "6"],
                           capture_output=True, text=True, timeout=TESSERACT_TIMEOUT)
        if t.returncode != 0:
            raise RuntimeError(f"tesseract failed (page {page_num}): {t.stderr.strip()}")
        return t.stdout


def convert_pdf(src: Path, ocr_floor: int, hard_empty_floor: int,
                force_ocr: bool, no_ocr: bool) -> Tuple[str, dict]:
    if force_ocr and no_ocr:
        raise RuntimeError("--force-ocr and --no-ocr are mutually exclusive")
    warnings: list[str] = []

    raw_text = "" if force_ocr else _pdftotext_full(src)
    pages = raw_text.split(PAGE_BREAK) if raw_text else []
    if pages and not pages[-1].strip():
        pages.pop()
    total_pages = _pdf_page_count(src, pages) if pages else 0

    if force_ocr:
        if not have("pdfinfo"):
            warnings.append("pdfinfo absent: cannot count pages for forced-OCR PDF")
            raise RuntimeError("pdfinfo required to enumerate pages for --force-ocr")
        r = subprocess.run(["pdfinfo", str(src)], capture_output=True, text=True, timeout=15)
        total_pages = 0
        for line in r.stdout.splitlines():
            if line.lower().startswith("pages:"):
                total_pages = int(line.split(":", 1)[1].strip())
        pages = [""] * total_pages

    if total_pages == 0:
        raise RuntimeError("PDF appears to have zero pages")

    out_chunks: list[str] = []
    ocr_pages: list[int] = []
    for i, page_text in enumerate(pages, start=1):
        chars = len(page_text.strip())
        wants_ocr = (chars < hard_empty_floor) or (chars < ocr_floor)
        if force_ocr:
            wants_ocr = True
        if no_ocr:
            wants_ocr = False

        if wants_ocr:
            try:
                ocr_text = _ocr_pdf_page(src, i).rstrip()
                out_chunks.append(f"<!-- page {i}: OCR -->\n{ocr_text}\n")
                ocr_pages.append(i)
            except RuntimeError as e:
                warnings.append(f"OCR failed on page {i}: {e}")
                out_chunks.append(f"<!-- page {i}: OCR failed -->\n{page_text.rstrip()}\n")
        else:
            out_chunks.append(f"<!-- page {i}: embedded -->\n{page_text.rstrip()}\n")

    markdown = "\n".join(out_chunks).rstrip() + "\n"

    if not ocr_pages:
        text_origin = "embedded_text"
    elif len(ocr_pages) == total_pages:
        text_origin = "ocr"
    else:
        text_origin = "mixed"

    return markdown, {
        "converter_name": "pdftotext+tesseract" if ocr_pages else "pdftotext",
        "converter_version": (
            f"pdftotext: {version_of('pdftotext')}; "
            f"tesseract: {version_of('tesseract')}; "
            f"pdftoppm: {version_of('pdftoppm')}"
        ),
        "text_origin": text_origin,
        "ocr_used": bool(ocr_pages),
        "ocr_pages": ocr_pages,
        "total_pages": total_pages,
        "known_conversion_warnings": warnings,
    }


def _soffice_to_html(src: Path) -> str:
    if not have("soffice"):
        raise RuntimeError("soffice (LibreOffice) not installed")
    with tempfile.TemporaryDirectory(prefix="dmi_so_") as td:
        r = subprocess.run(
            ["soffice", "--headless", "--convert-to", "html", "--outdir", td, str(src)],
            capture_output=True, text=True, timeout=SOFFICE_TIMEOUT,
        )
        if r.returncode != 0:
            raise RuntimeError(f"soffice failed: {r.stderr.strip() or r.stdout.strip()}")
        htmls = list(Path(td).glob("*.html"))
        if not htmls:
            raise RuntimeError("soffice produced no HTML output")
        return htmls[0].read_text(encoding="utf-8", errors="replace")


def convert_office(src: Path, kind: str) -> Tuple[str, dict]:
    warnings: list[str] = []
    if kind == "pptx":
        warnings.append("PPTX: speaker notes may not be preserved by soffice HTML export")
    if kind in {"doc", "ppt", "xls"}:
        warnings.append(f"{kind.upper()}: legacy binary format; conversion fidelity may be reduced")
    html = _soffice_to_html(src)
    md = html_to_markdown(html)
    return md, {
        "converter_name": "soffice",
        "converter_version": version_of("soffice"),
        "text_origin": "embedded_text",
        "ocr_used": False,
        "ocr_pages": [],
        "known_conversion_warnings": warnings,
    }


def convert_xlsx_openpyxl(src: Path) -> Tuple[str, dict]:
    import openpyxl  # local import: only when this path runs
    wb = openpyxl.load_workbook(src, data_only=True, read_only=True)
    chunks: list[str] = []
    warnings: list[str] = []
    for name in wb.sheetnames:
        ws = wb[name]
        chunks.append(f"## Sheet: {name}\n")
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            chunks.append("_(empty sheet)_\n")
            continue
        max_cols = max(len(r) for r in rows)
        header = list(rows[0]) + [None] * (max_cols - len(rows[0]))
        header_cells = [str(c) if c is not None else "" for c in header]
        chunks.append("| " + " | ".join(c.replace("|", r"\|") or " " for c in header_cells) + " |")
        chunks.append("| " + " | ".join(["---"] * max_cols) + " |")
        for r in rows[1:]:
            r = list(r) + [None] * (max_cols - len(r))
            cells = [str(c) if c is not None else "" for c in r]
            chunks.append("| " + " | ".join((c.replace("|", r"\|") or " ") for c in cells) + " |")
        chunks.append("")
    return "\n".join(chunks) + "\n", {
        "converter_name": "openpyxl",
        "converter_version": f"openpyxl: {__import__('openpyxl').__version__}",
        "text_origin": "embedded_text",
        "ocr_used": False,
        "ocr_pages": [],
        "known_conversion_warnings": warnings,
    }


def convert_csv(src: Path, sep: str = ",") -> Tuple[str, dict]:
    warnings: list[str] = []
    with src.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = _csv.reader(fh, delimiter=sep)
        rows = []
        for i, row in enumerate(reader):
            if i >= CSV_ROW_CAP:
                warnings.append(f"CSV truncated at {CSV_ROW_CAP} rows")
                break
            rows.append(row)
    if not rows:
        return "_(empty CSV)_\n", {
            "converter_name": "direct-csv", "converter_version": "stdlib",
            "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
            "known_conversion_warnings": warnings + ["empty file"],
        }
    width = max(len(r) for r in rows)
    out = ["| " + " | ".join(((c or " ").replace("|", r"\|") for c in (rows[0] + [""] * (width - len(rows[0]))))) + " |",
           "| " + " | ".join(["---"] * width) + " |"]
    for r in rows[1:]:
        r = r + [""] * (width - len(r))
        out.append("| " + " | ".join(((c or " ").replace("|", r"\|") for c in r)) + " |")
    return "\n".join(out) + "\n", {
        "converter_name": "direct-tsv" if sep == "\t" else "direct-csv",
        "converter_version": "stdlib",
        "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
        "known_conversion_warnings": warnings,
    }


def convert_json(src: Path) -> Tuple[str, dict]:
    raw = src.read_text(encoding="utf-8", errors="replace")
    warnings: list[str] = []
    try:
        obj = json.loads(raw)
        pretty = json.dumps(obj, indent=2, ensure_ascii=False)
    except json.JSONDecodeError as e:
        warnings.append(f"JSON parse error: {e}")
        pretty = raw
    return f"```json\n{pretty}\n```\n", {
        "converter_name": "direct-json", "converter_version": "stdlib",
        "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
        "known_conversion_warnings": warnings,
    }


def convert_xml(src: Path) -> Tuple[str, dict]:
    raw = src.read_text(encoding="utf-8", errors="replace")
    return f"```xml\n{raw}\n```\n", {
        "converter_name": "direct-xml", "converter_version": "stdlib",
        "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
        "known_conversion_warnings": [],
    }


def convert_html(src: Path) -> Tuple[str, dict]:
    raw = src.read_text(encoding="utf-8", errors="replace")
    md = html_to_markdown(raw)
    return md, {
        "converter_name": "direct-html", "converter_version": "stdlib",
        "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
        "known_conversion_warnings": [],
    }


def convert_text(src: Path) -> Tuple[str, dict]:
    raw = src.read_text(encoding="utf-8", errors="replace")
    return raw if raw.endswith("\n") else raw + "\n", {
        "converter_name": "direct-text", "converter_version": "stdlib",
        "text_origin": "embedded_text", "ocr_used": False, "ocr_pages": [],
        "known_conversion_warnings": [],
    }


def convert_image(src: Path) -> Tuple[str, dict]:
    if not have("tesseract"):
        raise RuntimeError("tesseract not installed")
    r = subprocess.run(["tesseract", str(src), "stdout", "--psm", "6"],
                       capture_output=True, text=True, timeout=TESSERACT_TIMEOUT)
    if r.returncode != 0:
        raise RuntimeError(f"tesseract failed: {r.stderr.strip()}")
    return r.stdout, {
        "converter_name": "tesseract", "converter_version": version_of("tesseract"),
        "text_origin": "ocr", "ocr_used": True, "ocr_pages": [1],
        "known_conversion_warnings": [],
    }


# --- Orchestration -------------------------------------------------------------

def dispatch(args, plan: dict) -> Tuple[str, dict]:
    src = Path(args.source).expanduser()
    ftype = detect_file_type(src) if args.converter == "auto" else args.converter

    if args.converter == "pdftotext":
        return convert_pdf(src, args.ocr_floor_chars_per_page,
                           args.hard_empty_floor_chars_per_page,
                           force_ocr=False, no_ocr=True)
    if args.converter == "tesseract":
        if ftype == "pdf" or src.suffix.lower() == ".pdf":
            return convert_pdf(src, args.ocr_floor_chars_per_page,
                               args.hard_empty_floor_chars_per_page,
                               force_ocr=True, no_ocr=False)
        return convert_image(src)
    if args.converter == "soffice":
        return convert_office(src, ftype if ftype in {"docx","doc","pptx","ppt","xlsx","xls"} else "docx")
    if args.converter == "direct":
        if ftype == "csv":  return convert_csv(src)
        if ftype == "tsv":  return convert_csv(src, sep="\t")
        if ftype == "json": return convert_json(src)
        if ftype == "xml":  return convert_xml(src)
        if ftype == "html": return convert_html(src)
        return convert_text(src)

    if ftype == "pdf":
        return convert_pdf(src, args.ocr_floor_chars_per_page,
                           args.hard_empty_floor_chars_per_page,
                           force_ocr=False, no_ocr=False)
    if ftype in {"docx", "doc", "pptx", "ppt"}:
        return convert_office(src, ftype)
    if ftype in {"xlsx", "xls"}:
        try:
            import openpyxl  # noqa: F401
            return convert_xlsx_openpyxl(src)
        except Exception:
            return convert_office(src, ftype)
    if ftype == "csv":   return convert_csv(src)
    if ftype == "tsv":   return convert_csv(src, sep="\t")
    if ftype == "json":  return convert_json(src)
    if ftype == "xml":   return convert_xml(src)
    if ftype == "html":  return convert_html(src)
    if ftype in {"txt", "md"}: return convert_text(src)
    if ftype == "image": return convert_image(src)
    raise RuntimeError(f"unsupported file type: {src.suffix}")


def build_meta(args, plan: dict, adapter_meta: dict, conversion_status: str) -> dict:
    src = Path(args.source).expanduser()
    src_hash = sha256_of(src) if src.is_file() else None
    ocr_used = bool(adapter_meta.get("ocr_used"))
    confidence = "high"
    requires_review = False
    if ocr_used or adapter_meta.get("text_origin") in {"ocr", "mixed"}:
        confidence = "medium"
        requires_review = True
    if adapter_meta.get("known_conversion_warnings"):
        requires_review = True if requires_review or adapter_meta.get("known_conversion_warnings") else requires_review
    return {
        # source identity (PRIVATE)
        "source_path": str(src),
        "source_uri": None,
        "source_file_type": detect_file_type(src),
        "source_hash": src_hash,
        # converter
        "converter_name": adapter_meta.get("converter_name"),
        "converter_version": adapter_meta.get("converter_version"),
        "conversion_mode": "cli",
        "mcp_server_name": None,
        # text origin / OCR
        "text_origin": adapter_meta.get("text_origin"),
        "ocr_used": ocr_used,
        "ocr_pages": adapter_meta.get("ocr_pages", []),
        # tuning
        "ocr_floor_chars_per_page": args.ocr_floor_chars_per_page,
        "hard_empty_floor_chars_per_page": args.hard_empty_floor_chars_per_page,
        # judgment
        "confidence": confidence,
        "requires_review": requires_review,
        # paths
        "output_raw_markdown_path": plan["private"]["raw_markdown"],
        # status
        "conversion_status": conversion_status,
        "known_conversion_warnings": adapter_meta.get("known_conversion_warnings", []),
        "created_at": now_iso(),
        # provenance
        "run_id": plan.get("run_id"),
        "public_slug": plan.get("export", {}).get("public_slug"),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Convert a source document to raw Markdown (PRIVATE zone).")
    ap.add_argument("--source", required=True, help="Path to the source document.")
    ap.add_argument("--plan", required=True, help="manifest.private.json from resolve_workspace.py.")
    ap.add_argument("--ocr-floor-chars-per-page", type=int, default=DEFAULT_OCR_FLOOR,
                    help=f"Per-page sparse-text floor; below this -> OCR (default {DEFAULT_OCR_FLOOR}).")
    ap.add_argument("--hard-empty-floor-chars-per-page", type=int, default=DEFAULT_HARD_EMPTY_FLOOR,
                    help=f"Per-page empty floor; below this -> OCR (default {DEFAULT_HARD_EMPTY_FLOOR}).")
    ap.add_argument("--converter", choices=["auto", "pdftotext", "tesseract", "soffice", "direct"],
                    default="auto", help="Force a specific adapter; default routes by file extension.")
    ap.add_argument("--dry-run", action="store_true", help="Print the plan; write nothing.")
    ap.add_argument("--json", action="store_true",
                    help="Print conversion meta as JSON to stdout. PRIVATE OUTPUT: "
                         "includes source_path/source_hash/real filename. Do NOT pipe "
                         "into cloud-model context, public reports, or safe-to-send artifacts.")
    args = ap.parse_args(argv)

    src = Path(args.source).expanduser()
    if not src.is_file():
        return fail(2, f"source not found or not a file: {src}")

    try:
        plan = json.loads(Path(args.plan).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        return fail(2, f"could not read plan: {e}")

    raw_md_path = Path(plan["private"]["raw_markdown"])
    meta_path = Path(plan["private"]["conversion_meta_private"])

    if args.dry_run:
        print(f"dry-run: would convert {src} ({detect_file_type(src)}) -> {raw_md_path} (PRIVATE)")
        print(f"dry-run: would write meta -> {meta_path} (PRIVATE)")
        return 0

    try:
        markdown, adapter_meta = dispatch(args, plan)
    except RuntimeError as e:
        meta = build_meta(args, plan, {"known_conversion_warnings": [str(e)]}, "failed")
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        return fail(3, f"conversion failed: {e}")
    except Exception as e:
        return fail(3, f"unexpected conversion error: {e}")

    status = "needs_review" if (adapter_meta.get("text_origin") in {"ocr", "mixed"}
                                or adapter_meta.get("known_conversion_warnings")) else "pass"
    meta = build_meta(args, plan, adapter_meta, status)

    raw_md_path.parent.mkdir(parents=True, exist_ok=True)
    raw_md_path.write_text(markdown, encoding="utf-8")
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    if args.json:
        # PRIVATE output. Wrap with a zone marker so callers can detect/refuse.
        # Disk sidecar (conversion_meta_private) is unwrapped - self-marked by path + suffix.
        sys.stdout.write(json.dumps({
            "_zone": "PRIVATE",
            "_warning": "Do not send to cloud model or safe-to-send zone. "
                        "Contains source_path/source_hash/real filename.",
            **meta,
        }, indent=2) + "\n")
    else:
        sys.stdout.write(
            f"converted {src.name} -> {raw_md_path} "
            f"(origin={meta['text_origin']}, ocr_used={meta['ocr_used']}, "
            f"status={meta['conversion_status']})\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
