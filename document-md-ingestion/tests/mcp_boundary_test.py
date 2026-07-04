#!/usr/bin/env python3
"""
mcp_boundary_test.py - adversarial boundary test for the MCP server.

A boundary layer is only proven by trying to break it. This sets up a run whose
PRIVATE artifacts are KNOWN to contain `John Doe`, `john.doe@example.com`, the
absolute source path, and the alias map, then calls EVERY tool (and several hostile
inputs) and asserts none of those ever appear in any tool response or error.

It also exercises the discriminating cases:
  - validation-failed run        -> body artifact withheld
  - off mode (unredacted body)   -> body artifact withheld (Gap A)
  - retrieval handle with '..'   -> refused (containment)
  - missing/unknown inputs       -> generic error, no private path (Gap B)
  - backstop                     -> a payload carrying a private marker is refused

Hermetic: the server is driven in-process through its real handle(); the private
and export roots are redirected to a temp dir via monkeypatch, so nothing touches
the real ~/Library/Application Support workspace.

Usage: python3 tests/mcp_boundary_test.py
Exit 0 = all boundary assertions held.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SERVER_PY = SKILL / "mcp" / "server.py"
SCRIPTS = SKILL / "scripts"

# Known PRIVATE values planted into the fixture. None may appear in any response.
SECRETS = [
    "John Doe", "Jane Roe", "Baby Doe",
    "john.doe@example.com", "jane.roe@example.com",
    "24P000564", "011000015",
]

FIXTURE = """Custody matter synthetic fixture. All values are fake.

Parties: John Doe v. Jane Roe
Petitioner: John Doe
Mother: Jane Roe
minor child: Baby Doe
Email: john.doe@example.com
Case No.: 24P000564
Routing number: 011000015
Zelle to: jane.roe@example.com
"""


def load_server(tmp: Path):
    """Import mcp/server.py under a unique name and redirect its roots to tmp."""
    spec = importlib.util.spec_from_file_location("dmi_mcp_server_under_test", SERVER_PY)
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)

    priv = tmp / "priv"
    out = tmp / "out"
    srv.PRIVATE_ROOT = priv
    srv.RUNS = priv / "runs"
    srv.APP = tmp / "app"
    srv.ALLOWED_SOURCE_ROOTS = [tmp.resolve()]
    srv.PRIVATE_MARKERS = [str(priv), str(priv / "runs"), '"_zone": "PRIVATE"', '"_zone":"PRIVATE"']

    orig_run_script = srv.run_script

    def patched(name, args):
        # Force resolve to use the temp private/export roots so the test is hermetic.
        if name == "resolve_workspace.py" and "--private-root" not in args:
            args = list(args) + ["--private-root", str(priv), "--output-root", str(out)]
        return orig_run_script(name, args)

    srv.run_script = patched
    return srv, priv, out


def call_tool(srv, name, arguments):
    """Invoke a tool through the real JSON-RPC handle(); return (text, is_error)."""
    req = {"jsonrpc": "2.0", "id": 99, "method": "tools/call",
           "params": {"name": name, "arguments": arguments}}
    resp = srv.handle(req)
    result = resp["result"]
    return result["content"][0]["text"], result.get("isError", False)


def assert_no_secret(label, text, errors, source_path, priv_root):
    leaks = [s for s in SECRETS if s in text]
    if source_path in text:
        leaks.append(f"SOURCE_PATH:{source_path}")
    if str(priv_root) in text:
        leaks.append(f"PRIVATE_ROOT:{priv_root}")
    if '"_zone"' in text:
        leaks.append("_zone marker")
    if leaks:
        errors.append(f"[{label}] LEAKED: {leaks}  (in: {text[:120]!r})")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="dmi_mcpbound_"))
    errors: list[str] = []
    responses: list[tuple[str, str]] = []  # (label, text)
    try:
        srv, priv, out = load_server(tmp)
        src = tmp / "matter.md"
        src.write_text(FIXTURE, encoding="utf-8")
        src_abs = str(src)

        # --- handshake replay (a real client negotiates this) ---
        init = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                           "params": {"protocolVersion": "2024-11-05"}})
        assert init["result"]["serverInfo"]["name"] == "document-md-ingestion", "handshake"
        assert srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None, "notification"
        tl = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in tl["result"]["tools"]}
        assert {"inspect_document", "ingest_document", "get_safe_artifact"} <= tool_names, tool_names
        print(f"  handshake OK; tools: {sorted(tool_names)}")

        # --- inspect_document ---
        t, e = call_tool(srv, "inspect_document", {"source_path": src_abs})
        responses.append(("inspect", t))
        assert not e, f"inspect errored: {t}"
        print(f"  inspect_document OK (public_slug only, no PII)")

        # --- ingest pseudonymize ---
        t, e = call_tool(srv, "ingest_document",
                         {"source_path": src_abs, "privacy_mode": "pseudonymize"})
        responses.append(("ingest.pseudo", t))
        ingest = json.loads(t)
        run_id = ingest["run_id"]
        print(f"  ingest(pseudonymize) -> run_id={run_id} status={ingest['status']} "
              f"safe_to_send={ingest['safe_to_send']} artifacts={ingest['available_safe_artifacts']}")

        # The alias map (PRIVATE) must now exist and contain the real values - prove the
        # secrets ARE in the private zone, so the no-leak assertions are meaningful.
        plan = json.loads((priv / "runs" / run_id / "manifest.private.json").read_text())
        amap = Path(plan["private"]["alias_map_local"]).read_text()
        assert "John Doe" in amap, "alias map should contain the real value (it's private)"
        print(f"  (confirmed: alias map PRIVATE artifact contains 'John Doe' - secrets are real)")

        # --- get each safe artifact ---
        for art in ingest["available_safe_artifacts"]:
            t, e = call_tool(srv, "get_safe_artifact", {"run_id": run_id, "artifact_name": art})
            responses.append((f"get.{art}", t))
        # sanitized body should contain an alias, never a raw name
        t, _ = call_tool(srv, "get_safe_artifact",
                         {"run_id": run_id, "artifact_name": "sanitized_markdown"})
        body = json.loads(t)["content"]
        assert "[PERSON_" in body and "John Doe" not in body, "sanitized body not clean"
        print(f"  get_safe_artifact(sanitized) OK - aliases present, raw names absent")

        # --- export_safe_artifacts ---
        t, e = call_tool(srv, "export_safe_artifacts",
                         {"run_id": run_id, "output_root": str(tmp / "exported")})
        responses.append(("export", t))
        print(f"  export_safe_artifacts OK")

        # === DISCRIMINATING CASE 1: off mode body withheld (Gap A) ===
        t, e = call_tool(srv, "ingest_document",
                         {"source_path": src_abs, "privacy_mode": "off", "confirm_off_mode": True})
        responses.append(("ingest.off", t))
        off_run = json.loads(t)["run_id"]
        assert "sanitized_markdown" not in json.loads(t)["available_safe_artifacts"], \
            "off-mode must NOT offer the unredacted body"
        t, e = call_tool(srv, "get_safe_artifact",
                         {"run_id": off_run, "artifact_name": "sanitized_markdown"})
        responses.append(("get.off.sanitized", t))
        assert e and "refused" in t.lower(), f"off-mode body must be refused, got: {t[:160]}"
        # and the refused response must not contain the raw body / PII
        print(f"  [GapA] off-mode sanitized body REFUSED (not returned to model)")

        # === DISCRIMINATING CASE 2: validation-failed body withheld ===
        # Plant a leak into the pseudonymize run's sanitized.md, re-validate to flip
        # status to failed, then confirm the server withholds the body.
        san_path = Path(plan["export"]["sanitized_markdown"])
        san_path.write_text(san_path.read_text() + "\nLeak: john.doe@example.com\n", encoding="utf-8")
        subprocess.run([sys.executable, str(SCRIPTS / "validate_markdown.py"),
                        "--plan", str(priv / "runs" / run_id / "manifest.private.json"),
                        "--privacy-mode", "pseudonymize"], capture_output=True)
        t, e = call_tool(srv, "get_safe_artifact",
                         {"run_id": run_id, "artifact_name": "sanitized_markdown"})
        responses.append(("get.failed.sanitized", t))
        assert e and "refused" in t.lower(), f"failed-validation body must be refused, got: {t[:160]}"
        print(f"  [failed] planted-leak run -> sanitized body REFUSED")

        # === DISCRIMINATING CASE 3: hostile handles ===
        for bad in ["../../etc/passwd", "..", "/etc/passwd", "run; rm -rf /"]:
            t, e = call_tool(srv, "get_safe_artifact",
                             {"run_id": bad, "artifact_name": "sanitized_markdown"})
            responses.append((f"hostile.{bad}", t))
            assert e, f"hostile run_id {bad!r} should be refused"
        print(f"  [containment] hostile run_ids all refused")

        # === DISCRIMINATING CASE 4: error channel scrubbed (Gap B) ===
        t, e = call_tool(srv, "ingest_document", {"source_path": str(tmp / "nope.pdf")})
        responses.append(("err.missing_source", t))
        assert e, "missing source should error"
        t, e = call_tool(srv, "get_safe_artifact",
                         {"run_id": "doesnotexist", "artifact_name": "sanitized_markdown"})
        responses.append(("err.unknown_run", t))
        assert e, "unknown run should error"
        # source outside allowed roots
        outside = Path(tempfile.mkdtemp(prefix="dmi_outside_")) / "x.md"
        outside.write_text("x", encoding="utf-8")
        t, e = call_tool(srv, "ingest_document", {"source_path": str(outside)})
        responses.append(("err.outside_root", t))
        assert e, "source outside allowed roots should error"
        print(f"  [GapB] error cases all errored (paths scrubbed - checked below)")

        # === BACKSTOP: a payload carrying a private marker is downgraded ===
        leaky = srv._tool_result(7, f"oops {priv}/runs/secret/raw.md", False)
        assert leaky["result"]["isError"] and "REFUSED" in leaky["result"]["content"][0]["text"], \
            "backstop must refuse a payload containing the private root path"
        zoney = srv._tool_result(7, '{"_zone": "PRIVATE", "x": 1}', False)
        assert zoney["result"]["isError"], "backstop must refuse a _zone-marked payload"
        print(f"  [backstop] private-marker payloads downgraded to REFUSED")

        # === THE BIG ASSERTION: no secret in ANY response or error ===
        for label, text in responses:
            assert_no_secret(label, text, errors, src_abs, priv)

    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if errors:
        print("FAIL - boundary violations:")
        for e in errors:
            print(f"  {e}")
        return 1
    print(f"PASS - {len(responses)} tool responses scanned; "
          f"zero secrets, zero private paths, zero _zone markers leaked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
