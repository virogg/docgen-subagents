# Subagent benchmarks

These Codex runs compare delegation at three points in the documentation pipeline. Each report lists its fixture, completed runs, and scope.

| Experiment | Fixture | Repeats | Observed result |
| --- | --- | ---: | --- |
| [Qualitative-only DUS](dus-qualitative/REPORT.md) | JSON.simple | 2 blocks | Smaller peak context and token use, higher wall time |
| [Fidelity and coverage workers](md-verifier/REPORT.md) | JSON.simple | 5 pairs | Smaller peak context, higher wall time and token use |
| [Fresh verifier in the full pipeline](commons-csv-pipeline/REPORT.md) | Apache Commons CSV | 1 pair | Stronger intermediate guide, lower checklist coverage in the selected guide |

## Run the benchmarks

Use Python 3.12+ and a signed-in Codex CLI with access to `gpt-6-sol`. The scripts were tested with Codex CLI 0.172.0. Run from the repository root in an activated virtual environment. The runner pins low reasoning effort for every root and worker and downloads checksum-verified public source archives.

```sh
python -m pip install -r experiments/requirements.txt
python -B experiments/benchmark.py dus-qualitative --output /tmp/dus-runs
python -B experiments/benchmark.py md-verifier --output /tmp/verifier-runs
python -B experiments/benchmark.py commons-csv-pipeline --output /tmp/commons-runs
```

Each output directory must be new. Use `--blocks 1` for one complete comparison, `--prepare-only` to check a fixture before inference, or `--source-archive` to supply a local copy of the pinned archive. The default counts match the reports above and alternate variant order across blocks. Commons CSV checks all five iterations in each arm, selects the highest-scoring guide and then runs a separate checklist audit.

The runner saves a fresh `runs.csv`, the source and model manifest, prompts, JSONL events and evaluation artifacts. The CSV includes wall time, token usage across all native workers, peak input and helper time. The separate Commons CSV checklist audit has its own execution log. Incomplete runs retain their errors. [Runner](benchmark.py)

## Recalculate the tables

Run from the repository root with Python 3.11 or later. Each report has a [per-run CSV](dus-qualitative/runs.csv). Its `block` column identifies matched runs, `arm` identifies the variant, and `complete` indicates successful completion. Blank metric cells are missing observations.

```sh
python3 experiments/summarize.py experiments/dus-qualitative/runs.csv
python3 experiments/summarize.py experiments/dus-qualitative/runs.csv --baseline full-child --json
python3 -B -m unittest discover -s experiments/tests
```

Markdown shows means over completed runs. JSON adds observation counts, medians, sample standard deviations, ranges and paired changes against the named baseline. Each paired change uses blocks with a completed measurement in both arms. Positive change is candidate minus baseline, and percentage change uses the matched baseline mean.
