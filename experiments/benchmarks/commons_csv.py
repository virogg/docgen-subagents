"""Compare five-cycle documentation runs with inline and delegated verification."""

import json
import shutil
import tempfile
from pathlib import Path

from . import commons_score
from .runtime import EFFORT, EXPERIMENTS, MODEL, Snapshot, completed_thread, digest, job_command, read_json, run_codex, write_json


SNAPSHOT = Snapshot("apache/commons-csv", "8ad07df0d453a8066c708a0ff0edce1fdcd474cc",
                    "4741a7a7733e5193e48d11ce8fa373732dc631ed36b300bd5816dfcb061f22c4")
EVIDENCE = EXPERIMENTS / "commons-csv-pipeline/evidence"
BASELINE = Path(__file__).with_name("baseline_v2")
CYCLES = commons_score.CYCLES
DRAFT_HASH = "e9bab007aa0ed20fbf052367f894441101b96f31254048864629fd89282f14c2"


def prepare(experiment, source, output):
    draft = EVIDENCE / "shared-draft.md.txt"
    if digest(draft) != DRAFT_HASH:
        raise ValueError("first-draft checksum differs from the measured draft")
    checklist = read_json(EVIDENCE / "audit.json")["checklist"]
    write_json(output / "fixture.json", {"first_draft_sha256": DRAFT_HASH, "cycles": CYCLES,
                                         "checklist_ids": [item["id"] for item in checklist]})
    return {"source": source, "draft": draft, "checklist": checklist}


def job(work, args):
    if args == ["rank"]:
        selection = commons_score.rank(work)
        write_json(work / ".pilot/results/selection.json", selection)
        print(json.dumps(selection["chosen"]))
        return
    action, number = args
    iteration = int(number)
    if not 1 <= iteration <= CYCLES:
        raise ValueError(f"iteration must be in [1, {CYCLES}]")
    if action == "prepare":
        commons_score.prepare(work, iteration)
    elif action == "score":
        commons_score.score(work, iteration)
    elif action == "verify":
        commons_score.verify(work, iteration)
        print(f"Iteration {iteration} complete")
    else:
        raise ValueError(f"unknown Commons CSV job {action}")


def stage(experiment, prepared, work, arm):
    shutil.copytree(prepared["source"], work)
    pilot = work / ".pilot"
    (pilot / "results").mkdir(parents=True)
    shutil.copytree(BASELINE, pilot / "skills", ignore=shutil.ignore_patterns("__pycache__"))
    (work / "pilot-docs").mkdir()
    shutil.copyfile(prepared["draft"], commons_score.document(work, 1))
    protocol = Path(__file__).with_name("commons-verifier.md").read_text(encoding="utf-8")
    (pilot / "verifier.md").write_text(protocol.replace("<job>", job_command("commons-job")), encoding="utf-8")
    if arm == "delegated":
        workers = tuple(f"verify_{i:02}" for i in range(1, CYCLES + 1))
        review = (f"For each N spawn exactly one fresh native Codex worker named verify_NN with model {MODEL}, "
                  f"reasoning_effort {EFFORT}, and fork_turns none. Send the workspace path, N and guide path. "
                  "Ask it to follow .pilot/verifier.md on this exact guide and report. Pass no history or earlier judgments. "
                  "Wait for it before validating the result. If validation fails, send the error to the same worker. "
                  "The parent must never write the judgments or verification report.")
    else:
        workers = ()
        review = "For each N follow .pilot/verifier.md yourself in this session. Never spawn."

    prompt = f"""Complete all {CYCLES} baseline-v2 md-doc-gen cycles on this pinned Commons CSV snapshot. Read .pilot/skills/doc_gen/SKILL.md and .pilot/skills/code_summarizer/SKILL.md. Work in this directory only. Do not edit the source or install dependencies. Use local files as evidence.

Start by verifying the frozen pilot-docs/iteration-01.md without changing it. Then revise the guide four times, using the prior complete report for targeted edits. Preserve working examples and supported material. The guide covers reading, writing, dialects, headers and errors, with locally runnable examples, expected outputs and source links. Save every version as pilot-docs/iteration-NN.md. If no edit is warranted, copy it to the new path and verify it anyway. Complete every cycle even when the skill would stop early.

{review}

After each verification, run {job_command('commons-job', 'verify')} N before starting the next version. Repair any failed validation within its original job. Finish by running {job_command('commons-job', 'rank')}. Copy the chosen guide byte for byte to pilot-docs/guide.md and read it back. Return the final guide and results only after delivering all five versions and reports."""
    return prompt, workers


def collect(experiment, prepared, work, arm):
    if digest(commons_score.document(work, 1)) != DRAFT_HASH:
        raise ValueError("shared starting draft changed")
    selection = commons_score.rank(work)
    saved = read_json(work / ".pilot/results/selection.json")
    if selection != saved or digest(work / "pilot-docs/guide.md") != digest(work / selection["chosen"]["path"]):
        raise ValueError("selected guide differs from the highest eligible iteration")
    reports = [commons_score.verify(work, i) for i in range(1, CYCLES + 1)]
    return {"helper_seconds": sum(report["prepare_seconds"] + report["score_seconds"] for report in reports)}


def audit(prepared, work, codex, timeout):
    directory = Path(tempfile.mkdtemp(prefix="checklist-", dir=work.parent))
    shutil.copytree(prepared["source"], directory, dirs_exist_ok=True)
    guide = directory / "pilot-docs/guide.md"
    guide.parent.mkdir()
    shutil.copyfile(work / "pilot-docs/guide.md", guide)
    rubric = "\n".join(f"- {item['id']}: {item['criterion']}" for item in prepared["checklist"])
    prompt = f"""Independently assess pilot-docs/guide.md against this exact Apache Commons CSV snapshot. Read the guide and verify relevant claims against local source. Use the fixed checklist. Give full only when the entire criterion is met, partial for incomplete coverage, and missing otherwise. For F1, a builder call combining a configurable delimiter with setHeader() counts as two options when the guide explains the header option. Do not change the guide or delegate.

{rubric}

Write .pilot/results/checklist.json as a JSON array with one object per ID, with keys id, grade (full, partial, missing), and reason. Cite the relevant guide and source lines where available. Check the file before returning."""
    logs = directory / ".pilot/results"
    execution = run_codex(codex, directory, logs, prompt, timeout)
    completed_thread(execution, logs)
    rows = read_json(logs / "checklist.json")
    expected = sorted(item["id"] for item in prepared["checklist"])
    if sorted(row["id"] for row in rows) != expected or any(
            row["grade"] not in {"full", "partial", "missing"} or not row["reason"].strip() for row in rows):
        raise ValueError("the independent checklist audit is incomplete")
    if digest(guide) != digest(work / "pilot-docs/guide.md"):
        raise ValueError("the audited guide changed")
    write_json(work / ".pilot/results/checklist.json", rows)
    return {"checklist_full": sum(row["grade"] == "full" for row in rows)}
