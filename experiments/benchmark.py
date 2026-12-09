"""Run the documentation experiments in Codex and write new per-run CSV data."""

import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

from benchmarks.runtime import EFFORT, MODEL, completed_thread, fingerprints, run_codex, session_metrics, write_json
from summarize import METRICS, read_runs, render_table, summarize


ARMS = {
    "dus-qualitative": ("inline", "full-child", "qualitative"),
    "md-verifier": ("inline", "split"),
    "commons-csv-pipeline": ("inline", "delegated"),
}
REPEATS = {"dus-qualitative": 2, "md-verifier": 5, "commons-csv-pipeline": 1}
RUN_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError)


def run_blocks(experiment, repeats, output, measure):
    arms = ARMS[experiment]
    all_complete = True
    with (output / "runs.csv").open("x", newline="", encoding="utf-8") as file:
        columns = ("block", "arm", "complete", *METRICS, "worker_input_bytes", "error")
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for block in range(1, repeats + 1):
            for arm in arms if block % 2 else reversed(arms):
                print(f"Block {block}/{repeats} {arm} started", flush=True)
                try:
                    result = measure(block, arm)
                except RUN_ERRORS as error:
                    result = {"complete": False, "error": str(error)}
                complete = result.get("complete", True)
                writer.writerow({**result, "block": block, "arm": arm, "complete": str(complete).lower()})
                file.flush()
                all_complete &= complete
                message = "complete" if complete else result.get("error") or "incomplete"
                print(f"Block {block}/{repeats} {arm}: {message}", flush=True)
    return all_complete


def run_arm(module, prepared, args, codex, block, arm):
    work = args.output / f"block-{block:02}" / arm
    prompt, workers = module.stage(args.experiment, prepared, work, arm)
    logs = work / ".pilot/results"
    freeze = (".pilot/results", "pilot-docs") if args.experiment == "commons-csv-pipeline" else (".pilot/results",)
    manifest = fingerprints(work, ignore=freeze)
    execution = run_codex(codex, work, logs, prompt, args.timeout)
    result = {"wall_seconds": execution["wall_seconds"]}
    errors = []
    try:
        root = completed_thread(execution, logs)
        sessions = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
        result.update(session_metrics(sessions, root, workers, execution["started_at"]))
    except RUN_ERRORS as error:
        errors.append(str(error))
    try:
        if fingerprints(work, ignore=freeze) != manifest:
            raise ValueError("frozen source, tools or guide changed during evaluation")
        result.update(module.collect(args.experiment, prepared, work, arm))
        if args.experiment == "commons-csv-pipeline" and not errors:
            result.update(module.audit(prepared, work, codex, args.timeout))
    except RUN_ERRORS as error:
        errors.append(str(error))
    result.update(complete=not errors, error=" | ".join(errors))
    write_json(logs / "run.json", result)
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in {"json-job", "commons-job"}:
        if argv[0] == "json-job":
            from benchmarks import json_simple as module
        else:
            from benchmarks import commons_csv as module
        try:
            module.job(Path.cwd().resolve(), argv[1:])
        except RUN_ERRORS as error:
            raise SystemExit(f"ERROR: {error}") from error
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", choices=ARMS)
    parser.add_argument("--output", type=Path, required=True, help="new directory for CSVs, logs and artifacts")
    parser.add_argument("--blocks", type=int, help="number of matched blocks, alternating execution order")
    parser.add_argument("--source-archive", type=Path, help="local copy of the pinned public archive")
    parser.add_argument("--timeout", type=int, default=1200, help="seconds per Codex invocation")
    parser.add_argument("--prepare-only", action="store_true", help="stage and check the fixture without running Codex")
    args = parser.parse_args(argv)
    if (args.blocks is not None and args.blocks < 1) or args.timeout < 1:
        parser.error("--blocks and --timeout must be positive")
    codex = shutil.which("codex")
    if not codex and not args.prepare_only:
        parser.error("Codex CLI is required")
    if args.experiment == "commons-csv-pipeline":
        from benchmarks import commons_csv as module
    else:
        from benchmarks import json_simple as module

    args.output = args.output.resolve()
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        source = module.SNAPSHOT.extract(args.output, args.source_archive)
        prepared = module.prepare(args.experiment, source, args.output)
        version = subprocess.run([codex, "--version"], check=True, capture_output=True, text=True) if codex else None
        write_json(args.output / "manifest.json", {"experiment": args.experiment, "model": MODEL, "effort": EFFORT,
                   "codex_version": version.stdout.strip() if version else None, "python_version": sys.version,
                   "source_commit": module.SNAPSHOT.commit, "source_archive_sha256": module.SNAPSHOT.archive_sha256})
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    if args.prepare_only:
        print(f"Fixture ready at {args.output}")
        return 0

    complete = run_blocks(args.experiment, args.blocks or REPEATS[args.experiment], args.output,
                          lambda block, arm: run_arm(module, prepared, args, codex, block, arm))
    with (args.output / "runs.csv").open(encoding="utf-8", newline="") as file:
        print(render_table(summarize(read_runs(file))))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
