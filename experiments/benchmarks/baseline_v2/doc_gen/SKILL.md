---
name: md-doc-gen
description: Generate repository Markdown through bounded generation, evidence verification and targeted revision.
license: MIT
compatibility: opencode
---

# Documentation orchestrator, baseline-v2

Input: repository path; optional output directory, maximum iterations and resource
budget and evaluation scope. Pass the same frozen scope to generator and verifier;
an overview may use explicit workflow obligations instead of exhaustive API coverage.
Default maximum iterations: 5. Sibling skills: code-summarizer, md-verifier,
evaluate-dus. Dependencies: ../requirements.txt. The agent orchestrates these skills;
helpers perform extraction and arithmetic. Preserve repository source files.

1. Record repository revision/content manifest, model identity, helper versions,
   prompt versions, budget, and start time. Create output directory and initialize
   best artifact to null. Never overwrite another run's outputs.
2. Invoke code-summarizer; save the complete Markdown and planning artifacts with
   iteration-specific paths. Record generation duration and available token usage.
3. Invoke md-verifier on that exact saved document. It invokes evaluate-dus. Preserve
   raw claim/entity verdicts and DUS items. Record duration, usage, missingness and
   errors. Do not reuse previous scores or unversioned inventories.
4. Use sibling metrics.py `calculate_composite_score(P, R, DUS)`. Its scale is 0–5;
   inputs are 0–1. Missing components produce null. Record the score version.
5. Use `select_best_artifact` on successful fully scored artifacts. The first valid
   zero-scoring artifact is eligible; ties retain the earlier artifact. Partial or
   failed evaluations cannot outrank valid results. If no fully scored artifact
   exists, retain the latest generated artifact as explicitly UNRANKED, with errors;
   do not claim it is best. If none was generated, report generation failure.
6. Stop at budget, maximum iterations, or when actionable verification findings are
   exhausted. Legacy thresholds P/R/F=.65 and DUS=.7 may be reported for continuity,
   but are uncalibrated and do not prove quality. Do not loop solely to inflate them.
7. For another iteration, invoke the generator with the prior report. It may revise
   affected sections while preserving supported material. Save a new artifact;
   identical output means no progress and stops the loop. Verify before selection.
8. Deliver selected or unranked Markdown, all reports and a comparison table:
   iteration, status, P, R, F, DUS, composite, generation time, verification time,
   input/output tokens, unavailable components. Use null/N/A rather than zero for
   errors. Monetary cost is unavailable unless pricing and billing units are known.

Error policy: retry a transient tool failure once within budget; retain its event.
Parse errors, missing dependencies and malformed verdicts are evaluation failures,
not observations of bad documentation. Never invent a numeric result. Preserve
original and repaired metric names separately when performing comparisons.
