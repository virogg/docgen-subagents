"""Run the frozen-guide DUS and md-verifier comparisons."""

import json
import math
import re
import shutil
import time
from pathlib import Path

from .json_inventory import build_inventory, dus_arguments, patch_ratio
from .json_scoring import _readability_scores, _validate_evidence, finalize_dus, validate_ids
from .runtime import EFFORT, MODEL, SKILLS, Snapshot, digest, job_command, load_helper, read_events, read_json, write_json


SNAPSHOT = Snapshot("fangyidong/json-simple", "92a6a00c8a8b9f554d86c8142601e27e1c0eb356",
                    "a1853a97be5efd44f118b13dcbeaa0f0938dc596216e8f1eac69f54930451493")
FIXTURES = Path(__file__).with_name("fixtures")
GUIDE_HASH = "ba77c072f4e2fd02d82cf1c1b445d710b08c76ca3e10d733522095c07d8079ae"
DUS_TOOL = "dus/md_quality_metrics.py"
VERIFIER = "md_verifier/verifier_utils.py"
STANDARD = ("calculate_coverage_adjusted_fidelity", "codebase_to_blocks",
            "calculate_correct_verdicts_ratio", "calculate_f_quality_score")
REPORT_SECTIONS = {"Evaluation Summary", "Evaluated Document", "Hallucinated Content Blocks",
                   "Undocumented Code Components", "Detailed Block Analysis", "Improvement Recommendations",
                   "Metrics Calculation Details"}


def install_skills(folder):
    for skill in ("dus", "md_verifier"):
        shutil.copytree(SKILLS / skill, folder / skill, ignore=shutil.ignore_patterns("__pycache__"))
    return patch_ratio(folder)


def prepare(experiment, source, output):
    verifier = experiment == "md-verifier"
    guide = FIXTURES / ("verifier-guide.md" if verifier else "dus-guide.md")
    key = read_json(FIXTURES / "verifier-key.json") if verifier else None
    if digest(guide) != (key["guide_sha256"] if verifier else GUIDE_HASH):
        raise ValueError("frozen guide checksum differs from the measured guide")
    skills = output / "preflight-skills"
    helpers = install_skills(skills)
    packages = load_helper(skills / VERIFIER).codebase_to_blocks(str(source))
    dus = load_helper(skills / DUS_TOOL)
    inventory = build_inventory(guide, source, packages, dus.get_lines_count_text_vs_code)
    for row in inventory["dus"]["paragraphs"]:
        stats = dus.get_paragraph_info(row["text"])
        if not _readability_scores(stats["paragraph_flesch_reading_ease"], stats["count_of_long_sents"]):
            raise ValueError(f"readability gap in frozen fixture at {row['id']}")
    if key and not set(key["verdicts"]) <= ({row["id"] for row in inventory["claims"]}
                                            | {row["package_id"] for row in packages}):
        raise ValueError("answer key does not match the extracted claim and package inventory")
    write_json(output / "inventory.json", inventory)
    write_json(output / "fixture.json", {"guide_sha256": digest(guide), "ratio_helper": helpers})
    return {"source": source, "guide": guide, "inventory": inventory, "key": key}


def helper(work, name, filename, arguments):
    pilot = work / ".pilot"
    logs = pilot / "results"
    output = logs / filename
    if output.exists():
        raise ValueError(f"{name} already produced {filename}")
    module = load_helper(pilot / "skills" / (DUS_TOOL if name == "get_total_info" else VERIFIER))
    start = time.monotonic()
    result = getattr(module, name)(**arguments)
    seconds = time.monotonic() - start
    write_json(output, result)
    with (logs / "helper-times.jsonl").open("a", encoding="utf-8") as file:
        print(json.dumps({"function": name, "output": filename, "sha256": digest(output), "seconds": seconds}), file=file)
    return result


def verdicts(work, inventory, scope):
    expected = inventory["claims"] if scope == "claims" else [{"id": row["package_id"]} for row in inventory["packages"]]
    rows = read_json(work / ".pilot/results" / f"{scope}.json")
    if validate_ids(expected, rows):
        raise ValueError(f"{scope} has missing, extra or duplicate IDs")
    _validate_evidence(rows, work)
    answers = {row["id"]: row["answer"] for row in rows}
    return [{"answer": answers[row["id"]]} for row in expected]


def score_standard(work, inventory):
    claims = verdicts(work, inventory, "claims")
    coverage = verdicts(work, inventory, "coverage")
    precision = helper(work, STANDARD[0], "fidelity.json", {"verdicts": claims, "md_doc_path": str(work / "pilot.md")})
    packages = helper(work, STANDARD[1], "packages.json", {"repository_path": str(work)})
    if packages != inventory["packages"]:
        raise ValueError("Java inventory differs from the frozen package inputs")
    recall = helper(work, STANDARD[2], "coverage-score.json", {"verdicts": coverage})
    score = helper(work, STANDARD[3], "f-quality.json", {"md_to_code": precision, "code_to_md": recall})
    write_json(work / ".pilot/results/standard-scores.json", {"fidelity": precision, "coverage": recall, "f_quality": score})


def qualitative_input(inventory, raw):
    return {
        "groups": [{key: row[key] for key in ("id", "ratio")} for row in inventory["texts"]],
        "paragraphs": [{key: row[key] for key in ("id", "group_id", "text")} for row in inventory["paragraphs"]],
        "code_snippets": [{**{key: row[key] for key in ("id", "group_id", "text")}, "metrics": stats}
                          for row, stats in zip(inventory["code_snippets"], raw["code_snippets_stats"], strict=True)],
        "code_errors_summary": raw["code_errors_summary"],
    }


def job(work, args):
    action, = args
    inputs = work / ".pilot/inputs"
    logs = work / ".pilot/results"
    inventory = read_json(inputs / "inventory.json")
    if action in {"check-claims", "check-coverage"}:
        verdicts(work, inventory, action.removeprefix("check-"))
    elif action == "score-standard":
        score_standard(work, inventory)
    elif action in {"measure-dus", "prepare-qualitative"}:
        if (inputs / "verifier").exists() and not (logs / "standard-scores.json").is_file():
            raise ValueError("finish standard verification before starting DUS")
        raw = helper(work, "get_total_info", "dus-raw.json", read_json(inputs / "dus-input.json"))
        if action == "prepare-qualitative":
            write_json(logs / "qualitative-input.json", qualitative_input(inventory["dus"], raw))
    elif action in {"score-dus", "finish-qualitative"}:
        raw = read_json(logs / "dus-raw.json")
        if action == "finish-qualitative":
            decisions = read_json(logs / "lean-judgments.json")
            if set(decisions) != {"texts", "paragraphs", "code_snippets"}:
                raise ValueError("unexpected categories in qualitative judgments")
            refs = []
            for row in inventory["dus"]["files"]:
                path = (work / row["text"]).resolve()
                if not path.is_relative_to(work) or not path.is_file():
                    raise ValueError(f"invalid local reference {row['id']}")
                refs.append({"id": row["id"], "reason": f"Verified source path {row['text']}."})
            write_json(logs / "dus-judgments.json", {**decisions, "files": refs})
        result = finalize_dus(inventory["dus"], read_json(logs / "dus-judgments.json"), raw)
        write_json(logs / "dus-result.json", result)
        if result["status"] != "complete":
            raise ValueError(f"DUS criteria uncovered: {result['rubric_gaps']}")
    else:
        raise ValueError(f"unknown JSON.simple job {action}")
    print(f"{action} complete")


def native_workers(*names):
    listing = ", ".join(names)
    return (f"Use the native spawn_agent tool with task_name {listing}, model {MODEL}, reasoning_effort {EFFORT}, "
            "and fork_turns none. Pass only the current workspace path and the respective prompt. "
            "Wait for the result. If validation fails, send the error to the original worker for correction.")


def dus_prompt():
    return f"""Apply .pilot/skills/dus/SKILL.md to frozen pilot.md. Read .pilot/inputs/inventory.json for all DUS item IDs. Run {job_command('json-job', 'measure-dus')} exactly once and use the raw output. Do not edit the document, inputs or source files, delegate, install dependencies, or use the network.

Save .pilot/results/dus-judgments.json with these arrays and one justified row per ID:
- texts: id, intent, frequency, reason.
- paragraphs: id, voice, density, reason.
- code_snippets: id, score, reason.
- files: id, reason. Verify every local reference.
Use 0, 0.5 or 1 for rubric judgments. Use null with a reason when the rubric has no applicable case. Python determines the remaining scores.
Run {job_command('json-job', 'score-dus')} and finish with the saved .pilot/results/dus-result.json status."""


def qualitative_prompt(work):
    rubric = (work / ".pilot/skills/dus/SKILL.md").read_text(encoding="utf-8")
    excerpt = "\n\n".join([
        rubric[rubric.index("1. **Block-Level Intent"):rubric.index("3. **Readability Math")],
        rubric[rubric.index("5. **Actionability & Voice"):rubric.index("#### D. Scoring Contextual Anchors")],
    ])
    return f"""Run {job_command('json-job', 'prepare-qualitative')} once. {native_workers('dus')}
Then run {job_command('json-job', 'finish-qualitative')} and return the saved status. The worker must write its own judgments.

Worker prompt:
Use only .pilot/results/qualitative-input.json and the rubric below. Save .pilot/results/lean-judgments.json with arrays texts (id, intent, frequency, reason), paragraphs (id, voice, density, reason), code_snippets (id, score, reason). Use every ID once. Arrays join on group_id. Use 0, 0.5 or 1 for each criterion, or null with reason for a rubric gap. Do not consult other files, invoke helpers, delegate, or make aggregate scores.

{excerpt}"""


def verifier_prompt(arm):
    instructions = """Use exactly one verdict per supplied ID. Save a JSON array with id, answer (yes/no), reason, and evidence (an array of relative path, start_line and end_line records). A yes needs numbered evidence. Check actual files. Explain missing or contradictory evidence for no. Do not edit the guide, modify source, use the network or delegate."""
    claims = f"""Apply metric 1 in .pilot/skills/md_verifier/SKILL.md. Read .pilot/inputs/claims.json. Judge each claim against the pinned source and configuration. Navigation-only claims can use Markdown headings. A snippet is one claim. Save .pilot/results/claims.json. {instructions}
Check it with {job_command('json-job', 'check-claims')}."""
    coverage = f"""Apply metric 2 in .pilot/skills/md_verifier/SKILL.md. Read .pilot/inputs/packages.json. Judge each package ID against pilot.md. Full coverage requires both purpose and core components. Cite guide lines for yes. Save .pilot/results/coverage.json. {instructions}
Check it with {job_command('json-job', 'check-coverage')}."""
    if arm == "split":
        review = ("Spawn both workers below before waiting. " + native_workers("claim_fidelity", "package_coverage")
                  + " The parent must never write the judgments.\n\n"
                  + f"claim_fidelity prompt:\n{claims}\n\npackage_coverage prompt:\n{coverage}")
    else:
        review = f"Perform both checks yourself in order. Never spawn.\n\n{claims}\n\n{coverage}"
    return f"""Complete the original md-verifier on the frozen Java source and pilot.md. Save all outputs in .pilot/results.

{review}

Run {job_command('json-job', 'score-standard')} after both verdict files validate. After that, assess DUS in this session.
{dus_prompt()}

Write and read back .pilot/results/quality-report.md using the original sections. Include all Bxxx blocks from packages.json, judgment reasons, missing components and recommendations. In Evaluation Summary list MD_to_Code_Score, Code_to_MD_Score, F_Quality_Score, and final_dus_score using the saved exact values or six decimal places. Finish the full report before returning its path and status."""


def stage(experiment, prepared, work, arm):
    shutil.copytree(prepared["source"], work)
    shutil.copyfile(prepared["guide"], work / "pilot.md")
    pilot = work / ".pilot"
    install_skills(pilot / "skills")
    inputs = pilot / "inputs"
    inputs.mkdir()
    (pilot / "results").mkdir()
    inventory = prepared["inventory"]
    write_json(inputs / "inventory.json", inventory)
    write_json(inputs / "dus-input.json", dus_arguments(inventory, work))
    if experiment == "md-verifier":
        write_json(inputs / "claims.json", inventory["claims"])
        write_json(inputs / "packages.json", inventory["packages"])
        (inputs / "verifier").touch()
        workers = ("claim_fidelity", "package_coverage") if arm == "split" else ()
        return verifier_prompt(arm), workers
    if arm == "qualitative":
        return qualitative_prompt(work), ("dus",)
    if arm == "full-child":
        return (f"Delegate the entire DUS task once. {native_workers('dus')} Return its saved status.\n\n"
                f"Worker prompt:\n{dus_prompt()}"), ("dus",)
    return dus_prompt(), ()


def collect(experiment, prepared, work, arm):
    logs = work / ".pilot/results"
    calls = read_events(logs / "helper-times.jsonl")
    standard = experiment == "md-verifier"
    expected = (*STANDARD, "get_total_info") if standard else ("get_total_info",)
    if tuple(call["function"] for call in calls) != expected or any(
            digest(logs / call["output"]) != call["sha256"] for call in calls):
        raise ValueError("helper calls were missing, out of order or their outputs changed")
    inventory = prepared["inventory"]
    raw = read_json(logs / "dus-raw.json")
    dus = finalize_dus(inventory["dus"], read_json(logs / "dus-judgments.json"), raw)
    if dus != read_json(logs / "dus-result.json") or dus["status"] != "complete":
        raise ValueError(f"DUS result incomplete or inconsistent: {dus['rubric_gaps']}")
    result = {"dus": dus["final_dus_score"], "helper_seconds": sum(call["seconds"] for call in calls)}
    if arm == "qualitative":
        subset = logs / "qualitative-input.json"
        if read_json(subset) != qualitative_input(inventory["dus"], raw):
            raise ValueError("qualitative worker input differs from measured DUS items")
        result["worker_input_bytes"] = subset.stat().st_size
    if standard:
        report = (logs / "quality-report.md").read_text(encoding="utf-8")
        if not REPORT_SECTIONS <= set(re.findall(r"^## (.+)$", report, re.M)):
            raise ValueError("quality report is missing original verifier sections")
        blocks = {row["block_id"] for package in inventory["packages"] for row in package["info"]}
        if set(re.findall(r"\bB\d{3,}\b", report)) != blocks:
            raise ValueError("quality report block IDs differ from the frozen inventory")
        scores = {"fidelity": read_json(logs / "fidelity.json"), "coverage": read_json(logs / "coverage-score.json"),
                  "f_quality": read_json(logs / "f-quality.json")}
        if scores != read_json(logs / "standard-scores.json"):
            raise ValueError("reported verifier scores differ from helper outputs")
        labels = {"MD_to_Code_Score": scores["fidelity"], "Code_to_MD_Score": scores["coverage"],
                  "F_Quality_Score": scores["f_quality"], "final_dus_score": result["dus"]}
        for label, score in labels.items():
            entry = re.search(rf"^\|\s*`?{label}`?\s*\|\s*([\d.]+)\s*\|", report, re.M)
            if not entry or not math.isclose(float(entry[1]), score, abs_tol=1e-5):
                raise ValueError(f"quality report {label} differs from the computed score")
        for scope in ("claims", "coverage"):
            verdicts(work, inventory, scope)
        expected = prepared["key"]["verdicts"]
        observed = {row["id"]: row["answer"] for filename in ("claims.json", "coverage.json")
                    for row in read_json(logs / filename)}
        result.update(scores, defects_found=sum(observed[key] == answer == "no" for key, answer in expected.items()),
                      positive_controls=sum(observed[key] == answer == "yes" for key, answer in expected.items()))
    return result
