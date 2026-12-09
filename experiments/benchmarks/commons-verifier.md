# Verify one Commons CSV guide

Read `.pilot/skills/md_verifier/SKILL.md` and `.pilot/skills/dus/SKILL.md`. Assess the exact `pilot-docs/iteration-NN.md` supplied by the caller against the local source. Preserve the guide, source and other iterations. Work through every judgment in this session.

Run `<job> prepare N`. Read `dus-input.json` and `dus-raw.json` under `.pilot/results/iNN/`. Python handles extraction and numerical scoring. Make each semantic judgment from the document and Java source.

Write `.pilot/results/iNN/judgments.json` with these arrays.

- `claims` contains one row per atomic technical claim from the whole guide. Include `text`, `line` in the guide, `answer` (`yes`, `no`, `unknown`), `source` (relative `path`, `start` and `end` line references) and `reason`. A yes requires supporting source evidence. Check actual behavior, including the text around Java examples.
- `coverage` contains one row each for `read`, `write`, `dialect`, `headers`, `errors`, in order. Include `id`, `answer`, `line` with guide evidence for yes, and `reason`. A yes requires a useful explanation of the workflow.
- `titles` contains one `score` and `reason` per extracted heading. Use 0, 0.5 or 1. Use null for a conventional one-word heading.
- `prose` follows extraction order. Give a paragraph-specific `reason` and six `scores` in order for purpose, accurate readable phrasing, adequate context, actionable specificity, concise organization and evidence traceability. Use 0, 0.5 or 1.
- `examples` follows extraction order. Give a `reason` and two `scores` for context and inputs, then for explanation of expected behavior. Use 0, 0.5 or 1. The scorer incorporates the helper's syntax result.
- `recommendations` lists concrete source-backed edits. Use an empty list when there are none.

Run `<job> score N` and address any validation errors. It writes `report.json` with the original helper results and the guide hash. Return the report path and actual status after completing the assessment.
