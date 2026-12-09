"""Prepare DUS measurements and combine scored qualitative judgments."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import mean
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

from md_quality_metrics import (
    CodeErrorStats,
    get_code_info,
    get_lines_count_text_vs_code,
    get_paragraph_info,
    get_title_info,
)


SOURCE_PATH = re.compile(r"[\w./-]+\.(?:java|xml|md|txt|properties|gradle)(?:#L\d+(?:-L?\d+)?)?")
JUDGMENT_FIELDS = {"texts": ("intent", "frequency"), "paragraphs": ("voice", "density"),
                   "code_snippets": ("score",)}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def prose(token):
    return "".join(" " if child.type in {"softbreak", "hardbreak"} else child.content
                   for child in token.children if child.type in
                   {"text", "code_inline", "image", "softbreak", "hardbreak"}).strip()


def add_item(items, prefix, **fields):
    row = {"id": f"{prefix}{len(items) + 1:03}", **fields}
    items.append(row)
    return row


def gap(item_id, criterion, reason):
    return {"id": item_id, "criterion": criterion, "reason": reason}


def local_reference(repo, base, link):
    target = urlsplit(link)
    path = (base / unquote(target.path)).resolve()
    record = {"target": link, "valid": False}
    if not path.is_relative_to(repo) or not path.is_file():
        return record
    anchor = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", target.fragment)
    if anchor and not 1 <= int(anchor[1]) <= int(anchor[2] or anchor[1]) <= len(path.read_bytes().splitlines()):
        return record
    if target.fragment.startswith("L") and not anchor:
        return record
    return {"target": link, "path": path.relative_to(repo).as_posix(), "valid": True}


def extract(repo, document):
    text = document.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    titles, groups, paragraphs, snippets, files, gaps = [], [], [], [], [], []
    external = set()
    current = None
    list_depth = 0
    for index, token in enumerate(tokens):
        if token.type == "list_item_open":
            list_depth += 1
        if token.type == "list_item_close":
            list_depth -= 1
        if token.map is None:
            continue
        start, end = token.map
        if token.type == "heading_open":
            title = prose(tokens[index + 1])
            if title and title.casefold() not in {"introduction", "conclusion", "couclusion"}:
                add_item(titles, "T", text=title)
            if token.tag in {"h1", "h2", "h3"}:
                if current is not None:
                    current["end"] = start
                current = None
            if token.tag == "h3":
                current = add_item(groups, "G", start=end, end=len(lines))
        elif token.type == "paragraph_open" and not list_depth:
            body = prose(tokens[index + 1])
            if body:
                row = add_item(paragraphs, "P", text=body, group_id=current["id"] if current else None)
                if not current:
                    gaps.append(gap(row["id"], "text_group", "Prose outside an H3 section has no rubric text group."))
        elif token.type == "fence" and token.info.split()[:1] == ["java"]:
            add_item(snippets, "J", text=token.content.strip(), group_id=current["id"] if current else None)
        elif token.type == "fence" and token.info.split()[:1] == ["python"]:
            gaps.append(gap(f"line-{start + 1}", "code_language", "The bundled experiment measures Java examples."))
        elif token.type == "inline":
            linked = False
            for child in token.children:
                if child.type == "link_open":
                    linked = True
                    href = child.attrGet("href")
                    target = urlsplit(href)
                    if target.scheme in {"http", "https"} or target.netloc:
                        external.add(href)
                    elif not target.scheme and target.path:
                        files.append(local_reference(repo, document.parent, href))
                elif child.type == "link_close":
                    linked = False
                elif child.type == "code_inline" and not linked and SOURCE_PATH.fullmatch(child.content):
                    files.append(local_reference(repo, repo, child.content))
    if external:
        gaps.append(gap("document", "urls", "The packaged experiment measures local references only."))

    stats = CodeErrorStats()
    for row in snippets:
        row["metrics"] = get_code_info(row["text"])
        stats.accumulate(row["metrics"])
    worker = {"groups": [{"id": row["id"], "ratio": get_lines_count_text_vs_code(
        "".join(lines[row["start"]:row["end"]]).strip())["ratio"]} for row in groups],
        "paragraphs": paragraphs, "code_snippets": snippets, "code_errors_summary": stats.to_dict()}
    return {"worker": worker, "titles": titles, "title_stats": [get_title_info(row["text"]) for row in titles],
            "paragraph_stats": [get_paragraph_info(row["text"]) for row in paragraphs],
            "files": files, "rubric_gaps": gaps}


def readability_score(ease, long_sentences):
    if ease < 0 or long_sentences > 3:
        return 0
    if 0 <= ease <= 34 or 1 <= long_sentences <= 3:
        return 0.5
    return 1 if ease >= 35 and long_sentences == 0 else None


def finalize(prepared, judgments):
    if set(judgments) != set(JUDGMENT_FIELDS):
        raise ValueError("expected texts, paragraphs and code_snippets judgment arrays")
    worker = prepared["worker"]
    gaps = list(prepared.get("rubric_gaps", []))
    items = {}
    for category, fields in JUDGMENT_FIELDS.items():
        expected = worker["groups" if category == "texts" else category]
        if Counter(row["id"] for row in expected) != Counter(row["id"] for row in judgments[category]):
            raise ValueError(f"missing, extra, or duplicate {category} IDs")
        items[category] = []
        for row in judgments[category]:
            if not isinstance(row["reason"], str) or not row["reason"].strip():
                raise ValueError(f"missing reason for {row['id']}")
            scores = {field: row[field] for field in fields}
            for field, value in scores.items():
                if value is None:
                    gaps.append(gap(row["id"], field, row["reason"]))
                elif type(value) not in {int, float} or value not in {0, 0.5, 1}:
                    raise ValueError(f"invalid {field} score for {row['id']}")
            items[category].append({"id": row["id"], "reason": row["reason"], **scores})

    items["titles"] = []
    for row, stat in zip(prepared["titles"], prepared["title_stats"], strict=True):
        length = stat["title_length"]
        score = 1 if 2 <= length <= 6 else 0.5 if 7 <= length <= 10 else 0
        items["titles"].append({"id": row["id"], "title_length": length, "score": score})
    paragraphs = {row["id"]: row for row in items["paragraphs"]}
    texts = {row["id"]: row for row in items["texts"]}
    for entry, stat in zip(worker["paragraphs"], prepared["paragraph_stats"], strict=True):
        row = paragraphs[entry["id"]]
        ease = stat["paragraph_flesch_reading_ease"]
        long_sentences = stat["count_of_long_sents"]
        count = stat["sentences_count"]
        row["readability"] = readability_score(ease, long_sentences)
        row["size"] = 1 if 2 <= count <= 5 else 0.5 if 6 <= count <= 8 else 0
        row["group_id"] = entry["group_id"]
        if row["readability"] is None:
            gaps.append(gap(row["id"], "readability", f"No rule covers FRE {ease} with {long_sentences} long sentences."))
    for category in ("titles", "paragraphs", "code_snippets"):
        if not items[category]:
            gaps.append(gap("document", category, f"The rubric needs at least one {category} item."))

    paths = mean(row["valid"] for row in prepared["files"]) if prepared["files"] else 0.0
    score = None
    if not gaps:
        paragraph = mean(mean([row[key] for key in ("readability", "size", "voice", "density")] +
                              [texts[row["group_id"]][key] for key in ("intent", "frequency")])
                         for row in items["paragraphs"])
        total = mean(row["score"] for row in items["titles"]) + paragraph + mean(
            row["score"] for row in items["code_snippets"]) + paths
        score = 0.85 * total / 4 if paths > 0 else 0.75 * total / 3
    return {"status": "partial" if gaps else "complete", "final_dus_score": score,
            "filepaths_score": paths, "rubric_gaps": gaps, "items": items, "files": prepared["files"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--repo", required=True, type=Path)
    prepare.add_argument("--document", required=True, type=Path, help="Markdown path relative to the repository or absolute")
    prepare.add_argument("--output", required=True, type=Path, help="new output directory")
    score = commands.add_parser("score")
    score.add_argument("--output", required=True, type=Path, help="output directory from prepare")
    args = parser.parse_args()
    output = args.output.resolve()
    try:
        if args.command == "prepare":
            repo = args.repo.resolve(strict=True)
            document = (repo / args.document).resolve(strict=True)
            if not repo.is_dir() or not document.is_file():
                raise ValueError("expected a repository directory and a Markdown file")
            prepared = extract(repo, document)
            output.mkdir(parents=True, exist_ok=False)
            save_json(output / "prepared.json", prepared)
            save_json(output / "qualitative-input.json", prepared["worker"])
            result = {"worker_input": str(output / "qualitative-input.json"),
                      "judgments": str(output / "judgments.json"), "rubric_gaps": prepared["rubric_gaps"]}
        else:
            result = finalize(read_json(output / "prepared.json"), read_json(output / "judgments.json"))
            save_json(output / "dus-result.json", result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
