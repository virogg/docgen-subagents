import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import benchmark
from benchmarks.runtime import session_metrics


def trace(folder, thread, total_input, cached, peak, *, parent=None, role=None):
    source = {"subagent": {"thread_spawn": {"parent_thread_id": parent,
                                           "agent_path": f"root/{role}"}}} if parent else "exec"
    rows = [
        {"type": "session_meta", "payload": {"id": thread, "source": source}},
        {"type": "turn_context", "payload": {"model": "gpt-6-sol", "effort": "low"}},
        {"type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": total_input, "cached_input_tokens": cached,
                                  "output_tokens": 30, "total_tokens": total_input + 30},
            "last_token_usage": {"input_tokens": peak},
        }}},
        {"type": "event_msg", "payload": {"type": "task_complete"}},
    ]
    if parent is None:
        rows.insert(2, {"type": "response_item", "payload": {"type": "function_call", "name": "spawn_agent",
            "arguments": json.dumps({"task_name": "dus", "model": "gpt-6-sol",
                                     "reasoning_effort": "low", "fork_turns": "none"}),
        }})
    (folder / f"rollout-{thread}.jsonl").write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")


class BenchmarkTests(unittest.TestCase):
    def test_usage_counts_native_child_once_and_uses_request_peak(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            trace(folder, "root", 1_000, 900, 600)
            trace(folder, "child", 400, 200, 300, parent="root", role="dus")
            trace(folder, "unrelated", 5_000, 0, 5_000, parent="other", role="dus")
            stats = session_metrics(folder, "root", ("dus",))
            self.assertEqual(stats, {"peak_input_tokens": 600, "total_tokens": 1460,
                                     "uncached_input_tokens": 300})
            with self.assertRaisesRegex(ValueError, "workers"):
                session_metrics(folder, "root", ())

    def test_failed_arm_is_written_and_later_arms_still_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            attempts = []

            def measure(block, arm):
                attempts.append((block, arm))
                if (block, arm) == (1, "split"):
                    raise ValueError("worker missed a required verdict")
                return {"wall_seconds": 10.0}

            with patch("builtins.print"):
                complete = benchmark.run_blocks("md-verifier", 2, out, measure)
            self.assertEqual(attempts, [(1, "inline"), (1, "split"), (2, "split"), (2, "inline")])
            self.assertFalse(complete)
            with (out / "runs.csv").open(encoding="utf-8") as file:
                runs = benchmark.read_runs(file)
            self.assertEqual([run.complete for run in runs], [True, False, True, True])
            self.assertIn("worker missed a required verdict", (out / "runs.csv").read_text())

    def test_pipeline_selection_requires_all_five_unchanged_guides(self):
        from benchmarks.commons_score import CYCLES, rank
        from benchmarks.runtime import digest, write_json

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            docs = work / "pilot-docs"
            docs.mkdir()
            skills = work / ".pilot/skills/doc_gen"
            skills.mkdir(parents=True)
            source = Path(__file__).resolve().parents[1] / "benchmarks/baseline_v2/doc_gen/metrics.py"
            (skills / source.name).write_bytes(source.read_bytes())

            for n in range(1, CYCLES + 1):
                guide = docs / f"iteration-{n:02}.md"
                guide.write_text(f"# Guide {n}\n", encoding="utf-8")
                folder = work / ".pilot/results" / f"i{n:02}"
                folder.mkdir(parents=True)
                report = folder / "report.json"
                if n == CYCLES:
                    with self.assertRaises(FileNotFoundError):
                        rank(work)
                write_json(report, {"iteration": n, "status": "ok", "document_sha256": digest(guide),
                                    "document_path": guide.relative_to(work).as_posix(), "composite_score": n / 2})
            self.assertEqual(rank(work)["chosen"]["iteration"], CYCLES)
            guide.write_text("Changed after review\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-bound"):
                rank(work)


if __name__ == "__main__":
    unittest.main()
