# Qualitative-only DUS

## Design

On one frozen JSON.simple guide, Codex ran DUS in the root session, delegated the entire step, or delegated only qualitative judgments. GPT-6 Sol Low ran each variant twice, with the order reversed in the second block. The test timed the DUS step.

In the qualitative variant, Python measured text, code and local references and computed the aggregate. A fresh subagent assessed purpose, code frequency, prose voice and density, and example usefulness. Its input was 9,352 bytes in both blocks.

## Results

<!-- stats:start -->
| Metric | inline | full-child | qualitative |
| --- | ---: | ---: | ---: |
| Completed runs | 2/2 | 2/2 | 2/2 |
| Wall time (s) | 53.3 | 59.2 | 67.7 |
| Peak input tokens per request | 41,603 | 34,146 | 23,492 |
| Total tokens, including cached input | 322,853 | 314,060 | 187,543 |
| Uncached input tokens | 29,734 | 29,732 | 27,003 |
| Python helper time (s) | 0.654 | 0.811 | 0.781 |
| DUS | 0.8343 | 0.8352 | 0.8352 |
<!-- stats:end -->

Compared with full delegation, qualitative-only reduced mean peak input by **31.2%** and total tokens by **40.3%**. Mean wall time rose **14.3%** and the mean DUS matched. These are two repeats on one guide. The tested helper counted text and code segments in its ratio because it passed pairs into the line counter. This affects the interpretation of code-frequency judgments.

[Per-run CSV](runs.csv) · [Frozen guide](../benchmarks/fixtures/dus-guide.md) · [Run instructions](../README.md#run-the-benchmarks) · [Install the Codex skill](../../skillsets_qualitative_only/README.md)
