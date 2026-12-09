# Documentation generation with OpenCode subagents

`md-doc-gen` calls `code-summarizer` to draft documentation and `md-verifier` to check it and score DUS. The [agent profiles](agents/) use the [original skills and helpers](skillsets_original/). They exchange output paths under `.opencode/` and report incomplete results or undefined DUS criteria explicitly.

## Install

Use OpenCode 2.2.6 and Python 3.11+. Run from this repository with a model available in your OpenCode setup and a free target installation path.

```sh
python -m pip install -r skillsets_original/doc_gen/requirements.txt requests
python install.py /path/to/repo /path/to/repo/.opencode --model openai/gpt-6.1-sol
```

Keep the same Python environment active in the target repository.

```sh
cd /path/to/repo
opencode run --agent md-doc-gen "Generate documentation for this repository."
```

## Experiments

See the [Codex benchmark runner, reports and statistics](experiments/README.md).

## Qualitative DUS in Codex

Evaluate a Java guide with the standalone [DUS skill, Python tool and subagent](skillsets_qualitative_only/README.md).
