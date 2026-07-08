#!/usr/bin/env python3
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


SKILL_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = SKILL_ROOT / "scripts" / "validate_workspace_synthesis.py"
FIXTURES = SKILL_ROOT / "tests" / "fixtures"

VALID_FIXTURES = [
    "no-orientation",
    "stale-orientation",
    "mixed-code-docs",
    "nested-workspace",
    "existing-synthesis-overwrite",
    "skipped-noise",
]


class RenderedFixture:
    def __init__(self, test_case, name):
        source = FIXTURES / name
        self.tmpdir = tempfile.TemporaryDirectory()
        test_case.addCleanup(self.tmpdir.cleanup)
        self.path = Path(self.tmpdir.name) / name
        shutil.copytree(source, self.path)
        templates = list(self.path.rglob("WORKSPACE_SYNTHESIS.template.md"))
        if len(templates) != 1:
            raise AssertionError(f"{name} must contain exactly one WORKSPACE_SYNTHESIS.template.md")
        self.template = templates[0]
        self.workspace = self.template.parent
        self.artifact = self.workspace / "WORKSPACE_SYNTHESIS.md"
        content = self.template.read_text(encoding="utf-8").replace(
            "__WORKSPACE_ROOT__", self.workspace.as_posix()
        )
        self.artifact.write_text(content, encoding="utf-8")
        self.template.unlink()


def run_validator(path):
    return subprocess.run(
        [sys.executable, str(VALIDATOR), str(path)],
        text=True,
        capture_output=True,
        check=False,
    )


def artifact_parts(path):
    text = path.read_text(encoding="utf-8")
    _, frontmatter_text, body = text.split("---", 2)
    frontmatter = yaml.safe_load(frontmatter_text)
    sections = {}
    current = None
    collected = []
    for line in body.splitlines():
        if line.startswith("## "):
            if current:
                sections[current] = "\n".join(collected).strip()
            current = line[3:].strip()
            collected = []
        elif current:
            collected.append(line)
    if current:
        sections[current] = "\n".join(collected).strip()
    return frontmatter, sections


def yaml_block(section_text):
    start = section_text.index("```yaml") + len("```yaml")
    end = section_text.index("```", start)
    return yaml.safe_load(section_text[start:end]) or {}


def collect_paths(value):
    paths = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "path" and isinstance(child, str):
                paths.append(child)
            else:
                paths.extend(collect_paths(child))
    elif isinstance(value, list):
        for child in value:
            paths.extend(collect_paths(child))
    return paths


class WorkspaceSynthesisFixtureTest(unittest.TestCase):
    def test_representative_fixture_artifacts_validate(self):
        for fixture in VALID_FIXTURES:
            with self.subTest(fixture=fixture):
                rendered = RenderedFixture(self, fixture)
                result = run_validator(rendered.artifact)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_incomplete_invalid_vocab_fixture_warns_and_blocks_cleanup_readiness(self):
        rendered = RenderedFixture(self, "readiness-false-invalid-vocab")
        result = run_validator(rendered.artifact)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("warning", result.stdout)
        self.assertIn("invalid action", result.stdout)

        frontmatter, _ = artifact_parts(rendered.artifact)
        self.assertEqual(frontmatter["synthesis_state"], "incomplete")
        self.assertFalse(frontmatter["cleanup_plan_ready"])

    def test_nested_workspace_artifact_does_not_reference_parent_paths(self):
        rendered = RenderedFixture(self, "nested-workspace")
        self.assertEqual(rendered.workspace.name, "child")

        _, sections = artifact_parts(rendered.artifact)
        for section_text in sections.values():
            if "```yaml" not in section_text:
                continue
            for path in collect_paths(yaml_block(section_text)):
                with self.subTest(path=path):
                    self.assertFalse(path.startswith("../"))
                    self.assertFalse(Path(path).is_absolute())

    def test_downstream_consumer_can_use_ready_fixture_without_full_rescan(self):
        rendered = RenderedFixture(self, "mixed-code-docs")
        result = run_validator(rendered.artifact)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        frontmatter, sections = artifact_parts(rendered.artifact)
        self.assertTrue(frontmatter["cleanup_plan_ready"])
        source_map = yaml_block(sections["Source-of-Truth Map"])
        relationships = yaml_block(sections["Relationship Inventory"])
        overlaps = yaml_block(sections["Overlap Classification"])
        actions = yaml_block(sections["Action Candidates"])

        self.assertGreaterEqual(len(source_map["candidates"]), 2)
        self.assertGreaterEqual(len(relationships["relationships"]), 3)
        self.assertGreaterEqual(len(overlaps["findings"]), 1)
        self.assertGreaterEqual(len(actions["candidates"]), 2)

        evidence_paths = []
        for collection, key in [
            (source_map, "candidates"),
            (relationships, "relationships"),
            (overlaps, "findings"),
            (actions, "candidates"),
        ]:
            for item in collection[key]:
                evidence_paths.extend(collect_paths(item.get("evidence", [])))
        self.assertGreater(len(evidence_paths), 0)
        for path in evidence_paths:
            with self.subTest(path=path):
                self.assertTrue((rendered.workspace / path).exists())

    def test_skipped_noise_fixture_records_skipped_areas_without_deep_reading_them(self):
        rendered = RenderedFixture(self, "skipped-noise")
        for skipped_dir in ["node_modules", "dist", ".venv"]:
            self.assertTrue((rendered.workspace / skipped_dir).is_dir())

        _, sections = artifact_parts(rendered.artifact)
        coverage = yaml_block(sections["Coverage"])
        skipped = {item["path"] for item in coverage["skipped"]}
        self.assertIn("node_modules", skipped)
        self.assertIn("dist", skipped)
        self.assertIn(".venv", skipped)

        for item in coverage["deep_read"]:
            self.assertFalse(item["path"].startswith(("node_modules/", "dist/", ".venv/")))

    def test_existing_synthesis_overwrite_fixture_has_no_history_artifacts(self):
        rendered = RenderedFixture(self, "existing-synthesis-overwrite")
        result = run_validator(rendered.artifact)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        text = rendered.artifact.read_text(encoding="utf-8")
        self.assertNotIn("Revision History", text)
        self.assertNotIn("Delta Log", text)
        self.assertNotIn("Carried Forward", text)
        self.assertEqual(
            [path.name for path in rendered.workspace.glob("WORKSPACE_SYNTHESIS*.md")],
            ["WORKSPACE_SYNTHESIS.md"],
        )


if __name__ == "__main__":
    unittest.main()
