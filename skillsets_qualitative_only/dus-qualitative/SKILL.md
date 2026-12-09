---
name: dus-qualitative
description: Use when evaluating Developer Usefulness Score (DUS) for a Markdown guide to a Java repository, including the DUS step of Markdown verification.
---

# DUS with qualitative delegation

1. Use the user's repository and Markdown paths. Pick a fresh output directory in the project workspace. Resolve `scripts/dus_tool.py` relative to this skill and run `python -B <tool> prepare --repo <repo> --document <markdown> --output <directory>`.
2. Launch one `dus_qualitative` custom Codex agent. Select `agent_type="dus_qualitative"` with a fresh context (`fork_turns="none"` when exposed). Pass only the absolute paths to `qualitative-input.json`, `judgments.json`, and this skill's [qualitative rubric](references/qualitative-rubric.md). Wait for the judgment file.
3. Run `python -B <tool> score --output <directory>`. If validation fails, send the error to the same subagent and score again after it fixes the file. Read `dus-result.json` and return its path, `status`, `final_dus_score`, and any `rubric_gaps`. In a verifier workflow, include these values in the quality report.

Python owns title length, readability, paragraph size, local reference checks, and aggregation. A `partial` result preserves a genuine rubric gap and a null aggregate.
