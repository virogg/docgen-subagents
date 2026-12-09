"""Extract the frozen JSON.simple guide inputs used by the benchmark."""

import re
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

from .runtime import digest


def patch_ratio(skills):
    path = skills / "dus/md_quality_metrics.py"
    before = digest(path)
    text = path.read_bytes()
    old = b"separated = _separate_text_and_code(text)"
    if text.count(old) != 1:
        raise ValueError("expected one original ratio expression")
    path.write_bytes(text.replace(old, b"separated = list(_separate_text_and_code(text))"))
    return {"original": before, "patched": digest(path)}


def _prose(inline):
    return "".join(
        child.content if child.type in {"text", "code_inline", "image"} else
        "\n" if child.type in {"softbreak", "hardbreak"} else ""
        for child in inline.children
    ).strip()


def _add(rows, prefix, text, start, end, **extra):
    row = {"id": f"{prefix}{len(rows) + 1:03}", "line": start + 1, "end_line": end,
           "text": text, **extra}
    rows.append(row)
    return row


def _add_file(rows, value, line, end, source):
    target = urlsplit(value)
    if not target.path:
        return
    relative = unquote(target.path)
    path = (source / relative).resolve()
    if not path.is_relative_to(source) or not path.is_file():
        raise ValueError(f"invalid local source path at line {line + 1}: {relative}")
    anchor = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", target.fragment)
    if target.fragment and (not anchor or not (
            1 <= int(anchor[1]) <= int(anchor[2] or anchor[1]) <= len(path.read_bytes().splitlines()))):
        raise ValueError(f"invalid source line range at line {line + 1}: {value}")
    _add(rows, "F", path.relative_to(source).as_posix(), line, end)


def build_inventory(document, source, packages, ratio):
    """Extract the item boundaries for the pilot's restricted Markdown format."""
    from spacy.lang.en import English

    sentences = English()
    sentences.add_pipe("sentencizer")
    source = source.resolve()
    text = document.read_text(encoding="utf-8")
    if re.search(r"https?://", text):
        raise ValueError("the pilot guide must use local references")
    lines = text.splitlines(keepends=True)
    tokens = MarkdownIt().parse(text)
    dus = {key: [] for key in ("titles", "texts", "paragraphs", "code_snippets", "links", "files")}
    claims = []
    groups = []
    current = None
    list_depth = 0
    for index, token in enumerate(tokens):
        if token.type == "list_item_close":
            list_depth -= 1
            continue
        if token.map is None:
            continue
        start, end = token.map
        if token.type == "heading_open":
            _add(dus["titles"], "T", _prose(tokens[index + 1]), start, end)
            if token.tag in {"h1", "h2", "h3"}:
                if current is not None:
                    current["end"] = start
                current = None
            if token.tag == "h3":
                current = {"id": f"G{len(groups) + 1:03}", "start": end,
                           "end": len(lines), "paragraphs": 0, "snippets": 0}
                groups.append(current)
        elif token.type == "list_item_open":
            list_depth += 1
            # The following paragraph belongs to this item. Nested items get separate claims.
            content = tokens[index + 2] if tokens[index + 1].type == "paragraph_open" else None
            if content is None or content.type != "inline":
                raise ValueError(f"expected prose at start of list item on line {start + 1}")
            _add(claims, "C", content.content, start, content.map[1], kind="list_item")
        elif token.type == "fence":
            _add(claims, "C", "".join(lines[start:end]).strip(), start, end, kind="fence")
            if token.info.strip() in {"java", "python"}:
                if current is None or token.info.strip() != "java":
                    raise ValueError("Java examples must be inside an H3 group")
                if not 5 <= len(token.content.strip().splitlines()) <= 15:
                    raise ValueError(f"Java example on line {start + 1} must have 5–15 lines")
                current["snippets"] += 1
                _add(dus["code_snippets"], "J", token.content.strip(), start, end, group_id=current["id"])
        elif token.type == "paragraph_open" and not list_depth:
            body = _prose(tokens[index + 1])
            if current is None:
                raise ValueError(f"prose on line {start + 1} has no H3 group")
            current["paragraphs"] += 1
            _add(dus["paragraphs"], "P", body, start, end, group_id=current["id"])
            for sentence in sentences(body).sents:
                if sentence.text.strip():
                    _add(claims, "C", sentence.text.strip(), start, end, kind="sentence")
        elif token.type == "inline":
            linked_depth = 0
            for child in token.children:
                if child.type == "link_open":
                    linked_depth += 1
                    _add_file(dus["files"], child.attrGet("href"), start, end, source)
                elif child.type == "link_close":
                    linked_depth -= 1
                elif child.type == "code_inline" and not linked_depth and re.fullmatch(
                        r"[\w./-]+\.(?:java|xml|md|txt|properties|gradle)(?:#L\d+(?:-L?\d+)?)?", child.content):
                    _add_file(dus["files"], child.content, start, end, source)

    if not groups or not dus["files"]:
        raise ValueError("the guide requires H3 groups and local source links")
    for group in groups:
        body = "".join(lines[group["start"]:group["end"]]).strip()
        if group["paragraphs"] != 1 or group["snippets"] not in {1, 2}:
            raise ValueError(f"H3 group {group['id']} needs one paragraph and one or two Java examples")
        value = ratio(body)["ratio"]
        if not isinstance(value, (int, float)) or not 0 < value <= 0.75:
            raise ValueError(f"H3 group {group['id']} has uncovered code ratio: {value}")
        row = _add(dus["texts"], "G", body, group["start"], group["end"], ratio=value)
        assert row["id"] == group["id"]
    return {"claims": claims, "packages": packages, "dus": dus}


def dus_arguments(inventory, source):
    return {"repo_path": str(source.resolve()), **{
        name: [entry["text"] for entry in rows] for name, rows in inventory["dus"].items()
    }}
