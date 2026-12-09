# Subagent benchmarks

These Codex runs compare delegation at three points in the documentation pipeline. Each report lists its fixture, completed runs, and scope.

| Experiment | Fixture | Repeats | Observed result |
| --- | --- | ---: | --- |
| [Qualitative-only DUS](dus-qualitative/REPORT.md) | JSON.simple | 2 blocks | Smaller peak context and token use, higher wall time |
| [Fidelity and coverage workers](md-verifier/REPORT.md) | JSON.simple | 5 pairs | Smaller peak context, higher wall time and token use |
| [Fresh verifier in the full pipeline](commons-csv-pipeline/REPORT.md) | Apache Commons CSV | 1 pair | Stronger intermediate guide, lower checklist coverage in the selected guide |

## Recalculate the tables

Run from the repository root with Python 3.11 or later. Each report has a [per-run CSV](dus-qualitative/runs.csv). Its `block` column identifies matched runs, `arm` identifies the variant, and `complete` indicates successful completion. Blank metric cells are missing observations.

```sh
python3 experiments/summarize.py experiments/dus-qualitative/runs.csv
python3 experiments/summarize.py experiments/dus-qualitative/runs.csv --baseline full-child --json
python3 -m unittest discover -s experiments/tests
```

Markdown shows means over completed runs. JSON adds observation counts, medians, sample standard deviations, ranges and paired changes against the named baseline. Each paired change uses blocks with a completed measurement in both arms. Positive change is candidate minus baseline, and percentage change uses the matched baseline mean.
