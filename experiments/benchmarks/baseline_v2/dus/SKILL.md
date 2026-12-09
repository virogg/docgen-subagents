---
name: evaluate-dus
description: Diagnose Markdown structure, examples and references; return an explicitly unvalidated usefulness proxy.
license: MIT
compatibility: opencode
---

# DUS baseline-v2

Inputs: repository root and document path. Read only. Helper: sibling
`md_quality_metrics.py`; dependency file: `../requirements.txt`.
This score is a structural/editorial proxy, not validated developer task usefulness.

## Extraction and invocation

Extract titles, whole prose sections (`texts`), individual paragraphs, fenced code
snippets as `{language, code}`, HTTP(S) links, and exact local link destinations.
Preserve Markdown paths including ../ and fragments; never repair them before
checking. Include all fenced languages; unsupported checks must stay unavailable.
Use actual paragraph boundaries, not an assumption that H3 encloses every paragraph.

Call `get_total_info(repo_path, titles, texts, paragraphs, code_snippets, links,
files, document_path=document_path)`. Explicitly set url_check_timeout=0 for offline
or controlled benchmarks. Java snippets use syntax checks including missing tokens;
Python uses ast.parse; unsupported languages are reported rather than parsed as Java.
Syntax acceptance is not compilation, execution or behavioral correctness. Mark
pseudocode/fragments and interpretation limits. Do not treat unsupported snippets as
zero-error successes. Report network reachability separately from content validity.

## Item scoring

Retain per-item scores and reasons, each 0–1:
- Titles: 1 for 2–6 tokens, .5 for 7–10, 0 otherwise; conventional single-word
  headings may be marked not applicable with the explicit reason.
- Prose: mean of purpose explanation, accurate readable phrasing, adequate context,
  actionable specificity, concise organization, and evidence traceability. Use
  0=absent/incorrect, .5=partial, 1=satisfied for each dimension. Report Flesch and
  length only as English-language diagnostics, not facts about user productivity.
- Examples: mean of syntactic validity, context/inputs supplied, and explanation of
  expected behavior. Unchecked syntax is unavailable, not a passing grade.
- References: use helper's exact-path score and available URL reachability score.

Average items within each applicable component, then call
`calculate_dus_score([title_mean, prose_mean, example_mean, url_score, path_score])`.
None/null means absent or unavailable and is excluded; observed zero remains in the
mean. All absent means null. Report the count and names of components used; scores
with different applicability are not directly comparable without that context.
No offline penalties. This v2 formula and prose rubric differ from legacy DUS;
compare both on fixed artifacts before attributing changes to generation quality.

Return JSON: metric_version, extraction_summary, tool_metrics, item_scores,
aggregate_averages, applicable_components, unavailable_components, final_dus_score,
network_available_status, limitations. Preserve errors and do not fabricate scores.
