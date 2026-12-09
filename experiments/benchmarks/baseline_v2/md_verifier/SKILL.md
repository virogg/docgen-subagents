---
name: md-verifier
description: Evaluate repository Markdown against source evidence; report baseline-v2 scores and missing observations.
license: MIT
compatibility: opencode
---

# Evidence-grounded documentation verification

Inputs: `document_path`, `repository_name`, optional explicit evaluation scope.
Do not modify the document or repository. Use sibling `verifier_utils.py` functions,
which return raw numbers or Python None (JSON null), not objects with ratio/f_score keys.
Install dependencies from `../requirements.txt` in an isolated environment.

## 1. Atomic factual support

Read the complete document. Split compound sentences and bullets into independently
verifiable claims. Record claim ID, verbatim text, document location, yes/no/unknown
verdict, source path and line span, and a short justification. Evaluate behaviors,
preconditions, defaults and exceptions against implementations/config/tests; matching
an identifier alone is not entailment. Distinguish claims about intended contracts
from observations about implementations. Do not infer absent intent.

Check code examples separately with evaluate-dus; their surrounding behavioral
assertions still enter the claim list. Report omitted/unreviewed regions explicitly.
`yes` means evidence supports the full atomic claim; `no` means contradiction;
`unknown` means insufficient evidence. Unknown remains in the denominator.
Call `calculate_coverage_adjusted_fidelity(verdicts, document_path)`: despite its
compatibility name, v2 computes support precision without any word-density penalty.
No claims means null, not perfect or zero factuality.

## 2. Coverage

Execute `codebase_to_blocks(repository_name)`, save exact JSON and source revision.
It traverses all Java source roots, excluding named build/test/cache directories,
extracts declared packages and reachable public types, methods and constructors,
including nested types, records and implicit interface methods. It does not resolve
module exports, synthesize record accessors or extract public fields. Those limits
must accompany the score. Parse failure is an evaluation error, never empty success. For best-effort analysis,
use `extract_inventory`: retain its partial status, files_attempted/files_parsed and
all error paths. Never present its partial denominator as whole-repository coverage.

The denominator is the explicit extracted entity set (or a separately frozen scoped
obligation set when supplied). Judge each entity individually: yes requires a useful
explanation of purpose/behavior or usage; a bare name/path does not suffice. Record
entity_id, verdict, document evidence and reason. Never copy a package verdict to
its members. Use `calculate_correct_verdicts_ratio` for entity coverage. Report
package/architecture coverage separately. Label sampled coverage as sampled; do not
call it whole-repository completeness. An extractor-derived denominator is not an
independent gold standard; retain extraction limitations.

Cache only with matching source manifest and extractor version. Do not trust a JSON
file merely because it exists. No entities means null plus an explanation.

## 3. Composite and DUS

Call `calculate_f_quality_score(P, R)` with beta 0.75. This is a harmonic composite,
not conventional precision/recall from a shared classification set. Zero/zero is
zero; missing input propagates null. Invoke sibling evaluate-dus with document and
repository paths. Preserve its applicability and network status.

Output a report plus machine-readable JSON containing metric_version=baseline-v2,
status=ok/partial/error, document/source hashes, MD_to_Code_Score, Code_to_MD_Score,
F_Quality_Score, final_dus_score, claim/coverage counts, detailed verdicts, missing
observations, timings and recommendations. Scalars are 0–1 or null. Never substitute
zero for an execution failure. Keep unsupported claims distinct from contradictions.
Legacy thresholds are uncalibrated heuristics; do not label their attainment proof
of production readiness. Preserve raw evidence for independent rescoring.
