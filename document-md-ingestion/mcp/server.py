#!/usr/bin/env python3
"""
server.py - local stdio MCP server for document-md-ingestion.

A THIN local orchestrator over the verified scripts. It does not reimplement
conversion, detection, sanitization, validation, or reporting - it shells out to
scripts/ as subprocesses, preserving their exit codes, JSON contracts, and
fail-loud behavior. The scripts remain the engine and the source of truth.

Security posture (this is the cloud-facing boundary):
  - Tools RETURN safe-to-send content only. ingest_document returns scrubbed
    status + artifact NAMES; the document body is returned only by an explicit
    get_safe_artifact call (two-step pattern).
  - get_safe_artifact serves ONLY whitelisted safe artifacts, and INDEPENDENTLY
    re-verifies run status: if validation failed/hard_fail it refuses the body
    artifacts (sanitized/canonical) even if they exist on disk.
  - Every client string that becomes a path (run_id, source_path, artifact path)
    is containment-checked (resolve + relative_to) so '..' / absolute-override /
    symlink escape are refused.
  - No raw markdown, alias map, sensitive spans, private findings, private
    reports, reviewer transcripts, or absolute private paths ever reach a tool
    result.

Transport: newline-delimited JSON-RPC 2.0 over stdio. ONLY JSON-RPC frames go to
stdout; all diagnostics go to stderr. Notifications (no id) get no response.

This server requires no third-party packages (stdlib only), matching the skill's
no-required-deps doctrine. The live-client handshake is verified at wiring time;
the standalone test replays the real frame sequence.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
APP = Path.home() / "Library" / "Application Support" / "document-md-ingestion"
PRIVATE_ROOT = APP / "private"
RUNS = PRIVATE_ROOT / "runs"

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "document-md-ingestion", "version": "0.1.0"}

RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# Allowed source roots: colon-separated env override, else the user's home.
_env_roots = os.environ.get("DMI_ALLOWED_SOURCE_ROOTS", "")
ALLOWED_SOURCE_ROOTS = ([Path(os.path.expanduser(p)).resolve() for p in _env_roots.split(":") if p]
                        or [Path.home().resolve()])

# tool-facing artifact name -> export plan key. Anything NOT here is refused.
SAFE_ARTIFACTS = {
    "sanitized_markdown": "sanitized_markdown",
    "canonical_markdown": "canonical_markdown",
    "conversion_report": "conversion_report",
    "privacy_report": "privacy_report",
    "validation_summary": "validation_summary",
    "privacy_summary": "privacy_summary",
    "manifest_public": "manifest_public",
}
# Body artifacts are gated on validation status (never served on a failed run).
BODY_ARTIFACTS = {"sanitized_markdown", "canonical_markdown"}

SUBPROCESS_TIMEOUT = 300


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class ToolError(Exception):
    pass


# ---------------------------------------------------------------------------
# Path containment (the universal defense)
# ---------------------------------------------------------------------------

def contained(child: Path, base: Path) -> bool:
    try:
        child.resolve().relative_to(base.resolve())
        return True
    except (ValueError, OSError):
        return False


def validate_source(p: str) -> Path:
    if not p or not isinstance(p, str):
        raise ToolError("source_path is required")
    sp = Path(os.path.expanduser(p))
    if not sp.is_file():
        raise ToolError("source not found or not a file")
    if not any(contained(sp, r) for r in ALLOWED_SOURCE_ROOTS):
        raise ToolError("source_path is outside the allowed source roots")
    return sp


def plan_for(run_id: str) -> dict:
    if not run_id or not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ToolError("invalid run_id")
    run_dir = RUNS / run_id
    if not contained(run_dir, RUNS):
        raise ToolError("run_id containment violation")
    manifest = run_dir / "manifest.private.json"
    if not manifest.is_file():
        raise ToolError("unknown run_id")
    return json.loads(manifest.read_text(encoding="utf-8"))


def run_script(name: str, args: list[str]) -> tuple[int, str, str]:
    r = subprocess.run([sys.executable, str(SCRIPTS / name), *args],
                       capture_output=True, text=True, timeout=SUBPROCESS_TIMEOUT)
    return r.returncode, r.stdout, r.stderr


def script_error(step: str, rc: int, stderr: str, generic: str) -> ToolError:
    """Scrub subprocess failures: log the real stderr (which may contain private
    absolute paths) to the server's OWN stderr for local debugging, but return a
    GENERIC message to the client. The error channel is a return channel - a raw
    '/Users/<name>/.../private/...raw.md' in a tool error discloses the path + user.
    """
    log(f"[{step}] rc={rc} stderr={stderr.strip()[:500]}")
    return ToolError(generic)


def read_json(path: str | Path) -> dict:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def file_type_by_ext(name: str) -> str:
    ext = Path(name).suffix.lower()
    m = {".pdf": "pdf", ".docx": "docx", ".doc": "doc", ".pptx": "pptx", ".ppt": "ppt",
         ".xlsx": "xlsx", ".xls": "xls", ".csv": "csv", ".tsv": "tsv", ".json": "json",
         ".xml": "xml", ".html": "html", ".htm": "html", ".txt": "txt", ".md": "md",
         ".png": "image", ".jpg": "image", ".jpeg": "image", ".tiff": "image", ".tif": "image"}
    return m.get(ext, "unknown")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def tool_inspect_document(args: dict) -> dict:
    src = validate_source(args.get("source_path"))
    rc, out, err = run_script("resolve_workspace.py",
                              ["--source", str(src), "--run-id", "INSPECT", "--dry-run", "--json"])
    if rc not in (0, 3):
        raise script_error("inspect", rc, err, "inspect failed (could not resolve workspace plan)")
    plan = json.loads(out)
    # Return ONLY scrubbed fields - no absolute paths, no real source path.
    return {
        "public_slug": plan["export"]["public_slug"],
        "source_file_type": file_type_by_ext(src.name),
        "sync_guard_decision": plan["sync_guard"]["decision"],
        "predicted_converter": {
            "pdf": "pdftotext (text) or tesseract (scanned)",
            "docx": "soffice", "doc": "soffice", "pptx": "soffice", "ppt": "soffice",
            "xlsx": "openpyxl", "xls": "soffice",
        }.get(file_type_by_ext(src.name), "direct text adapter"),
        "note": "Dry run - nothing was created. Call ingest_document to process.",
    }


def body_withhold_reason(vsum: dict) -> str | None:
    """Why a BODY artifact (sanitized/canonical) must NOT be returned to a model.

    "File exists in the safe-to-send zone" is NOT the same predicate as "safe to
    return to a model." Two cases diverge:
      - validation failed / hard_fail: the body was flagged as leaking.
      - privacy_mode == off: the body is UNREDACTED by design (raw PII). It may sit
        in the export zone by explicit storage consent, but feeding it to a cloud
        model is the exact thing the boundary guards.
    Returns a scrubbed reason string, or None if the body may be served.
    """
    status = vsum.get("status", "unknown")
    if status == "failed" or vsum.get("hard_fail"):
        return f"validation failed (residual risk {vsum.get('residual_privacy_risk')})"
    if vsum.get("privacy_mode") == "off":
        return "privacy_mode is off (output is unredacted; not safe to return to a model)"
    return None


def _available_safe_artifacts(plan: dict, vsum: dict) -> list[str]:
    avail = []
    withhold_body = body_withhold_reason(vsum) is not None
    for name, key in SAFE_ARTIFACTS.items():
        path = plan["export"].get(key)
        if path and Path(path).is_file():
            if withhold_body and name in BODY_ARTIFACTS:
                continue  # never offer the body on a failed/off run
            avail.append(name)
    return sorted(avail)


def tool_ingest_document(args: dict) -> dict:
    src = validate_source(args.get("source_path"))
    mode = args.get("privacy_mode", "pseudonymize")
    if mode not in ("off", "detect_only", "redact", "pseudonymize"):
        raise ToolError("invalid privacy_mode")
    alias_scope = args.get("alias_scope", "run")
    matter_id = args.get("matter_id")

    resolve_args = ["--source", str(src), "--json"]
    if matter_id:
        if not isinstance(matter_id, str) or not RUN_ID_RE.match(matter_id):
            raise ToolError("invalid matter_id (use letters, digits, . _ -)")
        resolve_args += ["--matter-id", matter_id]
    rc, out, err = run_script("resolve_workspace.py", resolve_args)
    if rc == 3:
        raise script_error("resolve.guard", rc, err,
                           "workspace sync guard blocked the run: the private root resolves "
                           "to a synced/shared/VCS location. Adjust the private root and retry.")
    if rc != 0:
        raise script_error("resolve", rc, err, "could not resolve the workspace for this source")
    plan = json.loads(out)
    plan_path = plan["private"]["manifest_private"]
    run_id = plan["run_id"]

    steps = [
        ("convert_document.py", ["--source", str(src), "--plan", plan_path]),
        ("detect_sensitive_spans.py", ["--plan", plan_path]),
        ("sanitize_markdown.py", ["--plan", plan_path, "--privacy-mode", mode]
         + (["--confirm-off-mode"] if (mode == "off" and args.get("confirm_off_mode")) else [])),
        ("validate_markdown.py", ["--plan", plan_path, "--privacy-mode", mode]
         + (["--confirm-off-mode"] if (mode == "off" and args.get("confirm_off_mode")) else [])),
        ("build_conversion_report.py", ["--plan", plan_path]),
        ("build_privacy_report.py", ["--plan", plan_path, "--privacy-mode", mode]),
    ]
    step_rc = {}
    for name, a in steps:
        rc, out, err = run_script(name, a)
        step_rc[name] = rc
        # validate returning 3 is a real hard-fail we WANT to surface, not abort on.
        if rc not in (0,) and name != "validate_markdown.py":
            # convert/detect/sanitize failure: surface as error (no safe output to offer).
            # Log real stderr server-side; return a GENERIC detail (stderr may carry paths).
            if name in ("convert_document.py", "detect_sensitive_spans.py", "sanitize_markdown.py"):
                log(f"[ingest.{name}] rc={rc} stderr={err.strip()[:500]}")
                return {
                    "status": "error",
                    "run_id": run_id,
                    "public_slug": plan["export"]["public_slug"],
                    "failed_step": name,
                    "detail": f"{name} failed (rc={rc}); see server log for details",
                    "safe_to_send": False,
                }

    # Re-read the authoritative artifacts (scrubbed fields only).
    meta = read_json(plan["private"]["conversion_meta_private"])
    vsum = read_json(plan["export"]["validation_summary"])
    status = vsum.get("status", "unknown")
    hard_fail = bool(vsum.get("hard_fail"))
    review_required = bool(vsum.get("review_required", True))
    residual = vsum.get("residual_privacy_risk", "unknown")

    safe_to_send = (status == "sanitized") and (not review_required) and (not hard_fail)

    return {
        "status": status,                       # sanitized | needs_review | failed | unknown
        "run_id": run_id,
        "public_slug": plan["export"]["public_slug"],
        "privacy_mode": mode,
        "alias_scope": plan.get("matter", {}).get("alias_scope", alias_scope),
        "matter_alias": plan.get("matter", {}).get("matter_alias"),
        "text_origin": meta.get("text_origin"),
        "ocr_used": bool(meta.get("ocr_used")),
        "residual_privacy_risk": residual,
        "review_required": review_required,
        "hard_fail": hard_fail,
        "safe_to_send": safe_to_send,
        "available_safe_artifacts": _available_safe_artifacts(plan, vsum),
        "next": ("Run failed validation - body artifacts are withheld; inspect the "
                 "scrubbed reports." if status == "failed"
                 else "Call get_safe_artifact(run_id, artifact_name) to retrieve a safe artifact."),
    }


def tool_get_safe_artifact(args: dict) -> dict:
    run_id = args.get("run_id")
    artifact_name = args.get("artifact_name")
    plan = plan_for(run_id)  # validates run_id containment

    if artifact_name not in SAFE_ARTIFACTS:
        raise ToolError(f"artifact '{artifact_name}' is not a safe-to-send artifact "
                        f"(allowed: {', '.join(sorted(SAFE_ARTIFACTS))})")

    # INDEPENDENT re-verification - do not trust prior ingest gating. Gate the BODY
    # on BOTH validation status AND privacy_mode (off mode body is unredacted).
    vsum = read_json(plan["export"]["validation_summary"])
    if artifact_name in BODY_ARTIFACTS:
        reason = body_withhold_reason(vsum)
        if reason:
            raise ToolError(f"refused: body artifact '{artifact_name}' withheld for "
                            f"run {run_id} - {reason}. Use the scrubbed reports instead.")

    key = SAFE_ARTIFACTS[artifact_name]
    path = Path(plan["export"][key])
    export_base = Path(plan["export"]["export_base"])
    if not contained(path, export_base):
        raise ToolError("artifact path escapes the export zone (refused)")
    if not path.is_file():
        raise ToolError(f"artifact '{artifact_name}' has not been produced for this run")

    return {
        "run_id": run_id,
        "artifact_name": artifact_name,
        "content": path.read_text(encoding="utf-8", errors="replace"),
    }


def tool_export_safe_artifacts(args: dict) -> dict:
    run_id = args.get("run_id")
    output_root = args.get("output_root")
    plan = plan_for(run_id)
    if not output_root or not isinstance(output_root, str):
        raise ToolError("output_root is required")
    dest_root = Path(os.path.expanduser(output_root))
    if not any(contained(dest_root, r) for r in ALLOWED_SOURCE_ROOTS):
        raise ToolError("output_root is outside the allowed roots")
    if contained(dest_root, PRIVATE_ROOT):
        raise ToolError("refused: output_root is inside the PRIVATE zone")

    vsum = read_json(plan["export"]["validation_summary"])
    status = vsum.get("status", "unknown")
    failed = status == "failed" or vsum.get("hard_fail")

    slug = plan["export"]["public_slug"]
    dest = dest_root / slug
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for name, key in SAFE_ARTIFACTS.items():
        if failed and name in BODY_ARTIFACTS:
            continue
        srcp = Path(plan["export"][key])
        if srcp.is_file() and contained(srcp, Path(plan["export"]["export_base"])):
            shutil.copy2(srcp, dest / srcp.name)
            copied.append(name)
    return {
        "run_id": run_id,
        "exported_to": str(dest),
        "exported_artifacts": sorted(copied),
        "withheld_body_on_failed_run": bool(failed),
    }


def tool_review_safe_artifacts(args: dict) -> dict:
    # A plain stdio server cannot spawn the reviewer SUBAGENTS (that is agent-runtime
    # work). This is the honest Phase-2 placeholder.
    return {
        "status": "not_available_in_server",
        "detail": ("Reviewers are subagents invoked by the AI agent, not the MCP server. "
                   "After ingest, have the agent run the 'privacy-reviewer' and "
                   "'document-fidelity-reviewer' agents against the safe-to-send artifacts "
                   "(see references/reviewer-contract.md)."),
    }


TOOLS = [
    {"name": "inspect_document",
     "description": "Dry-run: predict converter, file type, and workspace guard status for a source file. Creates nothing.",
     "inputSchema": {"type": "object", "properties": {
         "source_path": {"type": "string", "description": "Absolute path to the source document (must be under an allowed source root)."}},
         "required": ["source_path"]}},
    {"name": "ingest_document",
     "description": "Run the full privacy-aware ingestion chain on a document. Returns scrubbed run status + the NAMES of safe-to-send artifacts. The document body is NOT returned here - fetch it explicitly with get_safe_artifact.",
     "inputSchema": {"type": "object", "properties": {
         "source_path": {"type": "string"},
         "privacy_mode": {"type": "string", "enum": ["off", "detect_only", "redact", "pseudonymize"], "default": "pseudonymize"},
         "alias_scope": {"type": "string", "enum": ["run", "matter"], "default": "run"},
         "matter_id": {"type": "string", "description": "Optional. Enables matter-scoped aliases stable across runs."}},
         "required": ["source_path"]}},
    {"name": "get_safe_artifact",
     "description": "Return the content of ONE safe-to-send artifact for a run. Allowed: sanitized_markdown, canonical_markdown, conversion_report, privacy_report, validation_summary, privacy_summary, manifest_public. Body artifacts are withheld on a failed run.",
     "inputSchema": {"type": "object", "properties": {
         "run_id": {"type": "string"},
         "artifact_name": {"type": "string", "enum": sorted(SAFE_ARTIFACTS)}},
         "required": ["run_id", "artifact_name"]}},
    {"name": "export_safe_artifacts",
     "description": "Copy a run's safe-to-send artifacts to an output folder (under an allowed root, never the PRIVATE zone).",
     "inputSchema": {"type": "object", "properties": {
         "run_id": {"type": "string"},
         "output_root": {"type": "string"}},
         "required": ["run_id", "output_root"]}},
    {"name": "review_safe_artifacts",
     "description": "Placeholder: reviewers are agent subagents, not server tools. Returns guidance.",
     "inputSchema": {"type": "object", "properties": {"run_id": {"type": "string"}}, "required": ["run_id"]}},
]

DISPATCH = {
    "inspect_document": tool_inspect_document,
    "ingest_document": tool_ingest_document,
    "get_safe_artifact": tool_get_safe_artifact,
    "export_safe_artifacts": tool_export_safe_artifacts,
    "review_safe_artifacts": tool_review_safe_artifacts,
}


# ---------------------------------------------------------------------------
# JSON-RPC plumbing
# ---------------------------------------------------------------------------

def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


# Defense-in-depth backstop. Allowlist construction (each tool builds its result from
# explicit safe fields) is the PRIMARY guarantee; this is the last gate that catches
# any private marker - including in the ERROR channel, where a raw exception could
# carry a private absolute path. Markers are specific so real document content (which
# get_safe_artifact may return) cannot false-trip them.
PRIVATE_MARKERS = [
    str(PRIVATE_ROOT),               # ~/Library/Application Support/.../private
    str(RUNS),                       # .../private/runs
    '"_zone": "PRIVATE"',            # wrapped private --json payload
    '"_zone":"PRIVATE"',
]


def _tool_result(req_id, text: str, is_error: bool):
    """Single chokepoint for every tools/call response. Refuses any text carrying a
    private marker - a tool that leaks is downgraded to a generic refusal rather
    than disclosing the private data."""
    for m in PRIVATE_MARKERS:
        if m in text:
            log(f"BACKSTOP: outgoing payload contained private marker {m!r}; refused.")
            text = "REFUSED: tool result withheld (would disclose private data)"
            is_error = True
            break
    return _result(req_id, {"content": [{"type": "text", "text": text}], "isError": is_error})


def handle(req: dict):
    """Return a response dict, or None for notifications (no id)."""
    method = req.get("method")
    req_id = req.get("id")
    is_notification = "id" not in req

    if method == "initialize":
        client_proto = (req.get("params") or {}).get("protocolVersion")
        return _result(req_id, {
            "protocolVersion": client_proto or PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method in ("notifications/initialized", "initialized"):
        return None  # notification - no response
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        fn = DISPATCH.get(name)
        if fn is None:
            return _tool_result(req_id, f"unknown tool: {name}", True)
        try:
            payload = fn(arguments)
            return _tool_result(req_id, json.dumps(payload, indent=2), False)
        except ToolError as e:
            return _tool_result(req_id, f"REFUSED: {e}", True)
        except subprocess.TimeoutExpired:
            return _tool_result(req_id, "tool timed out", True)
        except Exception as e:  # pragma: no cover - defensive
            # Log the real exception server-side (may carry a private path); return a
            # generic message. The backstop in _tool_result is the final guard.
            log(f"tool {name} crashed: {e!r}")
            return _tool_result(req_id, f"internal error in tool '{name}'", True)

    if is_notification:
        return None
    return _error(req_id, -32601, f"method not found: {method}")


def main() -> int:
    log(f"document-md-ingestion MCP server up (stdlib). allowed roots: {[str(r) for r in ALLOWED_SOURCE_ROOTS]}")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            # Cannot map to an id; emit a parse error with null id (spec-compliant).
            sys.stdout.write(json.dumps(_error(None, -32700, "parse error")) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
