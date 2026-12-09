# Fresh verifier in the Commons CSV pipeline

## Design

One paired Codex run used a shared first draft and five verification cycles per arm on a pinned Apache Commons CSV snapshot. Both arms used the baseline-v2 rubric and GPT-6 Sol Low. The root generated revisions in both arms. A fresh child handled the complete verification step in the delegated arm. A separate reviewer assessed the guides against ten fixed checks. [Source snapshot](https://github.com/apache/commons-csv/tree/8ad07df0d453a8066c708a0ff0edce1fdcd474cc) · [Audit and executed examples](evidence/audit.json)

## Results

<!-- stats:start -->
| Metric | inline | delegated |
| --- | ---: | ---: |
| Completed runs | 1/1 | 1/1 |
| Wall time (s) | 140.3 | 631.3 |
| Peak input tokens per request | 47,461 | 45,698 |
| Total tokens, including cached input | 531,684 | 2,800,841 |
| Uncached input tokens | 32,614 | 141,859 |
| Python helper time (s) | 3.520 | 3.874 |
| Checklist items fully met | 8 | 7 |
<!-- stats:end -->

Both arms selected iteration 2. Delegated iteration 3 met **9/10** external checks and added a fourth runnable example. Three fresh verifiers gave byte-identical iterations 3–5 scores from **4.757 to 4.890**. Iteration 2 won with **4.893**. [Selected guide](evidence/delegated-selected.md.txt) · [Third candidate](evidence/delegated-iteration-03.md.txt) · [Scores by iteration](evidence/metrics.json)

The inline arm reused judgments for unchanged text in iterations 2–5. The delegated arm reconstructed them in every iteration. Wall time and tokens describe the two observed workflows with those workloads. Archived guide links resolve from the original output directory in the source snapshot. [Per-run CSV](runs.csv) · [Run instructions](../README.md#run-the-benchmarks)
