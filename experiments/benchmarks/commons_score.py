"""Score and rank a five-cycle Commons CSV pipeline run with baseline-v2."""

import math
import statistics
import time
from urllib.parse import urlsplit

from .runtime import digest, load_helper, read_json, write_json


CYCLES = 5
SCOPE = ("read", "write", "dialect", "headers", "errors")
VERDICTS = {"yes", "no", "unknown"}


def document(work, iteration):
    return work / f"pilot-docs/iteration-{iteration:02}.md"


def results(work, iteration):
    return work / f".pilot/results/i{iteration:02}"


def tool(work, name):
    return load_helper(work / ".pilot/skills" / name)


def extract_dus(work, guide):
    from markdown_it import MarkdownIt

    tokens = MarkdownIt("commonmark").enable("table").parse(guide.read_text(encoding="utf-8"))
    data = {"repo_path": str(work), "document_path": str(guide), "titles": [], "paragraphs": [],
            "texts": [], "code_snippets": [], "links": [], "files": [], "url_check_timeout": 0}
    section = []
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            if section:
                data["texts"].append("\n\n".join(section))
                section = []
            data["titles"].append(tokens[index + 1].content)
        elif token.type == "paragraph_open":
            content = tokens[index + 1].content
            data["paragraphs"].append(content)
            section.append(content)
        elif token.type == "fence":
            data["code_snippets"].append({"language": token.info.strip().partition(" ")[0], "code": token.content})
        if token.type == "inline":
            for child in token.children:
                if child.type == "link_open":
                    href = child.attrGet("href")
                    data["links" if urlsplit(href).scheme in {"http", "https"} else "files"].append(href)
    if section:
        data["texts"].append("\n\n".join(section))
    return data


def prepare(work, iteration):
    start = time.monotonic()
    folder = results(work, iteration)
    folder.mkdir(exist_ok=True)
    guide = document(work, iteration)
    data = extract_dus(work, guide)
    dus = tool(work, "dus/md_quality_metrics.py")
    write_json(folder / "dus-input.json", data)
    write_json(folder / "dus-raw.json", dus.get_total_info(**data))
    verifier = tool(work, "md_verifier/verifier_utils.py")
    write_json(folder / "java-inventory.json", verifier.codebase_to_blocks(str(work)))
    write_json(folder / "prepared.json", {"document_sha256": digest(guide), "seconds": time.monotonic() - start})
    print(f"Prepared {guide.relative_to(work)} with {len(data['paragraphs'])} paragraphs and {len(data['code_snippets'])} examples")


def check(ok, error):
    if not ok:
        raise ValueError(error)


def source_evidence(work, refs, label):
    for ref in refs:
        evidence = (work / ref["path"]).resolve()
        check(evidence.is_file() and evidence.is_relative_to(work)
              and not any(evidence.is_relative_to(work / part) for part in (".pilot", "pilot-docs")),
              f"invalid source path for {label}")
        start, end = ref["start"], ref["end"]
        check(type(start) == type(end) == int and 1 <= start <= end <= len(evidence.read_bytes().splitlines()),
              f"invalid source lines for {label}")


def validate_verdicts(rows, work, lines, *, claims):
    for index, row in enumerate(rows, 1):
        label = f"{'claim' if claims else 'coverage'} {index}"
        check(row["answer"] in VERDICTS and row["reason"].strip(), f"missing verdict or reason for {label}")
        line = row.get("line")
        if claims or row["answer"] == "yes":
            check(type(line) is int and 1 <= line <= lines, f"invalid guide line for {label}")
        if claims:
            refs = row.get("source", [])
            check(row["text"].strip() and (row["answer"] != "yes" or refs), f"missing supporting evidence for {label}")
            source_evidence(work, refs, label)


def dimensions(rows, count, size, label):
    check(len(rows) == count, f"{label} needs {count} rows in extraction order")
    for row in rows:
        values = row["scores"]
        check(len(values) == size and all(type(value) in (int, float) and value in {0, 0.5, 1} for value in values)
              and row["reason"].strip(), f"invalid {label} item or missing reason")
    return [row["scores"] for row in rows]


def mean(values):
    return statistics.mean(values) if values else None


def score(work, iteration):
    start = time.monotonic()
    guide = document(work, iteration)
    folder = results(work, iteration)
    prepared = read_json(folder / "prepared.json")
    check(prepared["document_sha256"] == digest(guide), "guide changed after deterministic extraction")
    info = read_json(folder / "dus-input.json")
    raw = read_json(folder / "dus-raw.json")
    items = read_json(folder / "judgments.json")
    claims, scope = items["claims"], items["coverage"]
    check(len(claims) >= 10, "review the full guide; fewer than 10 claims looks incomplete")
    check(tuple(row["id"] for row in scope) == SCOPE, f"coverage needs {', '.join(SCOPE)} in order")
    lines = len(guide.read_bytes().splitlines())
    validate_verdicts(claims, work, lines, claims=True)
    validate_verdicts(scope, work, lines, claims=False)
    recommendations = items["recommendations"]
    check(isinstance(recommendations, list) and all(isinstance(item, str) and item.strip() for item in recommendations),
          "recommendations must list concrete edits or be empty")

    prose = dimensions(items["prose"], len(info["paragraphs"]), 6, "prose")
    examples = dimensions(items["examples"], len(info["code_snippets"]), 2, "examples")
    titles = items["titles"]
    check(len(titles) == len(info["titles"]), "missing title judgments")
    check(all((item["score"] is None or type(item["score"]) in (int, float) and item["score"] in {0, 0.5, 1})
              and item["reason"].strip() for item in titles), "invalid title judgment")
    example_scores = [mean([*verdict, int(not item["has_syntax_errors"])])
                      for item, verdict in zip(raw["code_snippets_stats"], examples, strict=True)
                      if item.get("validation_status") == "checked"]
    parts = [mean([row["score"] for row in titles if row["score"] is not None]),
             mean([mean(row) for row in prose]), mean(example_scores),
             raw["correct_urls_percent"], raw["correct_filepaths_percent"]]
    verifier = tool(work, "md_verifier/verifier_utils.py")
    dus = tool(work, "dus/md_quality_metrics.py")
    selector = tool(work, "doc_gen/metrics.py")
    fidelity = verifier.calculate_coverage_adjusted_fidelity(claims, str(guide))
    coverage = verifier.calculate_correct_verdicts_ratio(scope)
    f_quality = verifier.calculate_f_quality_score(fidelity, coverage)
    usability = dus.calculate_dus_score(parts)
    composite = selector.calculate_composite_score(fidelity, coverage, usability)
    report = {"iteration": iteration, "status": "ok" if composite is not None else "partial",
              "metric_version": "baseline-v2", "document_path": guide.relative_to(work).as_posix(),
              "document_sha256": prepared["document_sha256"], "P": fidelity, "R": coverage, "F": f_quality,
              "DUS": usability, "composite_score": composite, "claims": claims, "coverage": scope,
              "dus_components": parts, "recommendations": recommendations, "prepare_seconds": prepared["seconds"],
              "score_seconds": time.monotonic() - start}
    write_json(folder / "report.json", report)
    print(f"Iteration {iteration}: {report['status']}, composite {composite}")


def verify(work, iteration):
    report = read_json(results(work, iteration) / "report.json")
    guide = document(work, iteration)
    score = report["composite_score"]
    check(report["iteration"] == iteration and report["status"] == "ok"
          and report["document_path"] == guide.relative_to(work).as_posix()
          and report["document_sha256"] == digest(guide)
          and type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 5,
          f"iteration {iteration} has no complete SHA-bound report")
    return report


def rank(work):
    rows = []
    for iteration in range(1, CYCLES + 1):
        report = verify(work, iteration)
        rows.append({"iteration": iteration, "status": report["status"], "path": report["document_path"],
                     "report_path": (results(work, iteration) / "report.json").relative_to(work).as_posix(),
                     "composite_score": report["composite_score"]})
    selected = tool(work, "doc_gen/metrics.py").select_best_artifact(rows)
    check(selected is not None, "no eligible iteration")
    return {"chosen": selected, "attempts": rows}
