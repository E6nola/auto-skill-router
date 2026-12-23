import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import skill_router as sr  # noqa: E402


def make_skill(root: Path, folder: str, content: str) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    p = d / "SKILL.md"
    p.write_text(content, encoding="utf-8")
    return p


class TestSkillRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.skills = Path(self.tmp.name) / "skills"
        self.skills.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_audit_flags_missing_and_weak_descriptions(self) -> None:
        make_skill(
            self.skills,
            "good-skill",
            '---\nname: good-skill\ndescription: "Audit repos for leaked secrets and PII before publishing. Use when running git push or sharing screenshots."\n---\nBody',
        )
        make_skill(
            self.skills,
            "weak-skill",
            "---\nname: weak-skill\ndescription: Short helper.\n---\nBody",
        )
        make_skill(
            self.skills,
            "broken-skill",
            "# No frontmatter here\n",
        )

        found = sr.discover_skills(self.skills)
        report = sr.audit_skills(found)
        codes = {(f["skill"], f["code"]) for f in report["findings"]}

        self.assertEqual(report["total_skills"], 3)
        self.assertIn(("broken-skill", "MISSING_FRONTMATTER"), codes)
        self.assertIn(("weak-skill", "SHORT_DESCRIPTION"), codes)
        self.assertIn(("weak-skill", "MISSING_TRIGGER_PHRASE"), codes)
        self.assertFalse(any(f["skill"] == "good-skill" for f in report["findings"]))
        self.assertLess(report["health_score"], 100)

    def test_audit_detects_duplicate_names(self) -> None:
        make_skill(
            self.skills,
            "alpha",
            '---\nname: dup\ndescription: "First duplicate skill for testing audits. Use when testing duplicate detection."\n---\n',
        )
        make_skill(
            self.skills,
            "beta",
            '---\nname: dup\ndescription: "Second duplicate skill for testing audits. Use when testing duplicate detection."\n---\n',
        )
        report = sr.audit_skills(sr.discover_skills(self.skills))
        codes = [f["code"] for f in report["findings"]]
        self.assertIn("DUPLICATE_NAME", codes)

    def test_compile_budget_and_idempotent_inject(self) -> None:
        make_skill(
            self.skills,
            "security-audit",
            '---\nname: security-audit\ndescription: "Scan repos for secrets and PII. Use before git push or public release."\n---\n',
        )
        make_skill(
            self.skills,
            "ui-design",
            '---\nname: ui-design\ndescription: "Design and polish web UIs. Use when building landing pages or dashboards."\n---\n',
        )
        triggers = {
            "security-audit": {
                "priority": True,
                "when": "Before git push or sharing screenshots",
                "keywords": ["git push", "secret", "pii"],
            }
        }
        block = sr.compile_rule_block(
            sr.discover_skills(self.skills),
            triggers,
            max_bytes=1200,
            only_priority=True,
        )
        self.assertIn("security-audit", block)
        self.assertNotIn("ui-design", block)
        self.assertLessEqual(len(block.encode("utf-8")), 1200)

        target = Path(self.tmp.name) / "AGENTS.md"
        target.write_text("# My Rules\nKeep edits minimal.\n", encoding="utf-8")
        action1 = sr.inject_block(target, block)
        content1 = target.read_text(encoding="utf-8")
        action2 = sr.inject_block(target, block)
        content2 = target.read_text(encoding="utf-8")

        self.assertEqual(action1, "appended")
        self.assertEqual(action2, "updated")
        self.assertEqual(content1, content2)
        self.assertIn("Keep edits minimal.", content2)

    def test_match_ranks_relevant_skill_first(self) -> None:
        make_skill(
            self.skills,
            "security-audit",
            '---\nname: security-audit\ndescription: "Scan repos for secrets and PII before publishing. Use before git push or screenshots."\n---\n',
        )
        make_skill(
            self.skills,
            "pdf-tools",
            '---\nname: pdf-tools\ndescription: "Extract text, merge, split, and OCR PDF files. Use when working with PDF documents."\n---\n',
        )
        triggers = {
            "security-audit": {
                "priority": True,
                "keywords": ["git push", "pii"],
            }
        }
        hits = sr.match_prompt(
            "please check this repo for pii before git push",
            sr.discover_skills(self.skills),
            triggers,
        )
        self.assertTrue(hits)
        self.assertEqual(hits[0]["skill"], "security-audit")

    def test_load_triggers_wrapper_object(self) -> None:
        cfg_path = Path(self.tmp.name) / "triggers.json"
        cfg_path.write_text(
            json.dumps({"skills": {"a": {"priority": True}}}), encoding="utf-8"
        )
        loaded = sr.load_triggers(cfg_path)
        self.assertEqual(loaded, {"a": {"priority": True}})


if __name__ == "__main__":
    unittest.main()
