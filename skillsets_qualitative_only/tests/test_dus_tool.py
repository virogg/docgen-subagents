import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "dus-qualitative"
GUIDE = """# Source guide

### Create a value

Create a value to store text. The [source](../Source.java#L1) shows its type.
Read the [missing line](../Source.java#L9) for background.

Use the value in your app. Keep the result for later use.

```java
class Example {
    public String value() {
        return "text";
    }
}
```
"""


class DusToolTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        installed = self.repo / ".agents/skills/dus-qualitative"
        shutil.copytree(SKILL, installed)
        self.tool = installed / "scripts/dus_tool.py"
        self.output = self.repo / "dus-run"
        (self.repo / "Source.java").write_text("class Source {}\n", encoding="utf-8")
        docs = self.repo / "docs"
        docs.mkdir()
        (docs / "guide.md").write_text(GUIDE, encoding="utf-8")
        self.run_tool("prepare", "--repo", ".", "--document", "docs/guide.md", "--output", self.output)
        self.worker = self.read("qualitative-input.json")
        self.judgments = {
            "texts": [{"id": row["id"], "intent": 1, "frequency": 1, "reason": "Explains the purpose."}
                      for row in self.worker["groups"]],
            "paragraphs": [{"id": row["id"], "voice": 1, "density": 1, "reason": "Direct prose."}
                           for row in self.worker["paragraphs"]],
            "code_snippets": [{"id": row["id"], "score": 1, "reason": "Illustrates the type."}
                              for row in self.worker["code_snippets"]],
        }

    def run_tool(self, *args, check=True):
        return subprocess.run([sys.executable, "-B", str(self.tool), *map(str, args)],
                              cwd=self.repo, capture_output=True, text=True, check=check)

    def read(self, filename):
        return json.loads((self.output / filename).read_text(encoding="utf-8"))

    def score(self, *, check=True):
        (self.output / "judgments.json").write_text(json.dumps(self.judgments), encoding="utf-8")
        return self.run_tool("score", "--output", self.output, check=check)

    def test_installed_tool_splits_measurements_and_scores_all_items(self):
        self.assertEqual(set(self.worker), {"groups", "paragraphs", "code_snippets", "code_errors_summary"})
        self.assertEqual(len(self.worker["paragraphs"]), 2)
        for row in self.worker["paragraphs"]:
            self.assertEqual(row["group_id"], self.worker["groups"][0]["id"])
            self.assertNotIn("readability", row)
        saved = self.read("prepared.json")
        saved["paragraph_stats"][0].update(paragraph_flesch_reading_ease=33.66, count_of_long_sents=0)
        (self.output / "prepared.json").write_text(json.dumps(saved), encoding="utf-8")

        result = json.loads(self.score().stdout)
        self.assertEqual(result, self.read("dus-result.json"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["items"]["paragraphs"][0]["readability"], 0.5)
        self.assertEqual(result["filepaths_score"], 0.5)
        self.assertGreater(result["final_dus_score"], 0)

    def test_missing_judgment_is_rejected(self):
        self.judgments["texts"].clear()
        process = self.score(check=False)
        self.assertEqual(process.returncode, 1)
        self.assertIn("texts IDs", process.stderr)
        self.assertFalse((self.output / "dus-result.json").exists())


if __name__ == "__main__":
    unittest.main()
