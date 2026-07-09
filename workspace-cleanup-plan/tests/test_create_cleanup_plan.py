#!/usr/bin/env python3
import hashlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "create_cleanup_plan.py"

PLAN_SECTIONS = [
    "Planning Status",
    "Source Synthesis",
    "Verification Scope",
    "Out-of-Scope Boundaries",
    "Candidate Disposition",
    "Proposed Cleanup Tickets",
    "Risks and Cautions",
    "Next Action",
]

SYNTHESIS_SECTIONS = [
    "Coverage",
    "Workspace Thesis",
    "Competing Interpretations",
    "Source-of-Truth Map",
    "Relationship Graph Model",
    "Relationship Inventory",
    "Overlap Classification",
    "Stale or Conflicting Material",
    "Structural Opportunities",
    "Action Candidates",
    "Evidence Checked",
    "Notes for Downstream Skills",
]

ALLOWED_CLEANUP_TYPES = {
    "keep",
    "cross_link",
    "mark_stale",
    "consolidate",
    "delete_candidate",
    "investigate",
}


def yaml_list(name: str, body: str) -> str:
    if body.strip() == "[]":
        return f"{name}: []"
    return f"{name}:\n{body.rstrip()}"


def ready_synthesis(
    workspace: Path,
    action_candidates: str = "[]",
    source_truth_candidates: str | None = None,
    overlap_findings: str = "[]",
) -> str:
    if source_truth_candidates is None:
        source_truth_candidates = """  - claim: "Workspace purpose"
    scope: "workspace"
    path: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README declares the purpose."
"""
    frontmatter = f"""---
artifact_type: workspace_synthesis
schema_version: "1.0"
generated_support: true
canonical: false
workspace_root: "{workspace}"
discovery_mode: bounded_recursive
synthesis_state: complete
cleanup_plan_ready: true
---"""
    blocks = {
        "Coverage": """```yaml
scanned:
  - path: "."
    read_depth: filename_only
deep_read:
  - path: "README.md"
sampled: []
metadata_only: []
filename_only: []
unreadable: []
skipped: []
limitations: []
```""",
        "Source-of-Truth Map": f"""```yaml
{yaml_list("candidates", source_truth_candidates)}
```""",
        "Relationship Graph Model": """```yaml
nodes:
  - id: "workspace:root"
    type: workspace
    label: "Root workspace"
    path: "."
  - id: "file:README.md"
    type: file
    label: "README.md"
    path: "README.md"
edges:
  - from: "workspace:root"
    to: "file:README.md"
    label: contains
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```""",
        "Relationship Inventory": """```yaml
relationships:
  - subject: "."
    relation: contains
    object: "README.md"
    evidence:
      path: "README.md"
      locator: "directory inventory"
    confidence: high
```""",
        "Overlap Classification": f"""```yaml
{yaml_list("findings", overlap_findings)}
```""",
        "Action Candidates": f"""```yaml
{yaml_list("candidates", action_candidates)}
```""",
        "Evidence Checked": """```yaml
records:
  - path: "README.md"
    read_depth: deep_read
    evidence_type: "orientation"
    locator: "line 1"
```""",
    }

    body = [frontmatter]
    for section in SYNTHESIS_SECTIONS:
        body.append(f"\n## {section}\n")
        body.append(blocks.get(section, "None found."))
    return "\n".join(body) + "\n"


def parse_frontmatter(text: str):
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if match is None:
        raise AssertionError("missing frontmatter")
    return yaml.safe_load(match.group(1))


def parse_section_yaml_blocks(text: str):
    blocks = {}
    for match in re.finditer(
        r"^## (?P<section>.+?)\n\n```yaml\n(?P<yaml>.*?)\n```",
        text,
        re.MULTILINE | re.DOTALL,
    ):
        blocks[match.group("section")] = yaml.safe_load(match.group("yaml"))
    return blocks


def ticket_yaml_block(ticket_path: Path):
    text = ticket_path.read_text(encoding="utf-8")
    match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", text, re.DOTALL)
    if match is None:
        raise AssertionError(f"missing ticket yaml block in {ticket_path}")
    return yaml.safe_load(match.group("yaml"))


def rewrite_ticket_lifecycle(
    ticket_path: Path,
    *,
    frontmatter_status: str | None = None,
    frontmatter_execution_approved: bool | None = None,
    body_status: str | None = None,
    body_execution_approved: bool | None = None,
    marker: str | None = None,
) -> None:
    text = ticket_path.read_text(encoding="utf-8")
    frontmatter_match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if frontmatter_match is None:
        raise AssertionError(f"missing frontmatter in {ticket_path}")
    frontmatter = yaml.safe_load(frontmatter_match.group(1))
    if frontmatter_status is not None:
        frontmatter["status"] = frontmatter_status
    if frontmatter_execution_approved is not None:
        frontmatter["execution_approved"] = frontmatter_execution_approved

    rest = text[frontmatter_match.end() :]
    body_match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", rest, re.DOTALL)
    if body_match is None:
        raise AssertionError(f"missing ticket yaml block in {ticket_path}")
    body = yaml.safe_load(body_match.group("yaml"))
    if body_status is not None:
        body["status"] = body_status
    if body_execution_approved is not None:
        body["execution_approved"] = body_execution_approved
    if marker is not None:
        body["manual_marker"] = marker

    updated_rest = (
        rest[: body_match.start()]
        + "```yaml\n"
        + yaml.safe_dump(body, sort_keys=False).strip()
        + "\n```"
        + rest[body_match.end() :]
    )
    ticket_path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, sort_keys=False).strip()
        + "\n---\n"
        + updated_rest,
        encoding="utf-8",
    )


def rewrite_ticket_contract(
    ticket_path: Path,
    *,
    frontmatter_updates: dict | None = None,
    body_updates: dict | None = None,
) -> None:
    text = ticket_path.read_text(encoding="utf-8")
    frontmatter_match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if frontmatter_match is None:
        raise AssertionError(f"missing frontmatter in {ticket_path}")
    frontmatter = yaml.safe_load(frontmatter_match.group(1))
    if frontmatter_updates:
        frontmatter.update(frontmatter_updates)

    rest = text[frontmatter_match.end() :]
    body_match = re.search(r"```yaml\n(?P<yaml>.*?)\n```", rest, re.DOTALL)
    if body_match is None:
        raise AssertionError(f"missing ticket yaml block in {ticket_path}")
    body = yaml.safe_load(body_match.group("yaml"))
    if body_updates:
        body.update(body_updates)

    updated_rest = (
        rest[: body_match.start()]
        + "```yaml\n"
        + yaml.safe_dump(body, sort_keys=False).strip()
        + "\n```"
        + rest[body_match.end() :]
    )
    ticket_path.write_text(
        "---\n"
        + yaml.safe_dump(frontmatter, sort_keys=False).strip()
        + "\n---\n"
        + updated_rest,
        encoding="utf-8",
    )


def mark_stale_candidate(target: str, confidence_reason: str = "The note is superseded.") -> str:
    return f"""  - action: mark_stale
    target: "{target}"
    evidence:
      - path: "{target}"
        locator: "line 1"
    confidence: high
    confidence_reason: "{confidence_reason}"
"""


def plan_ticket_index(workspace: Path) -> list[dict]:
    plan = (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
    return parse_section_yaml_blocks(plan)["Proposed Cleanup Tickets"]["tickets"]


def refusal_codes(ticket_index: dict) -> set[str]:
    return {condition["code"] for condition in ticket_index["refusal_conditions"]}


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def recursive_keys(value):
    if isinstance(value, dict):
        keys = set(value)
        for child in value.values():
            keys |= recursive_keys(child)
        return keys
    if isinstance(value, list):
        keys = set()
        for child in value:
            keys |= recursive_keys(child)
        return keys
    return set()


class CreateCleanupPlanTest(unittest.TestCase):
    def run_plan(self, workspace: Path):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(workspace)],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_ready_synthesis_writes_only_root_cleanup_plan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace), encoding="utf-8"
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("WROTE:", result.stdout)
            self.assertIn("Artifacts written:", result.stdout)
            self.assertIn("Tickets created/updated/reused: created=0, updated=0, reused=0", result.stdout)
            self.assertIn("Rejected/deferred candidates: rejected=0, deferred=0", result.stdout)
            self.assertIn("Synthesis feedback:", result.stdout)
            self.assertIn("Next action:", result.stdout)
            self.assertEqual(
                sorted(path.name for path in workspace.iterdir()),
                ["WORKSPACE_CLEANUP_PLAN.md", "WORKSPACE_SYNTHESIS.md"],
            )
            self.assertFalse((workspace / "tickets").exists())
            self.assertFalse((workspace / ".workspace-cleanup-plan").exists())
            self.assertFalse((workspace / "WORKSPACE_CLEANUP_EXECUTION_MANIFEST.md").exists())
            self.assertFalse((workspace / "WORKSPACE_CONNECTION_UPDATES.md").exists())

    def test_plan_has_required_frontmatter_sections_and_yaml_blocks(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(ready_synthesis(workspace), encoding="utf-8")

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            text = (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            frontmatter = parse_frontmatter(text)
            self.assertEqual(
                frontmatter,
                {
                    "artifact_type": "workspace_cleanup_plan",
                    "schema_version": "1.0",
                    "authority": "generated_planning_only",
                    "workspace_root": str(workspace.resolve()),
                    "source_synthesis": str(synthesis.resolve()),
                    "verification_mode": "targeted_candidate_verification",
                    "ticket_directory": "tickets",
                    "plan_status": "draft",
                    "execution_approved": False,
                },
            )

            sections = re.findall(r"^## (.+)$", text, re.MULTILINE)
            self.assertEqual(sections, PLAN_SECTIONS)

            yaml_blocks = parse_section_yaml_blocks(text)
            self.assertEqual(list(yaml_blocks), PLAN_SECTIONS)
            self.assertFalse(yaml_blocks["Planning Status"]["execution_approved"])
            self.assertIn(
                "No cleanup execution is approved by this plan.",
                yaml_blocks["Out-of-Scope Boundaries"]["boundaries"],
            )
            self.assertEqual(
                yaml_blocks["Candidate Disposition"]["status"],
                "completed",
            )
            self.assertEqual(yaml_blocks["Candidate Disposition"]["dispositions"], [])
            self.assertTrue(
                yaml_blocks["Candidate Disposition"]["synthesis_feedback"][
                    "not_written_to_source_synthesis"
                ]
            )
            self.assertEqual(yaml_blocks["Proposed Cleanup Tickets"]["tickets"], [])
            self.assertEqual(
                yaml_blocks["Proposed Cleanup Tickets"]["status"],
                "none_created",
            )
            self.assertTrue(yaml_blocks["Risks and Cautions"]["risks"])
            self.assertIn("next_action", yaml_blocks["Next Action"])

    def test_dispositions_include_status_reasons_and_evidence_refs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            notes = workspace / "notes"
            notes.mkdir()
            (notes / "old.md").write_text("Old status\n", encoding="utf-8")
            (notes / "current.md").write_text("Current status\n", encoding="utf-8")
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            action_candidates = """  - action: create_cleanup_issue
    target: "notes/old.md"
    evidence:
      - path: "notes/old.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "Old status appears actionable."
  - action: investigate
    target: "notes/missing.md"
    evidence:
      - path: "notes/missing.md"
        locator: "line 1"
    confidence: low
    confidence_reason: "Synthesis saw a stale reference but the file may be gone."
  - action: keep
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README is source material, not cleanup."
"""
            overlap_findings = """  - overlap_class: bloating
    summary: "Old and current notes overlap."
    evidence:
      - path: "notes/old.md"
        locator: "line 1"
      - path: "notes/current.md"
        locator: "line 1"
    confidence: medium
"""
            synthesis_text = ready_synthesis(
                workspace,
                action_candidates=action_candidates,
                overlap_findings=overlap_findings,
            )
            synthesis.write_text(synthesis_text, encoding="utf-8")

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(synthesis.read_text(encoding="utf-8"), synthesis_text)
            plan = (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            blocks = parse_section_yaml_blocks(plan)
            dispositions = blocks["Candidate Disposition"]["dispositions"]
            self.assertEqual(len(dispositions), 3)
            self.assertEqual(
                [item["status"] for item in dispositions],
                ["ticket_created", "rejected", "deferred"],
            )
            for item in dispositions:
                self.assertIn(
                    item["status"],
                    {"ticket_created", "combined_into_ticket", "rejected", "deferred"},
                )
                self.assertTrue(item["reason"])
                self.assertTrue(item["evidence_refs"])
            self.assertIn(
                {"path": "notes/current.md", "locator": "line 1"},
                dispositions[0]["overlap_refs_checked"],
            )
            self.assertIn(
                {"path": "README.md", "note": "source-of-truth candidate"},
                dispositions[2]["source_of_truth_refs_checked"],
            )
            self.assertIn("notes/missing.md", dispositions[1]["reason"])
            self.assertIn("eligible for proposed ticket generation", dispositions[2]["reason"])
            self.assertEqual(
                blocks["Candidate Disposition"]["synthesis_feedback"]["summary"]["statuses"],
                {
                    "ticket_created": 1,
                    "combined_into_ticket": 0,
                    "rejected": 1,
                    "deferred": 1,
                },
            )
            self.assertTrue(
                blocks["Candidate Disposition"]["synthesis_feedback"][
                    "not_written_to_source_synthesis"
                ]
            )

    def test_targeted_verification_records_only_named_paths_without_recursive_scan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            docs = workspace / "docs"
            nested = docs / "nested"
            nested.mkdir(parents=True)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (docs / "index.md").write_text("Index\n", encoding="utf-8")
            (nested / "secret.md").write_text("Should not be opened\n", encoding="utf-8")
            (workspace / "unrelated.md").write_text("Should not be opened\n", encoding="utf-8")
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            action_candidates = """  - action: investigate
    target: "docs"
    evidence:
      - path: "docs"
        locator: "directory inventory"
    confidence: medium
    confidence_reason: "Directory may contain cleanup candidates."
"""
            synthesis.write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            plan = (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            blocks = parse_section_yaml_blocks(plan)
            opened_paths = blocks["Verification Scope"]["opened_paths"]
            self.assertEqual(
                opened_paths,
                [
                    {
                        "path": "docs",
                        "result": "opened_directory_direct_children_only",
                        "resolved_path": str(docs.resolve()),
                    }
                ],
            )
            self.assertNotIn("nested/secret.md", plan)
            self.assertNotIn("unrelated.md", plan)
            self.assertFalse((workspace / "tickets").exists())

    def test_ticket_files_are_created_only_under_root_tickets_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded by README."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket_dir = workspace / "tickets"
            self.assertTrue(ticket_dir.is_dir())
            tickets = sorted(ticket_dir.glob("WC-*.md"))
            self.assertEqual(len(tickets), 1)
            self.assertRegex(tickets[0].name, r"^WC-001-mark-stale-stale-md\.md$")
            self.assertFalse((workspace / ".workspace-cleanup-plan").exists())
            self.assertFalse(list(workspace.glob("WC-*.md")))
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            self.assertEqual(
                plan_blocks["Proposed Cleanup Tickets"]["tickets"][0]["path"],
                f"tickets/{tickets[0].name}",
            )

    def test_ticket_ids_continue_after_existing_ids_and_rerun_reuses_same_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            ticket_dir = workspace / "tickets"
            ticket_dir.mkdir()
            (ticket_dir / "WC-007-existing.md").write_text("# Existing\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "The note is superseded by README."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            first = self.run_plan(workspace)
            second = self.run_plan(workspace)

            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(
                sorted(path.name for path in ticket_dir.glob("WC-*.md")),
                ["WC-007-existing.md", "WC-008-mark-stale-stale-md.md"],
            )
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket_index = plan_blocks["Proposed Cleanup Tickets"]["tickets"][0]
            self.assertEqual(ticket_index["ticket_id"], "WC-008")
            self.assertFalse(ticket_index["created_now"])

    def test_duplicate_candidate_fingerprints_combine_into_one_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded by README."
  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded by README."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            tickets = sorted((workspace / "tickets").glob("WC-*.md"))
            self.assertEqual([ticket.name for ticket in tickets], ["WC-001-mark-stale-stale-md.md"])
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket_index = plan_blocks["Proposed Cleanup Tickets"]["tickets"]
            self.assertEqual(len(ticket_index), 1)
            self.assertEqual(ticket_index[0]["ticket_id"], "WC-001")
            dispositions = plan_blocks["Candidate Disposition"]["dispositions"]
            self.assertEqual(
                [disposition["status"] for disposition in dispositions],
                ["ticket_created", "combined_into_ticket"],
            )
            self.assertEqual(dispositions[1]["ticket_id"], "WC-001")
            self.assertEqual(dispositions[1]["ticket_path"], ticket_index[0]["path"])
            self.assertEqual(
                dispositions[1]["ticket_generation"]["status"],
                "combined_into_existing_ticket",
            )
            self.assertEqual(
                plan_blocks["Candidate Disposition"]["synthesis_feedback"]["summary"]["statuses"],
                {
                    "ticket_created": 1,
                    "combined_into_ticket": 1,
                    "rejected": 0,
                    "deferred": 0,
                },
            )

    def test_rerun_preserves_approved_executed_and_rejected_ticket_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            for name in ("approved.md", "executed.md", "rejected.md"):
                (workspace / name).write_text(f"{name}\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "approved.md"
    evidence:
      - path: "approved.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded."
  - action: mark_stale
    target: "executed.md"
    evidence:
      - path: "executed.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded."
  - action: mark_stale
    target: "rejected.md"
    evidence:
      - path: "rejected.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_paths = sorted((workspace / "tickets").glob("WC-*.md"))
            self.assertEqual(len(ticket_paths), 3)
            rewrite_ticket_lifecycle(
                ticket_paths[0],
                frontmatter_status="proposed",
                frontmatter_execution_approved=False,
                body_status="approved",
                body_execution_approved=True,
                marker="body-approved-state-must-survive",
            )
            rewrite_ticket_lifecycle(
                ticket_paths[1],
                frontmatter_status="executed",
                frontmatter_execution_approved=True,
                body_status="executed",
                body_execution_approved=True,
                marker="executed-state-must-survive",
            )
            rewrite_ticket_lifecycle(
                ticket_paths[2],
                frontmatter_status="rejected",
                frontmatter_execution_approved=False,
                body_status="rejected",
                body_execution_approved=False,
                marker="rejected-state-must-survive",
            )
            preserved_text = {path.name: path.read_text(encoding="utf-8") for path in ticket_paths}

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(
                preserved_text,
                {path.name: path.read_text(encoding="utf-8") for path in ticket_paths},
            )
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket_index = plan_blocks["Proposed Cleanup Tickets"]["tickets"]
            self.assertEqual(
                [ticket["status"] for ticket in ticket_index],
                ["approved", "executed", "rejected"],
            )
            self.assertEqual(
                [ticket["included_in_current_plan"] for ticket in ticket_index],
                [True, True, True],
            )
            self.assertEqual(
                [
                    disposition["ticket_generation"]["status"]
                    for disposition in plan_blocks["Candidate Disposition"]["dispositions"]
                ],
                ["existing_lifecycle_preserved"] * 3,
            )

    def test_rerun_refreshes_matching_unapproved_proposed_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            first_candidates = """  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Original stale rationale."
"""
            synthesis_path = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=first_candidates),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            original_ticket_id = ticket_yaml_block(ticket_path)["ticket_id"]
            self.assertIn("Original stale rationale.", ticket_path.read_text(encoding="utf-8"))

            second_candidates = first_candidates.replace(
                "Original stale rationale.",
                "Refreshed stale rationale.",
            )
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=second_candidates),
                encoding="utf-8",
            )
            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(ticket_yaml_block(ticket_path)["ticket_id"], original_ticket_id)
            self.assertIn("Refreshed stale rationale.", ticket_path.read_text(encoding="utf-8"))
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket_index = plan_blocks["Proposed Cleanup Tickets"]["tickets"][0]
            self.assertFalse(ticket_index["created_now"])
            self.assertTrue(ticket_index["refreshed_now"])
            self.assertTrue(ticket_index["included_in_current_plan"])

    def test_rerun_allocates_new_id_and_indexes_stale_proposed_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old-a.md").write_text("Old A\n", encoding="utf-8")
            (workspace / "old-b.md").write_text("Old B\n", encoding="utf-8")
            first_candidates = """  - action: mark_stale
    target: "old-a.md"
    evidence:
      - path: "old-a.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Old A is superseded."
"""
            synthesis_path = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=first_candidates),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

            second_candidates = """  - action: mark_stale
    target: "old-b.md"
    evidence:
      - path: "old-b.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Old B is superseded."
"""
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=second_candidates),
                encoding="utf-8",
            )
            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(
                sorted(path.name for path in (workspace / "tickets").glob("WC-*.md")),
                ["WC-001-mark-stale-old-a-md.md", "WC-002-mark-stale-old-b-md.md"],
            )
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket_index = plan_blocks["Proposed Cleanup Tickets"]["tickets"]
            self.assertEqual(
                [(ticket["ticket_id"], ticket["included_in_current_plan"]) for ticket in ticket_index],
                [("WC-002", True), ("WC-001", False)],
            )

    def test_rerun_does_not_delete_ticket_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded."
"""
            synthesis_path = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            manual_ticket = workspace / "tickets" / "WC-050-manual-ticket.md"
            manual_ticket.write_text("manual ticket\n", encoding="utf-8")

            synthesis_path.write_text(ready_synthesis(workspace), encoding="utf-8")
            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(
                sorted(path.name for path in (workspace / "tickets").glob("WC-*.md")),
                ["WC-001-mark-stale-stale-md.md", "WC-050-manual-ticket.md"],
            )
            self.assertEqual(manual_ticket.read_text(encoding="utf-8"), "manual ticket\n")

    def test_ticket_schema_is_proposed_unapproved_and_complete(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            action_candidates = """  - action: create_cleanup_issue
    target: "old.md"
    evidence:
      - path: "old.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The file needs a cleanup decision."
"""
            synthesis_path = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis_path.write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            ticket = ticket_yaml_block(ticket_path)
            self.assertEqual(ticket["status"], "proposed")
            self.assertFalse(ticket["execution_approved"])
            self.assertEqual(ticket["cleanup_type"], "investigate")
            for key in (
                "cleanup_type",
                "affected_paths",
                "evidence",
                "proposed_action",
                "acceptance_criteria",
                "rollback_notes",
                "source_synthesis",
                "source_plan",
            ):
                self.assertIn(key, ticket)
                self.assertTrue(ticket[key])
            self.assertEqual(ticket["source_synthesis"], str(synthesis_path.resolve()))
            self.assertEqual(
                ticket["source_plan"],
                str((workspace / "WORKSPACE_CLEANUP_PLAN.md").resolve()),
            )

    def test_proposed_ticket_is_not_execution_ready(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket = ticket_yaml_block(next((workspace / "tickets").glob("WC-*.md")))
            self.assertEqual(ticket["status"], "proposed")
            self.assertFalse(ticket["execution_approved"])
            self.assertEqual(ticket["blocking_questions"], [])
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertFalse(index_ticket["execution_readiness"]["ready"])
            self.assertTrue(
                index_ticket["execution_readiness"]["checks"][
                    "approval_state_matches_ticket_file"
                ]
            )
            self.assertFalse(
                index_ticket["execution_readiness"]["checks"]["approved_for_execution"]
            )
            self.assertEqual(refusal_codes(index_ticket), {"approval_not_granted"})

    def test_approved_true_matching_ticket_is_execution_ready(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="approved",
                frontmatter_execution_approved=True,
                body_status="approved",
                body_execution_approved=True,
            )

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertEqual(index_ticket["status"], "approved")
            self.assertTrue(index_ticket["execution_approved"])
            self.assertTrue(index_ticket["execution_readiness"]["ready"])
            self.assertEqual(index_ticket["refusal_conditions"], [])
            self.assertTrue(all(index_ticket["execution_readiness"]["checks"].values()))

    def test_current_plan_inclusion_is_required_for_execution_readiness(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old-a.md").write_text("Old A\n", encoding="utf-8")
            (workspace / "old-b.md").write_text("Old B\n", encoding="utf-8")
            synthesis = workspace / "WORKSPACE_SYNTHESIS.md"
            synthesis.write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old-a.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

            synthesis.write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old-b.md")),
                encoding="utf-8",
            )
            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            stale_ticket = [
                ticket
                for ticket in plan_ticket_index(workspace)
                if ticket["ticket_id"] == "WC-001"
            ][0]
            self.assertFalse(stale_ticket["included_in_current_plan"])
            self.assertFalse(stale_ticket["execution_readiness"]["ready"])
            self.assertIn("not_in_current_plan", refusal_codes(stale_ticket))
            self.assertFalse(
                stale_ticket["execution_readiness"]["checks"]["included_in_current_plan"]
            )

    def test_affected_paths_must_exist_for_execution_readiness(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="approved",
                frontmatter_execution_approved=True,
                body_status="approved",
                body_execution_approved=True,
            )
            rewrite_ticket_contract(
                ticket_path,
                frontmatter_updates={"affected_paths": ["missing.md"]},
                body_updates={"affected_paths": ["missing.md"]},
            )

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertFalse(index_ticket["execution_readiness"]["ready"])
            self.assertIn("affected_path_missing", refusal_codes(index_ticket))
            self.assertFalse(index_ticket["execution_readiness"]["checks"]["affected_paths_exist"])

    def test_action_acceptance_and_rollback_are_required_for_execution_readiness(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="approved",
                frontmatter_execution_approved=True,
                body_status="approved",
                body_execution_approved=True,
            )
            rewrite_ticket_contract(
                ticket_path,
                body_updates={
                    "proposed_action": "",
                    "acceptance_criteria": [],
                    "rollback_notes": [],
                },
            )

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertFalse(index_ticket["execution_readiness"]["ready"])
            codes = refusal_codes(index_ticket)
            self.assertIn("specific_action_missing", codes)
            self.assertIn("acceptance_criteria_missing", codes)
            self.assertIn("rollback_notes_missing", codes)
            checks = index_ticket["execution_readiness"]["checks"]
            self.assertFalse(checks["specific_action_present"])
            self.assertFalse(checks["acceptance_criteria_present"])
            self.assertFalse(checks["rollback_notes_present"])

    def test_blocking_questions_are_execution_refusals(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="approved",
                frontmatter_execution_approved=True,
                body_status="approved",
                body_execution_approved=True,
            )
            rewrite_ticket_contract(
                ticket_path,
                body_updates={"blocking_questions": ["Who owns this cleanup?"]},
            )

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertFalse(index_ticket["execution_readiness"]["ready"])
            self.assertIn("blocking_questions_present", refusal_codes(index_ticket))
            self.assertFalse(index_ticket["execution_readiness"]["checks"]["no_blocking_questions"])

    def test_inconsistent_approval_state_is_execution_refusal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )
            first = self.run_plan(workspace)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            rewrite_ticket_lifecycle(
                ticket_path,
                frontmatter_status="proposed",
                frontmatter_execution_approved=False,
                body_status="approved",
                body_execution_approved=True,
            )

            second = self.run_plan(workspace)

            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            index_ticket = plan_ticket_index(workspace)[0]
            self.assertFalse(index_ticket["execution_readiness"]["ready"])
            self.assertIn("approval_state_mismatch", refusal_codes(index_ticket))
            self.assertFalse(
                index_ticket["execution_readiness"]["checks"][
                    "approval_state_matches_ticket_file"
                ]
            )

    def test_execution_readiness_does_not_require_approval_audit_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "old.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=mark_stale_candidate("old.md")),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            ticket = ticket_yaml_block(next((workspace / "tickets").glob("WC-*.md")))
            metadata_keys = recursive_keys(plan_blocks) | recursive_keys(ticket)
            self.assertFalse(
                metadata_keys
                & {
                    "approval_audit",
                    "approval_metadata",
                    "approved_by",
                    "approved_at",
                    "approval_actor",
                }
            )

    def test_ticket_cleanup_types_use_allowed_v1_vocabulary(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            docs = workspace / "docs"
            docs.mkdir()
            (docs / "xref.md").write_text("Link target\n", encoding="utf-8")
            (workspace / "stale.md").write_text("Old note\n", encoding="utf-8")
            (workspace / "duplicate.md").write_text("Duplicate note\n", encoding="utf-8")
            (workspace / "review.md").write_text("Needs decision\n", encoding="utf-8")
            action_candidates = """  - action: cross_link
    target: "docs/xref.md"
    evidence:
      - path: "docs/xref.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "Readers need a cross-link to README."
  - action: mark_stale
    target: "stale.md"
    evidence:
      - path: "stale.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The note is superseded by README."
  - action: stage_deletion_candidate
    target: "duplicate.md"
    replacement: "README.md"
    evidence:
      - path: "duplicate.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The file appears duplicative."
  - action: create_cleanup_issue
    target: "review.md"
    evidence:
      - path: "review.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The file needs a cleanup decision."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket_paths = sorted((workspace / "tickets").glob("WC-*.md"))
            cleanup_types = {ticket_yaml_block(path)["cleanup_type"] for path in ticket_paths}
            self.assertEqual(
                cleanup_types,
                {"cross_link", "mark_stale", "delete_candidate", "investigate"},
            )
            self.assertTrue(cleanup_types <= ALLOWED_CLEANUP_TYPES)
            self.assertNotIn("archive", cleanup_types)

    def test_one_ticket_can_cover_one_coherent_multi_path_decision(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            docs = workspace / "docs"
            docs.mkdir()
            (docs / "old.md").write_text("Old version\n", encoding="utf-8")
            (docs / "new.md").write_text("New version\n", encoding="utf-8")
            action_candidates = """  - action: propose_consolidation
    target: "docs/old.md"
    survivor_target: "docs/new.md"
    preserve_requirements:
      - "Preserve the old version's workflow-specific details before consolidation."
    evidence:
      - path: "docs/old.md"
        locator: "line 1"
      - path: "docs/new.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The two files describe the same workflow."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(
                    workspace,
                    action_candidates=action_candidates,
                    overlap_findings="""  - overlap_class: bloating
    summary: "The old and new docs repeat the same workflow."
    evidence:
      - path: "docs/old.md"
        locator: "line 1"
      - path: "docs/new.md"
        locator: "line 1"
    confidence: high
""",
                ),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            tickets = sorted((workspace / "tickets").glob("WC-*.md"))
            self.assertEqual(len(tickets), 1)
            ticket = ticket_yaml_block(tickets[0])
            self.assertEqual(ticket["cleanup_type"], "consolidate")
            self.assertEqual(ticket["affected_paths"], ["docs/new.md", "docs/old.md"])
            self.assertEqual(ticket["survivor_target"], "docs/new.md")
            self.assertEqual(
                ticket["preserve_requirements"],
                ["Preserve the old version's workflow-specific details before consolidation."],
            )

    def test_archive_candidate_converts_without_emitting_archive_cleanup_type(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "history.md").write_text("Historical note\n", encoding="utf-8")
            (workspace / "duplicate.md").write_text("Duplicate note\n", encoding="utf-8")
            action_candidates = """  - action: propose_archive
    target: "history.md"
    evidence:
      - path: "history.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "This superseded historical note should not stay active."
  - action: propose_archive
    target: "duplicate.md"
    replacement: "README.md"
    evidence:
      - path: "duplicate.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "This looks like a duplicate backup copy."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket_paths = sorted((workspace / "tickets").glob("WC-*.md"))
            cleanup_types = [ticket_yaml_block(path)["cleanup_type"] for path in ticket_paths]
            self.assertEqual(cleanup_types, ["mark_stale", "delete_candidate"])
            self.assertTrue(set(cleanup_types) <= ALLOWED_CLEANUP_TYPES)
            self.assertNotIn("archive", cleanup_types)
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            self.assertNotIn(
                "archive",
                {
                    ticket["cleanup_type"]
                    for ticket in plan_blocks["Proposed Cleanup Tickets"]["tickets"]
                },
            )

    def test_ambiguous_archive_candidate_becomes_investigate_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "review-later.md").write_text("Maybe move later\n", encoding="utf-8")
            action_candidates = """  - action: propose_archive
    target: "review-later.md"
    evidence:
      - path: "review-later.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The synthesis thinks this may belong elsewhere, but the final cleanup action is unclear."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ticket_path = next((workspace / "tickets").glob("WC-*.md"))
            ticket = ticket_yaml_block(ticket_path)
            self.assertEqual(ticket["cleanup_type"], "investigate")
            self.assertIn("do not archive by default", ticket["proposed_action"])

    def test_useful_summary_and_reinforcing_overlap_do_not_consolidate_by_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            docs = workspace / "docs"
            docs.mkdir()
            (docs / "summary.md").write_text("Useful summary\n", encoding="utf-8")
            (docs / "canonical.md").write_text("Canonical detail\n", encoding="utf-8")
            (docs / "reinforcing.md").write_text("Reinforcing note\n", encoding="utf-8")
            action_candidates = """  - action: propose_consolidation
    target: "docs/summary.md"
    evidence:
      - path: "docs/summary.md"
        locator: "line 1"
      - path: "docs/canonical.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "These files overlap."
  - action: propose_consolidation
    target: "docs/reinforcing.md"
    evidence:
      - path: "docs/reinforcing.md"
        locator: "line 1"
      - path: "docs/canonical.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "These files overlap."
"""
            overlap_findings = """  - overlap_class: useful_summary
    summary: "The summary helps readers even though it overlaps with the canonical file."
    evidence:
      - path: "docs/summary.md"
        locator: "line 1"
      - path: "docs/canonical.md"
        locator: "line 1"
    confidence: high
  - overlap_class: reinforcing
    summary: "The reinforcing note adds context and should not be consolidated by default."
    evidence:
      - path: "docs/reinforcing.md"
        locator: "line 1"
      - path: "docs/canonical.md"
        locator: "line 1"
    confidence: high
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(
                    workspace,
                    action_candidates=action_candidates,
                    overlap_findings=overlap_findings,
                ),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((workspace / "tickets").exists())
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            dispositions = plan_blocks["Candidate Disposition"]["dispositions"]
            self.assertEqual([item["status"] for item in dispositions], ["deferred", "deferred"])
            self.assertTrue(
                all(
                    item["ticket_generation"]["reason"]
                    == "Useful-summary or reinforcing overlap is preserved by default, so consolidation stays deferred."
                    for item in dispositions
                )
            )
            self.assertEqual(plan_blocks["Proposed Cleanup Tickets"]["tickets"], [])

    def test_consolidation_requires_bloating_or_conflicting_overlap(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            docs = workspace / "docs"
            docs.mkdir()
            (docs / "old.md").write_text("Old version\n", encoding="utf-8")
            (docs / "new.md").write_text("New version\n", encoding="utf-8")
            action_candidates = """  - action: propose_consolidation
    target: "docs/old.md"
    survivor_target: "docs/new.md"
    preserve_requirements:
      - "Preserve unique setup notes from the old file."
    evidence:
      - path: "docs/old.md"
        locator: "line 1"
      - path: "docs/new.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The files overlap, but not in a bloating/conflicting way."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((workspace / "tickets").exists())
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            disposition = plan_blocks["Candidate Disposition"]["dispositions"][0]
            self.assertEqual(disposition["status"], "deferred")
            self.assertEqual(
                disposition["ticket_generation"]["reason"],
                "Consolidation requires overlap classified as bloating or conflicting.",
            )

    def test_consolidation_requires_survivor_and_preserve_requirements(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            docs = workspace / "docs"
            docs.mkdir()
            for name in ("old-a.md", "new-a.md", "old-b.md", "new-b.md"):
                (docs / name).write_text(f"{name}\n", encoding="utf-8")
            action_candidates = """  - action: propose_consolidation
    target: "docs/old-a.md"
    preserve_requirements:
      - "Keep setup warnings from old-a."
    evidence:
      - path: "docs/old-a.md"
        locator: "line 1"
      - path: "docs/new-a.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The files conflict."
  - action: propose_consolidation
    target: "docs/old-b.md"
    survivor_target: "docs/new-b.md"
    evidence:
      - path: "docs/old-b.md"
        locator: "line 1"
      - path: "docs/new-b.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The files conflict."
"""
            overlap_findings = """  - overlap_class: conflicting
    summary: "Old A and new A conflict."
    evidence:
      - path: "docs/old-a.md"
        locator: "line 1"
      - path: "docs/new-a.md"
        locator: "line 1"
    confidence: high
  - overlap_class: conflicting
    summary: "Old B and new B conflict."
    evidence:
      - path: "docs/old-b.md"
        locator: "line 1"
      - path: "docs/new-b.md"
        locator: "line 1"
    confidence: high
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(
                    workspace,
                    action_candidates=action_candidates,
                    overlap_findings=overlap_findings,
                ),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((workspace / "tickets").exists())
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            reasons = [
                item["ticket_generation"]["reason"]
                for item in plan_blocks["Candidate Disposition"]["dispositions"]
            ]
            self.assertEqual(
                reasons,
                [
                    "Consolidation requires a survivor target before a proposed ticket can be emitted.",
                    "Consolidation requires preserve requirements before a proposed ticket can be emitted.",
                ],
            )

    def test_delete_candidate_safety_fields_allow_replacement_recovery_and_generated_cache(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "duplicate.md").write_text("Duplicate note\n", encoding="utf-8")
            backups = workspace / "backups"
            backups.mkdir()
            (backups / "recover.md").write_text("Recoverable copy\n", encoding="utf-8")
            (workspace / "recoverable.md").write_text("Recoverable note\n", encoding="utf-8")
            cache_dir = workspace / ".cache"
            cache_dir.mkdir()
            (cache_dir / "render.json").write_text("{}\n", encoding="utf-8")
            action_candidates = """  - action: stage_deletion_candidate
    target: "duplicate.md"
    replacement: "README.md"
    evidence:
      - path: "duplicate.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "README replaces this duplicate note."
  - action: stage_deletion_candidate
    target: "recoverable.md"
    recovery_path: "backups/recover.md"
    evidence:
      - path: "recoverable.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The recovery path is available."
  - action: stage_deletion_candidate
    target: ".cache/render.json"
    generated_export_cache_rationale: "Generated cache output can be recreated."
    evidence:
      - path: ".cache/render.json"
        locator: "line 1"
    confidence: high
    confidence_reason: "This is generated cache output."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            tickets = [ticket_yaml_block(path) for path in sorted((workspace / "tickets").glob("WC-*.md"))]
            self.assertEqual([ticket["cleanup_type"] for ticket in tickets], ["delete_candidate"] * 3)
            self.assertEqual(tickets[0]["replacement"], "README.md")
            self.assertIsNone(tickets[0]["recovery_path"])
            self.assertIsNone(tickets[0]["generated_export_cache_rationale"])
            self.assertEqual(tickets[1]["recovery_path"], "backups/recover.md")
            self.assertIsNone(tickets[1]["replacement"])
            self.assertIsNone(tickets[1]["generated_export_cache_rationale"])
            self.assertEqual(
                tickets[2]["generated_export_cache_rationale"],
                "Generated cache output can be recreated.",
            )
            self.assertIsNone(tickets[2]["replacement"])
            self.assertIsNone(tickets[2]["recovery_path"])

    def test_unsafe_deletion_like_candidate_stays_deferred_without_delete_ticket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "maybe-delete.md").write_text("Maybe delete\n", encoding="utf-8")
            action_candidates = """  - action: stage_deletion_candidate
    target: "maybe-delete.md"
    evidence:
      - path: "maybe-delete.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The synthesis vaguely suggests deletion."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((workspace / "tickets").exists())
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            disposition = plan_blocks["Candidate Disposition"]["dispositions"][0]
            self.assertEqual(disposition["status"], "deferred")
            self.assertEqual(disposition["ticket_generation"]["status"], "not_emitted")
            self.assertEqual(
                disposition["ticket_generation"]["reason"],
                "Delete-candidate tickets require a replacement, recovery path, or generated/export/cache rationale.",
            )

    def test_weak_or_underspecified_candidates_stay_only_in_plan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "README.md").write_text("# Workspace\n", encoding="utf-8")
            (workspace / "maybe.md").write_text("Maybe stale\n", encoding="utf-8")
            action_candidates = """  - action: mark_stale
    target: "maybe.md"
    evidence:
      - path: "maybe.md"
        locator: "line 1"
    confidence: low
    confidence_reason: "The synthesis was unsure."
  - action: investigate
    target: "README.md"
    evidence:
      - path: "README.md"
        locator: "line 1"
    confidence: medium
    confidence_reason: "Needs more review before a cleanup decision exists."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse((workspace / "tickets").exists())
            plan_blocks = parse_section_yaml_blocks(
                (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8")
            )
            self.assertEqual(plan_blocks["Proposed Cleanup Tickets"]["tickets"], [])
            dispositions = plan_blocks["Candidate Disposition"]["dispositions"]
            self.assertEqual([item["status"] for item in dispositions], ["deferred", "deferred"])
            self.assertTrue(
                all(item["ticket_generation"]["status"] == "not_emitted" for item in dispositions)
            )

    def test_not_ready_synthesis_does_not_create_plan(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace).replace("cleanup_plan_ready: true", "cleanup_plan_ready: false"),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 1)
            self.assertIn("STOP", result.stdout)
            self.assertFalse((workspace / "WORKSPACE_CLEANUP_PLAN.md").exists())
            self.assertEqual(sorted(path.name for path in workspace.iterdir()), ["WORKSPACE_SYNTHESIS.md"])

    def test_planning_does_not_mutate_source_files_or_execute_cleanup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace = Path(tmpdir)
            readme = workspace / "README.md"
            target = workspace / "delete-candidate.md"
            readme.write_text("# Workspace\n", encoding="utf-8")
            target.write_text("Potential duplicate\n", encoding="utf-8")
            before = {
                path: (path.read_text(encoding="utf-8"), file_digest(path))
                for path in (readme, target)
            }
            action_candidates = """  - action: stage_deletion_candidate
    target: "delete-candidate.md"
    replacement: "README.md"
    evidence:
      - path: "delete-candidate.md"
        locator: "line 1"
    confidence: high
    confidence_reason: "The file appears duplicative."
"""
            (workspace / "WORKSPACE_SYNTHESIS.md").write_text(
                ready_synthesis(workspace, action_candidates=action_candidates),
                encoding="utf-8",
            )

            result = self.run_plan(workspace)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(target.exists())
            self.assertEqual(
                before,
                {
                    path: (path.read_text(encoding="utf-8"), file_digest(path))
                    for path in (readme, target)
                },
            )
            self.assertFalse((workspace / "WORKSPACE_CLEANUP_EXECUTION_MANIFEST.md").exists())
            self.assertIn("No cleanup execution is approved by this plan.", (workspace / "WORKSPACE_CLEANUP_PLAN.md").read_text(encoding="utf-8"))
            ticket = ticket_yaml_block(next((workspace / "tickets").glob("WC-*.md")))
            self.assertEqual(ticket["cleanup_type"], "delete_candidate")
            self.assertEqual(ticket["status"], "proposed")
            self.assertFalse(ticket["execution_approved"])


if __name__ == "__main__":
    unittest.main()
