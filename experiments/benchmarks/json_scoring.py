"""Apply the measured DUS rubric to evidence from a frozen JSON.simple guide."""

import math
from collections import Counter
from statistics import mean


def validate_ids(expected, observed):
    return [] if Counter(row["id"] for row in expected) == Counter(
        row.get("id") for row in observed
    ) else ["missing, extra, or duplicate item IDs"]


def _score(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"expected numeric score in [0, 1], got {value!r}")
    return value


def _title_score(length):
    return 1 if 2 <= length <= 6 else 0.5 if 7 <= length <= 10 else 0


def _paragraph_size(count):
    return 1 if 2 <= count <= 5 else 0.5 if 6 <= count <= 8 else 0


def _readability_scores(ease, long):
    scores = set()
    if ease >= 35 and long == 0:
        scores.add(1)
    if 0 <= ease <= 34 or 1 <= long <= 3:
        scores.add(0.5)
    if ease < 0 or long > 3:
        scores.add(0)
    return scores


def score_dus(inventory, items, raw):
    for category in ("titles", "texts", "paragraphs", "code_snippets", "files"):
        if category not in inventory:
            continue
        if validate_ids(inventory[category], items[category]):
            raise ValueError(f"DUS {category}: missing, extra, or duplicate item IDs")
    title = mean(_score(row["score"]) for row in items["titles"])
    code = mean(_score(row["score"]) for row in items["code_snippets"])
    groups = {row["id"]: [_score(row["intent"]), _score(row["frequency"])] for row in items["texts"]}
    paragraph_groups = {row["id"]: row["group_id"] for row in inventory["paragraphs"]}
    paragraph = mean(mean(groups[paragraph_groups[row["id"]]] + [
        _score(row[key]) for key in ("readability", "size", "voice", "density")
    ]) for row in items["paragraphs"])
    urls = _score(raw["correct_urls_percent"])
    paths = _score(raw["correct_filepaths_percent"])
    total = title + paragraph + code + urls + paths
    if paths > 0:
        return total / 5 if urls > 0 else 0.85 * total / 4
    if urls == 0:
        return 0.75 * total / 3
    raise ValueError("DUS rubric has no branch for positive URLs and zero file paths")


def finalize_dus(inventory, judgments, raw):
    """Combine qualitative judgments with scores determined by helper metrics."""
    fields = {"texts": ("intent", "frequency"), "paragraphs": ("voice", "density"),
              "code_snippets": ("score",), "files": ()}
    if set(judgments) != set(fields):
        raise ValueError("unexpected DUS judgment categories")
    items = {}
    gaps = []
    for category, required in fields.items():
        if validate_ids(inventory[category], judgments[category]):
            raise ValueError(f"DUS {category}: missing, extra, or duplicate judgment IDs")
        rows = []
        for judgment in judgments[category]:
            reason = judgment.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"missing DUS reason for {judgment['id']}")
            row = {"id": judgment["id"], "reason": reason}
            for field in required:
                value = judgment[field]
                row[field] = None if value is None else _score(value)
                if value is None:
                    gaps.append({"id": row["id"], "criterion": field, "reason": reason})
            rows.append(row)
        items[category] = rows

    items["titles"] = [
        {"id": item["id"], "score": _title_score(stats["title_length"]),
         "reason": f"Helper counted {stats['title_length']} title tokens."}
        for item, stats in zip(inventory["titles"], raw["titles_stats"], strict=True)
    ]
    paragraphs = {row["id"]: row for row in items["paragraphs"]}
    for item, stats in zip(inventory["paragraphs"], raw["paragraphs_stats"], strict=True):
        row = paragraphs[item["id"]]
        ease, long = stats["paragraph_flesch_reading_ease"], stats["count_of_long_sents"]
        # Use the stricter score when the rubric's conditions overlap.
        row["readability"] = min(_readability_scores(ease, long), default=None)
        row["size"] = _paragraph_size(stats["sentences_count"])
        if row["readability"] is None:
            gaps.append({"id": row["id"], "criterion": "readability",
                         "reason": f"No readability rule covers FRE {ease} with {long} long sentences."})

    final_score = None
    if not gaps:
        validate_dus_evidence(inventory, items, raw)
        final_score = score_dus(inventory, items, raw)
    return {"status": "partial" if gaps else "complete", "rubric_gaps": gaps,
            "items": items, "final_dus_score": final_score}


def validate_dus_evidence(inventory, items, raw):
    if set(items) != {"titles", "texts", "paragraphs", "code_snippets", "files"}:
        raise ValueError("unexpected DUS item categories")
    by_id = {}
    for category, rows in items.items():
        if validate_ids(inventory[category], rows):
            raise ValueError(f"DUS {category}: missing, extra, or duplicate item IDs")
        for row in rows:
            reason = row.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"missing DUS reason for {row['id']}")
        by_id[category] = {row["id"]: row for row in rows}

    for category in ("titles", "texts", "paragraphs", "code_snippets"):
        stats = raw[f"{category}_stats"]
        if len(stats) != len(inventory[category]):
            raise ValueError(f"DUS helper returned the wrong number of {category}")
    for item, stats in zip(inventory["titles"], raw["titles_stats"], strict=True):
        length = stats["title_length"]
        if by_id["titles"][item["id"]]["score"] != _title_score(length):
            raise ValueError(f"DUS title score differs from raw token count: {item['id']}")
    for item, stats in zip(inventory["texts"], raw["texts_stats"], strict=True):
        if stats["ratio"] != item["ratio"] or by_id["texts"][item["id"]]["frequency"] != 1:
            raise ValueError(f"DUS code frequency differs from the preflight rubric case: {item['id']}")
    for item, stats in zip(inventory["paragraphs"], raw["paragraphs_stats"], strict=True):
        count = stats["sentences_count"]
        row = by_id["paragraphs"][item["id"]]
        if row["size"] != _paragraph_size(count):
            raise ValueError(f"DUS paragraph size differs from raw sentence count: {item['id']}")
        ease, long = stats["paragraph_flesch_reading_ease"], stats["count_of_long_sents"]
        if row["readability"] not in _readability_scores(ease, long):
            raise ValueError(f"DUS readability differs from the raw helper metrics: {item['id']}")


def _validate_evidence(rows, source):
    for row in rows:
        if row.get("answer") not in {"yes", "no"} or not row.get("reason"):
            raise ValueError(f"missing verdict or reason for {row.get('id')}")
        spans = row.get("evidence", [])
        if row["answer"] == "yes" and not spans:
            raise ValueError(f"missing evidence for {row['id']}")
        for span in spans:
            path = (source / span["path"]).resolve()
            if not path.is_relative_to(source) or path.is_relative_to(source / ".pilot") or not path.is_file():
                raise ValueError(f"invalid evidence path for {row['id']}")
            start, end = span["start_line"], span["end_line"]
            if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(path.read_bytes().splitlines()):
                raise ValueError(f"invalid evidence span for {row['id']}")
