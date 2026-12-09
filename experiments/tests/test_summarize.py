import io
import unittest
from pathlib import Path

from experiments.summarize import read_runs, render_table, summarize


class SummaryTests(unittest.TestCase):
    def test_completed_runs_and_matched_deltas(self):
        rows = read_runs(io.StringIO(
            "block,arm,complete,wall_seconds,total_tokens\n"
            "1,inline,true,10,100\n"
            "1,split,true,15,200\n"
            "2,inline,true,20,300\n"
            "2,split,true,25,\n"
            "3,inline,true,60,900\n"
            "3,split,false,90,1200\n"
        ))
        summary = summarize(rows, baseline="inline")
        arms = summary["arms"]
        self.assertEqual(arms["split"]["completed"], 2)
        self.assertEqual(arms["split"]["runs"], 3)
        self.assertEqual(arms["split"]["metrics"]["wall_seconds"]["mean"], 20)
        self.assertEqual(arms["split"]["metrics"]["wall_seconds"]["median"], 20)
        self.assertAlmostEqual(arms["split"]["metrics"]["wall_seconds"]["sample_stdev"], 7.0710678118654755)
        self.assertIsNone(arms["split"]["metrics"]["total_tokens"]["sample_stdev"])

        paired = summary["paired_vs_baseline"]["split"]
        self.assertEqual(paired["wall_seconds"]["n"], 2)
        self.assertEqual(paired["wall_seconds"]["mean_delta"], 5)
        self.assertAlmostEqual(paired["wall_seconds"]["relative_change_pct"], 100 / 3)
        self.assertEqual(paired["total_tokens"]["n"], 1)
        self.assertEqual(paired["total_tokens"]["relative_change_pct"], 100)
        self.assertIn("| Completed runs | 3/3 | 2/3 |", render_table(summary))

    def test_zero_baseline_keeps_absolute_change(self):
        data = read_runs(io.StringIO("block,arm,complete,dus\n1,inline,true,0\n1,split,true,0.5\n"))
        delta = summarize(data, baseline="inline")["paired_vs_baseline"]["split"]["dus"]
        self.assertEqual(delta["mean_delta"], 0.5)
        self.assertIsNone(delta["relative_change_pct"])

    def test_rejects_duplicate_runs_and_invalid_values(self):
        header = "block,arm,complete,total_tokens\n"
        for text, error in (
            ("1,inline,true,10\n1,inline,false,20\n", "duplicate"),
            ("1,inline,true,nan\n", "finite"),
            ("1,inline,maybe,100\n", "complete"),
        ):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ValueError, error):
                    read_runs(io.StringIO(header + text))


    def test_published_tables_match_recorded_runs(self):
        experiments = Path(__file__).resolve().parents[1]
        counts = {"dus-qualitative": 6, "md-verifier": 10, "commons-csv-pipeline": 2}
        for name, count in counts.items():
            with self.subTest(name=name):
                folder = experiments / name
                with (folder / "runs.csv").open(newline="", encoding="utf-8") as file:
                    runs = read_runs(file)
                self.assertEqual(len(runs), count)
                report = (folder / "REPORT.md").read_text(encoding="utf-8")
                table = report.split("<!-- stats:start -->\n")[1].split("\n<!-- stats:end -->")[0]
                self.assertEqual(table, render_table(summarize(runs)))


if __name__ == "__main__":
    unittest.main()
