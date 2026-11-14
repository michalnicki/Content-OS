# Local Codex Worker MVP (Windows) — developer tooling, not Content OS autonomy

**Status: gated pilot, OFF by default.** Implements approved [issue #181](https://github.com/michalnicki/Content-OS/issues/181). This is **OUTSIDE CURRENT MILESTONE** (operator Content Runs remain a separate product flow). The owner explicitly authorized this local tool. It is not a publishing agent.

## Zero paid API / prerequisites

- Windows 10/11, Python 3.12 (`py -3 --version`), Git and Git Bash; Content OS cloned at `E:\contentOS\Content-OS`.
- `codex` installed, `codex login status` says **Logged in using ChatGPT**. Default model is **GPT-5.6 Sol Medium**; if unavailable, do not silently upgrade.
- Free GitHub CLI (`winget install --id GitHub.cli -e`), then `gh auth login`; check `gh auth status`.
- No `OPENAI_API_KEY`, paid provider key, cloud GPU, Render worker or paid hosting required. Codex usage is still bounded by the user's existing ChatGPT plan limits. No automatic credit purchases.
- The worker requires an *explicitly approved* open GitHub **issue with `codex-approved` label**. Labels are an approval boundary, not a way for the worker to invent its own tasks. Do not label issue #181 to recursively implement itself.

## Start with a non-writing check

From normal PowerShell (not the interactive Codex prompt):

```powershell
cd E:\contentOS\Content-OS
py -3 scripts\codex_worker.py --report
py -3 scripts\codex_worker.py
```

Default mode validates git, GitHub CLI, Codex ChatGPT login and the approved task queue, then prints a **dry run**. It creates no branch, worktree or Codex session. When no issue has `codex-approved`, it correctly reports idle.

After an explicitly approved **small test issue** is labelled and reviewed, run **once**:

```powershell
py -3 scripts\codex_worker.py --issue 123 --execute
py -3 scripts\codex_worker.py --report
```

This creates a separate worktree next to the original repository (`E:\contentOS\Content-OS-codex-issue-123`), checks out `origin/dev`, creates and pushes a branch, calls Codex once, runs `scripts/codex_check.sh`, pushes a commit, opens a PR and records local state. **It never merges.** Never label a production-impacting issue without explicit approval and acceptance criteria.

Once the one-shot path and real Windows checks succeed, opt into continuous operation:

```powershell
py -3 scripts\codex_worker.py --execute --loop --poll-seconds 300
```

The loop checks GitHub every 5 minutes using ordinary CLI requests and spends **zero Codex tokens while idle**. When CI fails it attempts one bounded repair (max 2 total Codex runs per issue). It stops/blocks instead of endlessly retrying. When CI passes it leaves the PR for manual acceptance and can proceed to another *independent, approved* issue without merging the first. For unattended launch on Windows, configure Task Scheduler **only after** successful one-shot workstation acceptance, using the logged-in user account and its ChatGPT credential context. Configure no overlapping task instances.

## Recovering the first pilot after approval mismatch

If an approved issue was blocked with **"Codex made no file changes; no PR created"** because its body still said `Approval status: PENDING`, correct the issue body on GitHub first. The `codex-approved` label must remain present.

In the **original worker pilot directory** (not the issue worktree), after fetching the latest worker branch without resetting the stored state:

```powershell
cd E:\contentOS\Content-OS-worker-pilot
git fetch origin tooling/local-codex-worker-20261114
git merge --ff-only origin/tooling/local-codex-worker-20261114
py -3 scripts\codex_worker.py --issue 184 --execute --resume-blocked
py -3 scripts\codex_worker.py --report
```

`--resume-blocked` is a **manual one-time recovery only**, never part of the unattended loop. It requires a still-approved issue, the exact known no-change blocker, remaining attempt budget, the same registered clean worktree and unchanged expected branch. It neither deletes/recreates the worktree nor resets usage or attempts. An unexpected state or dirty worktree fails closed. Do not manually remove `.runtime/` to force a retry.

## Finalize an already generated checkpoint after missing local test dependencies

If a task is \`BLOCKED\` **after Codex successfully generated changes** and the blocker says \`scripts/codex_check.sh failed\`, do **not** call Codex again or reset \`.runtime\`. The worker now supports explicit test-only finalization, with no further model usage.

On Windows, \`node: command not found\` means the host Git Bash cannot find Node.js. Check \`node --version\` and \`where.exe node\` in PowerShell, and \`& "C:\Program Files\Git\bin\bash.exe" -lc 'command -v node; node --version'\`. If missing, install Node.js LTS via \`winget install OpenJS.NodeJS.LTS\`, restart PowerShell and verify both shells. Also check Python availability as required by the repository validation script. Never disable tests or remove test commands to bypass a dependency error.

After **checking CI on the worker PR**, update the worker pilot directory with a fast-forward (preserving \`.runtime\`). Then run:

\`\`\`powershell
cd E:\contentOS\Content-OS-worker-pilot
git fetch origin tooling/local-codex-worker-20261114
git merge --ff-only origin/tooling/local-codex-worker-20261114
py -3 scripts\codex_worker.py --issue 184 --execute --finalize-blocked
py -3 scripts\codex_worker.py --report
\`\`\`

\`--finalize-blocked\` refuses unexpected blockers, non-staged/dirty changes, PR/branch collisions, missing worktrees and stale \`dev\`. It re-runs normal validation and only then creates the commit and PR; no new \`codex exec\` occurs. An unexpected state is a manual reconciliation request, not a reason to delete folders or bypass gates.

## Safety and recovery

- A process lock prevents concurrent workers. A daily cap of **4** Codex invocations and **40 minutes per invocation** bounds consumption; these are local limits, **not a guarantee** of ChatGPT-plan usage availability.
- Worker state and logs live under ignored `.runtime/codex-worker/` and are not pushed. `--report` is available even when offline.
- `RUNNING` after interruption requires manual reconciliation; never silently rerun or delete a worktree. An existing remote branch/worktree also blocks duplicates.
- Local operator `dev`, media, Comfy workflows, shortcuts and `.env` are not staged. Codex gets an isolated worktree and a filtered environment that excludes API keys.
- GitHub `gh` authentication is used by the coordinator, **outside** Codex's limited environment. Keep GitHub tokens and ChatGPT login out of git history and worker logs.
- CI green means **ready for manual review**, not proof of real LM Studio/Comfy, rendered desktop/mobile UI, provider E2E, or permission to merge/release.
- Inspect `git status`, branch, PR, log and relevant manual tests before accepting. If daily limit, sandbox, auth, `gh`, tests or network fail, the worker stops or marks the issue blocked.

## Manual pilot acceptance (must happen before background launch)

1. Dry run reports the right repo and an approved issue without invoking Codex.
2. Only a **separate** worktree receives changes; original `dev` and untracked operator files are untouched.
3. PR receives one coherent checkpoint, targeted tests pass, and CI results are recognized.
4. Red CI produces bounded diagnosis, not repeated CI-driven random changes; interrupted state is preserved.
5. `--report` lists PRs, blockers, invocation counts and manually testable follow-up.
6. Validate Windows sandbox, Git Bash/Python resolution, task scheduler account and re-login after reboot. Enable `--loop` only when these checks pass.
