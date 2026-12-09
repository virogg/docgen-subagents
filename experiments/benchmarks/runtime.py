"""Run Codex and collect benchmark evidence from its JSONL traces."""

import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path
from shlex import join
from urllib.request import urlopen


EXPERIMENTS = Path(__file__).resolve().parents[1]
SKILLS = EXPERIMENTS.parent / "skillsets_original"
MODEL = "gpt-6-sol"
EFFORT = "low"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read_events(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_helper(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def job_command(*args):
    return join((sys.executable, "-B", str(EXPERIMENTS / "benchmark.py"), *args))


def fingerprints(root, *, ignore=()):
    return {path.relative_to(root).as_posix(): digest(path) for path in sorted(root.rglob("*"))
            if path.is_file() and not path.is_relative_to(root / ".git")
            and not any(path.is_relative_to(root / prefix) for prefix in ignore)}


@dataclass(frozen=True)
class Snapshot:
    repository: str
    commit: str
    archive_sha256: str

    @property
    def url(self):
        return f"https://codeload.github.com/{self.repository}/tar.gz/{self.commit}"

    def extract(self, output, archive=None):
        if archive is None:
            archive = output / "source.tar.gz"
            with urlopen(self.url, timeout=60) as response, archive.open("xb") as file:
                shutil.copyfileobj(response, file)
        if digest(archive) != self.archive_sha256:
            raise ValueError(f"archive checksum differs from pinned snapshot of {self.repository}")
        sources = output / "source"
        sources.mkdir()
        with tarfile.open(archive, "r:gz") as handle:
            handle.extractall(sources, filter="data")
        source = sources / f"{self.repository.split('/')[-1]}-{self.commit}"
        if not source.is_dir():
            raise ValueError("unexpected snapshot directory")
        return source


def run_codex(codex, workspace, logs, prompt, timeout):
    command = [codex, "exec", "--ignore-user-config", "--skip-git-repo-check", "--model", MODEL,
               "-c", f'model_reasoning_effort="{EFFORT}"', "-c", 'approval_policy="never"',
               "-c", 'web_search="disabled"', "--sandbox", "workspace-write", "--enable", "multi_agent_v2",
               "--disable", "apps", "--disable", "plugins", "--color", "never", "--json",
               "--output-last-message", str(logs / "last-message.md"), "-"]
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "prompt.txt").write_text(prompt, encoding="utf-8")
    epoch = time.time()
    start = time.monotonic()
    timed_out = False
    with (logs / "prompt.txt").open(encoding="utf-8") as stdin, \
            (logs / "events.jsonl").open("x", encoding="utf-8") as stdout, \
            (logs / "stderr.log").open("x", encoding="utf-8") as stderr:
        process = subprocess.Popen(command, cwd=workspace, stdin=stdin, stdout=stdout, stderr=stderr,
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, start_new_session=True)
        try:
            process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            except ProcessLookupError:
                process.wait()
            if isinstance(error, KeyboardInterrupt):
                raise
            timed_out = True
    execution = {"exit_code": process.returncode, "timed_out": timed_out,
                 "wall_seconds": time.monotonic() - start, "started_at": epoch}
    write_json(logs / "execution.json", execution)
    return execution


def completed_thread(execution, logs):
    if execution["timed_out"] or execution["exit_code"]:
        raise ValueError(f"Codex timed out or failed; see {logs / 'stderr.log'}")
    events = read_events(logs / "events.jsonl")
    starts = [event["thread_id"] for event in events if event["type"] == "thread.started"]
    if len(starts) != 1 or sum(event["type"] == "turn.completed" for event in events) != 1:
        raise ValueError("expected one completed Codex turn")
    return starts[0]


def session_metrics(sessions, root_id, workers, started_at=0):
    """Sum root and child token counts and find the largest model request."""
    paths = list(sessions.rglob(f"rollout-*{root_id}.jsonl"))
    if len(paths) != 1:
        raise ValueError("expected one persisted root rollout in the Codex sessions directory")
    root_path = paths[0]
    root = read_events(root_path)
    traces = {"root": root}
    for path in sessions.rglob("rollout-*.jsonl"):
        if path == root_path:
            continue
        try:
            if path.stat().st_mtime < started_at:
                continue
            with path.open(encoding="utf-8") as stream:
                source = json.loads(stream.readline())["payload"].get("source")
        except (OSError, ValueError, KeyError):
            continue
        spawn = source.get("subagent", {}).get("thread_spawn", {}) if isinstance(source, dict) else {}
        if spawn.get("parent_thread_id") == root_id:
            role = spawn["agent_path"].split("/")[-1]
            if role in traces:
                raise ValueError(f"duplicate rollout for worker {role}")
            traces[role] = read_events(path)

    calls = [json.loads(row["payload"]["arguments"]) for row in root
             if row["type"] == "response_item" and row["payload"].get("type") == "function_call"
             and row["payload"].get("name") == "spawn_agent"]
    if set(traces) != {"root", *workers} or sorted(call.get("task_name", "") for call in calls) != sorted(workers):
        raise ValueError("observed Codex workers differ from planned workers")
    settings = {"model": MODEL, "reasoning_effort": EFFORT, "fork_turns": "none"}
    if any(any(call.get(key) != value for key, value in settings.items()) for call in calls):
        raise ValueError("workers did not request the pinned model, effort and fresh context")

    total, uncached, peak = 0, 0, 0
    for role, records in traces.items():
        contexts = {(row["payload"].get("model"), row["payload"].get("effort"))
                    for row in records if row["type"] == "turn_context"}
        messages = [row["payload"] for row in records if row["type"] == "event_msg"]
        if contexts != {(MODEL, EFFORT)} or not any(msg["type"] == "task_complete" for msg in messages):
            raise ValueError(f"{role} has an incomplete turn or unexpected model or effort")
        usage = [msg["info"] for msg in messages if msg["type"] == "token_count" and msg.get("info")]
        if not usage:
            raise ValueError(f"{role} emitted no token usage")
        counts = usage[-1]["total_token_usage"]
        if not (0 <= counts["cached_input_tokens"] <= counts["input_tokens"]
                and counts["total_tokens"] == counts["input_tokens"] + counts["output_tokens"]):
            raise ValueError(f"{role} emitted inconsistent token usage")
        total += counts["total_tokens"]
        uncached += counts["input_tokens"] - counts["cached_input_tokens"]
        peaks = [item["last_token_usage"]["input_tokens"] for item in usage if item.get("last_token_usage")]
        if not peaks:
            raise ValueError(f"{role} emitted no per-request token usage")
        peak = max(peak, *peaks)
    return {"peak_input_tokens": peak, "total_tokens": total, "uncached_input_tokens": uncached}
