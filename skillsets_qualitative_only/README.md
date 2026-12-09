# Qualitative DUS for Codex

Evaluate a Markdown guide to a Java repository. Python measures prose, Java examples and local references. A fresh Codex subagent judges purpose, voice, density and example usefulness from the prepared input. Python validates the judgments and computes the Developer Usefulness Score (DUS).

## Install in a project

Run from this checkout with Python 3.11+ in the same environment you use to launch Codex.

```sh
dus_project=/path/to/java-repo
mkdir -p "$dus_project/.agents/skills" "$dus_project/.codex/agents"
cp -R skillsets_qualitative_only/dus-qualitative "$dus_project/.agents/skills/"
cp skillsets_qualitative_only/agents/dus-qualitative.toml "$dus_project/.codex/agents/"
python -m pip install -r skillsets_qualitative_only/requirements.txt
```

Start a new Codex session in the target project with project configuration enabled. The bundled subagent uses GPT-6 Sol Low. [Codex skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Custom Codex agents](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)

```sh
cd "$dus_project"
codex --enable multi_agent_v2 --model gpt-6-sol -c 'model_reasoning_effort="low"'
```

```text
Use $dus-qualitative to evaluate docs/guide.md against this repository.
```

Ask the verifier to use `$dus-qualitative` for its DUS step when evaluating a guide. Guides with prose under H3 sections, fenced `java` examples and local source links fit the rubric. Unsupported input such as external URLs yields `partial` with explicit gaps.

The run directory contains measurements in `prepared.json`, the worker's input in `qualitative-input.json`, its decisions in `judgments.json`, and the final score in `dus-result.json`. [Experiment report](../experiments/dus-qualitative/REPORT.md)
