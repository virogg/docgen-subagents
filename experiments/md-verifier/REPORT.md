# Fidelity and coverage workers

## Design

Five paired Codex runs used one JSON.simple guide and GPT-6 Sol Low, alternating arm order. In the split arm, two fresh workers judged Markdown claims against the source and Java package coverage against the guide. Both arms used the same deterministic inventory and scoring, and the root evaluated DUS in line. The answer key contained four planted defects and eight positive checks. Two transport-affected pairs were repeated as whole pairs.

## Results

<!-- stats:start -->
| Metric | inline | split |
| --- | ---: | ---: |
| Completed runs | 5/5 | 5/5 |
| Wall time (s) | 121.9 | 153.1 |
| Peak input tokens per request | 53,113 | 49,558 |
| Total tokens, including cached input | 629,778 | 997,022 |
| Uncached input tokens | 41,070 | 76,968 |
| Python helper time (s) | 0.630 | 0.629 |
| MD-to-Code | 0.8571 | 0.8381 |
| Code-to-MD | 0.5000 | 0.5000 |
| F-quality | 0.6818 | 0.6739 |
| DUS | 0.8323 | 0.8351 |
| Planted defects found per run | 4.0 | 4.0 |
| Positive controls passed per run | 8.0 | 8.0 |
<!-- stats:end -->

The split arm took **25.6%** longer, used **58.3%** more tokens and reduced average peak input by **6.7%**. Both arms passed all labeled checks. The two disagreements out of 115 claim and package decisions involved the same unlabeled example claim. The study covers one small guide with two Java packages. [Per-run CSV](runs.csv)

[Frozen guide](../benchmarks/fixtures/verifier-guide.md) · [Answer key](../benchmarks/fixtures/verifier-key.json) · [Run instructions](../README.md#run-the-benchmarks)
