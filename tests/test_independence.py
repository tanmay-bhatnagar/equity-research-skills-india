"""Offline checks for package independence and separate refresh boundaries."""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))
from archive_cycle import archive


class Independence(unittest.TestCase):
    def isolated(self, side, omitted, cases):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            shutil.copytree(ROOT / side, base / side)
            shutil.copytree(ROOT / "shared", base / "shared",
                            ignore=shutil.ignore_patterns("__pycache__", *omitted))
            (base / "tests").mkdir()
            for name in {"test_quality", cases[0]}:
                shutil.copyfile(ROOT / "tests" / (name + ".py"), base / "tests" / (name + ".py"))
            for path in base.rglob("*.md"):
                for url in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                    if "://" not in url and not url.startswith("#"):
                        self.assertTrue((path.parent / url.split("#")[0]).exists(), str(path) + " " + url)
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", *cases],
                                    cwd=base / "tests", text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_company_alone(self):
        self.isolated("company", ["industry55.py", "collection_review.py"],
                      ["test_company57", "test_quality.Quality.test_integrated_company57",
                       "test_quality.Quality.test_transcripts"])

    def test_industry_alone(self):
        self.isolated("industry", ["company57.py"],
                      ["test_industry55", "test_quality.Quality.test_lean_gates",
                       "test_quality.Quality.test_lean_intake", "test_quality.Quality.test_collector",
                       "test_quality.Quality.test_coverage_stop_and_reapproval"])

    def test_refresh_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".industry-research-root").touch()
            firm, sector = root/"company"/"example", root/"industry"/"example"
            for target in (firm, sector):
                (target / "processed").mkdir(parents=True)
                (target / "processed"/"evidence").write_text(target.parent.name)
                (target / "archive"/"old").mkdir(parents=True)
            with self.assertRaises(ValueError): archive(firm,root,"industry",True)
            with self.assertRaises(ValueError): archive(sector,root,"stock",True)
            a = Path(archive(sector,root,"industry",True)["archive"])
            self.assertEqual((firm/"processed"/"evidence").read_text(), "company")
            b = Path(archive(firm,root,"stock",True)["archive"])
            self.assertEqual((a/"processed"/"evidence").read_text(), "industry")
            self.assertEqual((b/"processed"/"evidence").read_text(), "company")
            for target in (firm, sector):
                self.assertTrue((target/"archive"/"old").is_dir())
