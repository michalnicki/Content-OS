"""Opt-in, zero-API-cost local Codex worker for approved GitHub issues.

The GitHub CLI handles coordination; Codex CLI uses the existing ChatGPT login.
The worker never auto-merges or touches the operator's checked-out dev tree.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

LABEL = "codex-approved"
MODEL = "gpt-5.6-sol"
MAX_MODEL_CALLS_PER_DAY = 4
MAX_ATTEMPTS_PER_ISSUE = 2
MAX_FILES = 10
MAX_LINES = 700


class WorkerError(Exception):
    pass


def command(args: list[str], *, cwd: Path, timeout: int = 90,
            check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=cwd, text=True, encoding="utf-8",
                            errors="replace", stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=timeout, check=False)
    if check and result.returncode:
        raise WorkerError(f"{args[0]} {args[1] if len(args)>1 else ''} failed: "
                          f"{(result.stderr or result.stdout)[-1500:]}")
    return result


def gh(repo: Path, args: list[str], *, allow_failure: bool = False) -> Any:
    result = command(["gh", *args], cwd=repo, check=not allow_failure)
    if allow_failure and not result.stdout.strip() and "no checks reported" in result.stderr.lower():
        return []
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise WorkerError(f"Invalid JSON from gh {' '.join(args[:2])}") from exc


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def today() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"issues": {}, "usage": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise WorkerError("Invalid worker state")
    data.setdefault("issues", {})
    data.setdefault("usage", {})
    return data


def save_state(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="worker-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


@contextlib.contextmanager
def exclusive_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        if not f.read(1):
            f.seek(0)
            f.write(b"0")
            f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise WorkerError("Another worker is already running") from exc
        else:
            import fcntl
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise WorkerError("Another worker is already running") from exc
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def eligible(issue: dict) -> bool:
    labels = issue.get("labels", [])
    return issue.get("state", "OPEN").upper() == "OPEN" and any(
        (x.get("name") if isinstance(x, dict) else x) == LABEL for x in labels)


def branch_for(issue: dict) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", issue.get("title", "task").lower()).strip("-")[:35]
    return f"codex/issue-{int(issue['number'])}-{slug or 'task'}"


def clean_codex_environment() -> dict[str, str]:
    # Explicit allowlist prevents forwarding app and provider credentials to the LLM process.
    allowed = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP",
               "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "APPDATA",
               "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "CODEX_HOME",
               "NUMBER_OF_PROCESSORS", "LANG", "LC_ALL", "TERM"}
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def budget_available(state: dict) -> bool:
    return state["usage"].get(today(), 0) < MAX_MODEL_CALLS_PER_DAY


def preflight(repo: Path, execute: bool) -> None:
    for tool in ("git", "gh", "codex"):
        if not shutil.which(tool):
            raise WorkerError(f"Missing {tool}; install/configure it before running the worker")
    if not (repo / "AGENTS.md").exists() or not (repo / "docs/CURRENT_MILESTONE.md").exists():
        raise WorkerError("Missing canonical Content OS project documents")
    command(["git", "rev-parse", "--show-toplevel"], cwd=repo)
    command(["git", "ls-remote", "--exit-code", "origin", "refs/heads/dev"], cwd=repo)
    command(["gh", "auth", "status"], cwd=repo)
    login = command(["codex", "login", "status"], cwd=repo)
    if "chatgpt" not in (login.stdout + login.stderr).lower():
        raise WorkerError("Codex must be signed in via ChatGPT, not an API key")
    if execute:
        command(["git", "fetch", "origin", "dev"], cwd=repo)


def approved_issues(repo: Path, selected: int | None) -> list[dict]:
    args = ["issue", "list", "--state", "open", "--label", LABEL,
            "--limit", "100", "--json", "number,title,body,labels,state"]
    issues = gh(repo, args)
    return [issue for issue in sorted(issues, key=lambda i: i["number"])
            if eligible(issue) and (selected is None or issue["number"] == selected)]


def check_open_overlap(repo: Path, issue: dict, branch: str) -> list[dict]:
    open_prs = gh(repo, ["pr", "list", "--state", "open", "--limit", "100",
                          "--json", "number,title,body,headRefName"])
    for pr in open_prs:
        if pr.get("headRefName") == branch or re.search(
                rf"(?<!\d)#?{issue['number']}(?!\d)", pr.get("body") or ""):
            raise WorkerError(f"Issue already associated with PR #{pr['number']}; reconcile manually")
    return open_prs


def make_worktree(repo: Path, issue: dict, branch: str) -> Path:
    target = repo.parent / f"Content-OS-codex-issue-{issue['number']}"
    if target.exists():
        raise WorkerError(f"Worktree path exists: {target}. Reconcile before proceeding")
    remote_branch = command(["git", "ls-remote", "--heads", "origin", branch], cwd=repo)
    if remote_branch.stdout.strip():
        raise WorkerError(f"Remote branch {branch} already exists; reconcile before proceeding")
    command(["git", "worktree", "add", "-b", branch, str(target), "origin/dev"], cwd=repo)
    # Publish task ownership immediately before giving the coding agent any write access.
    command(["git", "push", "-u", "origin", branch], cwd=target, timeout=120)
    return target


def build_prompt(issue: dict, prs: list[dict], failure: str = "") -> str:
    pr_context = "\n".join(f"- PR #{p['number']}: {p['title']}" for p in prs[:30])
    return f"""You are implementing an explicitly approved Content OS GitHub issue.
Read AGENTS.md, docs/CURRENT_MILESTONE.md and relevant domain contracts.
Respect scope freeze, tenant/provider safety, Human Review and local/CI validation.
BEFORE editing, examine currently open PRs below and relevant git history for overlap.
If the issue is superseded, overlapping, ambiguous or cannot be safely done, do NOT edit;
report the blocker. Do not broaden scope or create duplicate infrastructure.
Never read .env/secrets/media; do not use paid APIs; do not merge/publish.
Only edit within this isolated git worktree. Do not commit, push, create PRs or
modify git worktrees yourself; the host worker handles those operations.
Keep the final response short: changes, targeted tests, manual test steps, blockers.
Issue #{issue['number']}: {issue['title']}
{issue.get('body','')[:12000]}
Open PRs (check for domain overlap):
{pr_context}
Previous CI failure (if any):
{failure[:8000]}
"""


def codex_call(repo: Path, worktree: Path, prompt: str, state: dict, log: Path,
               timeout: int) -> None:
    if not budget_available(state):
        raise WorkerError("Daily Codex invocation limit reached; no paid API fallback")
    state["usage"][today()] = state["usage"].get(today(), 0) + 1
    save_state(repo / ".runtime/codex-worker/state.json", state)
    log.parent.mkdir(parents=True, exist_ok=True)
    # stdin prevents Windows command-length limits and avoids logging prompts in process arguments.
    summary_path = log.with_name(log.stem + "-summary.txt")
    args = ["codex", "exec", "--sandbox", "workspace-write", "--model", MODEL,
            "--config", "model_reasoning_effort=medium",
            "--output-last-message", str(summary_path), "-"]
    with log.open("w", encoding="utf-8") as stream:
        try:
            result = subprocess.run(args, input=prompt, cwd=worktree, env=clean_codex_environment(),
                                    text=True, encoding="utf-8", errors="replace",
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=timeout,
                                    check=False)
        except subprocess.TimeoutExpired as exc:
            raise WorkerError("Codex time limit exceeded; intervention required") from exc
    if result.returncode:
        raise WorkerError(f"Codex failed with exit {result.returncode}; see {log}")


def validated_changes(worktree: Path) -> None:
    # Never stage the whole user's production tree. This worktree began from a clean dev.
    command(["git", "add", "-A"], cwd=worktree)
    staged = command(["git", "diff", "--cached", "--name-only"], cwd=worktree).stdout.splitlines()
    if not staged:
        raise WorkerError("Codex made no file changes; no PR created")
    if len(staged) > MAX_FILES or any(
            path == ".env" or path.startswith(("secrets/", "media/", ".runtime/"))
            for path in staged):
        raise WorkerError("Changed-file count or protected path guard failed; manual review required")
    changes = command(["git", "diff", "--cached", "--numstat"], cwd=worktree).stdout.splitlines()
    lines = sum(sum(int(n) for n in row.split("\t")[:2] if n.isdigit()) for row in changes)
    if lines > MAX_LINES:
        raise WorkerError("Change-size guard exceeded; manual scope review required")
    command(["git", "diff", "--cached", "--check"], cwd=worktree)


def local_check(worktree: Path, timeout: int = 1500) -> None:
    bash = shutil.which("bash")
    if not bash and os.name == "nt":
        candidate = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Git/bin/bash.exe"
        bash = str(candidate) if candidate.exists() else None
    if not bash:
        raise WorkerError("Git Bash unavailable; cannot validate changes")
    command([bash, "scripts/codex_check.sh"], cwd=worktree, timeout=timeout)


def push_and_pr(repo: Path, worktree: Path, issue: dict, branch: str) -> str:
    command(["git", "commit", "-m", f"Codex: implement approved issue #{issue['number']}"], cwd=worktree)
    command(["git", "push", "origin", branch], cwd=worktree, timeout=120)
    command(["gh", "pr", "create", "--base", "dev", "--head", branch,
             "--title", f"Codex: {issue['title'][:110]}",
             "--body", f"Implements approved issue #{issue['number']}.\n\n"
                       "Automated checks pending. Manual review/acceptance required. "
                       "No automatic merge."], cwd=repo)
    pr = gh(repo, ["pr", "view", branch, "--json", "url"])
    return pr["url"]


def update_ci(repo: Path, item: dict) -> None:
    checks = gh(repo, ["pr", "checks", item["pr"], "--json", "name,state,bucket"], allow_failure=True)
    if not checks or any(c.get("bucket") == "pending" for c in checks):
        item["status"] = "WAITING_CI"
    elif any(c.get("bucket") == "fail" for c in checks):
        item["status"] = "CI_FAILED"
    elif all(c.get("bucket") == "pass" for c in checks):
        item["status"] = "READY_FOR_MANUAL_REVIEW"
    else:
        item["status"] = "BLOCKED"
        item["reason"] = f"Unrecognized CI check state: {checks}"
    item["updated_at"] = utc()


def latest_failed_log(repo: Path, branch: str) -> str:
    runs = gh(repo, ["run", "list", "--branch", branch, "--limit", "10",
                     "--json", "databaseId,conclusion,status"])
    failures = [r for r in runs if r.get("conclusion") == "failure"]
    if not failures:
        return "CI reported failure but no failed workflow log was found."
    log = command(["gh", "run", "view", str(failures[0]["databaseId"]), "--log-failed"],
                  cwd=repo, timeout=120, check=False)
    return (log.stdout or log.stderr)[-8000:]


def resume_blocked(repo: Path, state: dict, issue: dict, logdir: Path, timeout: int) -> str:
    """Explicit one-time retry of a clean, known blocked worktree; never create another."""
    key = str(issue["number"])
    item = state["issues"].get(key)
    if not item or item.get("status") != "BLOCKED":
        raise WorkerError(f"Issue #{key} is not a blocked worker task")
    if item.get("reason") != "Codex made no file changes; no PR created":
        raise WorkerError("This blocker is not safe for automatic resume; reconcile manually")
    if item.get("attempts", 0) >= MAX_ATTEMPTS_PER_ISSUE:
        raise WorkerError("Issue retry cap reached")
    branch = branch_for(issue)
    if item.get("branch") != branch or item.get("pr"):
        raise WorkerError("Unexpected branch or PR on blocked task")
    worktree = Path(item["worktree"])
    if not worktree.is_dir():
        raise WorkerError("Blocked worktree is missing")
    registered = command(["git", "worktree", "list", "--porcelain"], cwd=repo).stdout
    registered_paths = [line[9:].replace("\\", "/").casefold()
                        for line in registered.splitlines() if line.startswith("worktree ")]
    if str(worktree.resolve()).replace("\\", "/").casefold() not in registered_paths:
        raise WorkerError("Blocked worktree is not registered in git")
    current_branch = command(["git", "branch", "--show-current"], cwd=worktree).stdout.strip()
    if current_branch != branch:
        raise WorkerError("Blocked worktree branch changed; manual reconciliation required")
    if command(["git", "status", "--porcelain"], cwd=worktree).stdout.strip():
        raise WorkerError("Blocked worktree contains changes; manual reconciliation required")
    prs = check_open_overlap(repo, issue, branch)
    item.update(status="RUNNING", attempts=item["attempts"] + 1, updated_at=utc())
    save_state(repo / ".runtime/codex-worker/state.json", state)
    try:
        codex_call(repo, worktree, build_prompt(issue, prs), state,
                   logdir / f"issue-{key}-resume.log", timeout)
        validated_changes(worktree)
        local_check(worktree)
        item["pr"] = push_and_pr(repo, worktree, issue, branch)
        item.update(status="WAITING_CI", reason="", updated_at=utc())
    except (WorkerError, subprocess.TimeoutExpired) as exc:
        item.update(status="BLOCKED", reason=str(exc), updated_at=utc())
    return f"Issue #{key}: {item['status']} {item.get('reason','')} {item.get('pr','')}"



def finalize_blocked(repo: Path, state: dict, issue: dict) -> str:
    """Finish an already generated checkpoint after a local-validation environment failure.

    Does not invoke Codex or consume another model attempt. It is operator-initiated
    and deliberately refuses unexpected branches, concurrent changes or remote drift.
    """
    key = str(issue["number"])
    item = state["issues"].get(key)
    if not item or item.get("status") != "BLOCKED":
        raise WorkerError("Only a previously blocked approved issue can be finalized")
    if "scripts/codex_check.sh failed:" not in item.get("reason", ""):
        raise WorkerError("Blocked task did not fail during known local validation")
    branch = branch_for(issue)
    if item.get("branch") != branch or item.get("pr"):
        raise WorkerError("Unexpected branch or existing PR; reconcile manually")
    worktree = Path(item["worktree"]).resolve()
    if not worktree.is_dir():
        raise WorkerError("Existing issue worktree is missing")
    registered = command(["git", "worktree", "list", "--porcelain"], cwd=repo).stdout
    paths = [line[9:].replace("\\", "/").casefold()
             for line in registered.splitlines() if line.startswith("worktree ")]
    if str(worktree).replace("\\", "/").casefold() not in paths:
        raise WorkerError("Issue worktree is not registered")
    actual = command(["git", "branch", "--show-current"], cwd=worktree).stdout.strip()
    if actual != branch:
        raise WorkerError("Issue worktree is on a different branch")
    local_sha = command(["git", "rev-parse", "HEAD"], cwd=worktree).stdout.strip()
    dev_sha = command(["git", "rev-parse", "origin/dev"], cwd=worktree).stdout.strip()
    if local_sha != dev_sha:
        raise WorkerError("Issue base differs from current dev; reconcile before finalization")
    remote = command(["git", "ls-remote", "--heads", "origin", branch], cwd=worktree).stdout
    if not remote.strip() or remote.split()[0] != local_sha:
        raise WorkerError("Remote issue branch changed or is missing")
    unstaged = command(["git", "diff", "--name-only"], cwd=worktree).stdout.strip()
    untracked = command(["git", "ls-files", "--others", "--exclude-standard"], cwd=worktree).stdout.strip()
    staged = command(["git", "diff", "--cached", "--name-only"], cwd=worktree).stdout.strip()
    if unstaged or untracked or not staged:
        raise WorkerError("Worktree is not an entirely staged checkpoint; manual reconciliation needed")
    check_open_overlap(repo, issue, branch)
    # Preserve existing attempts/usage. This is a test/commit operation, not a Codex retry.
    item.update(status="RUNNING", updated_at=utc())
    save_state(repo / ".runtime/codex-worker/state.json", state)
    try:
        validated_changes(worktree)
        local_check(worktree)
        item["pr"] = push_and_pr(repo, worktree, issue, branch)
        item.update(status="WAITING_CI", reason="", updated_at=utc())
    except (WorkerError, subprocess.TimeoutExpired) as exc:
        item.update(status="BLOCKED", reason=str(exc), updated_at=utc())
    return f"Issue #{key}: {item['status']} {item.get('reason','')} {item.get('pr','')}"



def process(repo: Path, state: dict, issues: list[dict], logdir: Path, execute: bool,
            timeout: int) -> str:
    by_id = {int(i["number"]): i for i in issues}
    # Interrupted work must never be restarted or overwritten automatically.
    for key, item in state["issues"].items():
        if item["status"] == "RUNNING":
            return f"Issue #{key}: INTERRUPTED; inspect worktree/branch manually before resuming"
    # Reconcile existing PRs before accepting new work.
    for key, item in sorted(state["issues"].items(), key=lambda x: int(x[0])):
        if item["status"] in ("WAITING_CI", "CI_FAILED"):
            if not execute:
                return f"DRY RUN: would check CI for issue #{key} ({item['status']})"
            update_ci(repo, item)
            if item["status"] == "CI_FAILED":
                if item["attempts"] >= MAX_ATTEMPTS_PER_ISSUE or int(key) not in by_id:
                    item.update(status="BLOCKED", reason="CI failed; retry limit reached or approval removed")
                else:
                    issue = by_id[int(key)]
                    worktree = Path(item["worktree"])
                    if not worktree.exists():
                        item.update(status="BLOCKED", reason="Worktree missing; manual reconciliation required")
                    else:
                        failed_log = latest_failed_log(repo, item["branch"])
                        item["attempts"] += 1
                        try:
                            codex_call(repo, worktree, build_prompt(issue, [], failed_log), state,
                                       logdir / f"issue-{key}-repair.log", timeout)
                            validated_changes(worktree)
                            local_check(worktree)
                            command(["git", "commit", "-m", f"Codex: repair CI for #{key}"], cwd=worktree)
                            command(["git", "push", "origin", item["branch"]], cwd=worktree)
                            item.update(status="WAITING_CI", updated_at=utc())
                        except WorkerError as exc:
                            item.update(status="BLOCKED", reason=str(exc), updated_at=utc())
            return f"Issue #{key}: {item['status']} {item.get('pr','')}"
    pending = [i for i in issues if str(i["number"]) not in state["issues"]]
    if not pending:
        return "No new approved issues. Idle; no Codex tokens used."
    issue = pending[0]
    branch = branch_for(issue)
    if not execute:
        return f"DRY RUN: would start approved issue #{issue['number']}: {issue['title']} on {branch}"
    if not budget_available(state):
        return "Daily Codex invocation cap reached; remaining idle."
    prs = check_open_overlap(repo, issue, branch)
    worktree = make_worktree(repo, issue, branch)
    item = state["issues"][str(issue["number"])] = {
        "status": "RUNNING", "branch": branch, "worktree": str(worktree),
        "attempts": 1, "updated_at": utc()}
    save_state(repo / ".runtime/codex-worker/state.json", state)
    try:
        codex_call(repo, worktree, build_prompt(issue, prs), state,
                   logdir / f"issue-{issue['number']}-codex.log", timeout)
        validated_changes(worktree)
        local_check(worktree)
        item["pr"] = push_and_pr(repo, worktree, issue, branch)
        item.update(status="WAITING_CI", updated_at=utc())
    except (WorkerError, subprocess.TimeoutExpired) as exc:
        item.update(status="BLOCKED", reason=str(exc), updated_at=utc())
    return f"Issue #{issue['number']}: {item['status']} {item.get('reason','')} {item.get('pr','')}"


def run(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    state_path = repo / ".runtime/codex-worker/state.json"
    logdir = state_path.parent / "logs"
    with exclusive_lock(state_path.parent / "worker.lock"):
        preflight(repo, args.execute)
        while True:
            state = load_state(state_path)
            issues = approved_issues(repo, args.issue)
            if args.resume_blocked or args.finalize_blocked:
                if len(issues) != 1:
                    raise WorkerError("Recovery requires exactly one currently approved issue")
                if args.finalize_blocked:
                    output = finalize_blocked(repo, state, issues[0])
                else:
                    output = resume_blocked(repo, state, issues[0], logdir, args.timeout)
            else:
                output = process(repo, state, issues, logdir, args.execute, args.timeout)
            print(f"[{utc()}] {output}", flush=True)
            if args.execute:
                save_state(state_path, state)
            if not args.loop:
                return 0
            time.sleep(max(args.poll_seconds, 300))


def print_report(repo: Path) -> None:
    state = load_state(repo / ".runtime/codex-worker/state.json")
    print("Content OS Codex Worker — local status")
    print(f"Codex invocations today: {state['usage'].get(today(), 0)}/{MAX_MODEL_CALLS_PER_DAY}")
    if not state["issues"]:
        print("No worker issues have run yet.")
        return
    for issue_no, item in sorted(state["issues"].items(), key=lambda pair: int(pair[0])):
        print(f"#{issue_no}: {item['status']} | PR: {item.get('pr', 'not created')} "
              f"| model runs: {item.get('attempts', 0)}")
        if item.get("reason"):
            print(f"  Blocker: {item['reason']}")
        print(f"  Logs: .runtime/codex-worker/logs/issue-{issue_no}-*.log")
        summaries = sorted((repo / ".runtime/codex-worker/logs").glob(
            f"issue-{issue_no}-*-summary.txt"))
        if summaries:
            text = summaries[-1].read_text(encoding="utf-8", errors="replace").strip()
            print("  Manual test notes / last Codex output: " + text[-1400:])
    print("Manual checks: inspect PR diff, local UI/API behavior as applicable, "
          "and Human Review/provider safety before merge.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--issue", type=int, help="Only an issue carrying codex-approved is eligible")
    parser.add_argument("--execute", action="store_true", help="Enable writes / Codex calls; default is read-only dry run")
    parser.add_argument("--report", action="store_true", help="Show local progress without network or model calls")
    parser.add_argument("--loop", action="store_true", help="Keep polling (minimum 300s) until stopped")
    parser.add_argument("--resume-blocked", action="store_true",
                        help="Explicitly retry an approved clean blocked worktree; no duplicate branch")
    parser.add_argument("--finalize-blocked", action="store_true",
                        help="Validate and PR existing staged changes after environment failure; no Codex")
    parser.add_argument("--poll-seconds", type=int, default=300)
    parser.add_argument("--timeout", type=int, default=2400, help="Per-Codex invocation seconds")
    args = parser.parse_args()
    if args.report:
        print_report(args.repo.resolve())
        return 0
    if args.loop and not args.execute:
        parser.error("--loop requires --execute; test one dry run first")
    if args.resume_blocked and args.finalize_blocked:
        parser.error("Choose one recovery mode")
    if (args.resume_blocked or args.finalize_blocked) and (
            not args.execute or not args.issue or args.loop):
        parser.error("Recovery requires --execute and --issue, without --loop")
    try:
        return run(args)
    except (WorkerError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
        print(f"Worker stopped safely: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
