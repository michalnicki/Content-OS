# Content OS — Codex workflow

Updated: 2026-10-31

## Branches

- `main`: stable, locally tested release.
- `dev`: integration branch used by Codex Cloud.
- `feature/*`: one substantial task per branch, created from `dev`.

Do not use `main` as a scratch branch.

## Cloud environment setup

Create the Codex Cloud environment from desktop or web and connect the private GitHub repository:

`michalnicki/Content-OS`

Use `dev` as the default development branch.

Recommended setup command:

```bash
bash scripts/codex_setup.sh
```

The repository also includes `.devcontainer/devcontainer.json` with port 8000 forwarded for preview-capable environments.

Do not put local production credentials into the cloud environment unless a task explicitly needs them.

Cloud defaults should keep these disabled:
- CONTENT_OS_AUTONOMY_ENABLED=false
- CONTENT_OS_AUTOPUBLISH_ENABLED=false
- CONTENT_OS_BACKGROUND_INDEX_ENABLED=false
- CONTENT_OS_MASTER_ARCHIVE_ENABLED=false
- Ads external writes=false

## Starting preview

```bash
bash scripts/codex_preview.sh
```

The app binds to `0.0.0.0:8000` for cloud preview.

Preview is deliberately allowed to run with:
- SQLite preview database,
- empty/mock integrations,
- no RTX,
- no ComfyUI,
- no LM Studio,
- no private archive.

This environment is for UI, API and business-logic validation. Local Windows remains the GPU production environment.

## Pre-launch freshness gate

Before launching a substantial Codex task, re-check repository truth at that moment.

Required preflight:
- current `dev` head;
- recent merged/open PRs touching the same domain;
- recent commits from collaborators;
- overlap between those changes and the prepared Codex prompt.

A prompt prepared earlier is not automatically safe to launch later.

If overlapping work landed meanwhile, revise the prompt first. Never spend Codex budget reimplementing a checkpoint already merged by another collaborator.

## Remote branch visibility before implementation

For substantial work, create and push the feature branch before meaningful implementation begins.

The remote branch is a coordination signal for other collaborators and agents. A local/cloud-only branch is invisible and may cause duplicate work.

Before starting a new checkpoint in a shared area, confirm that no newer branch/PR has claimed overlapping scope.

## Durable checkpoint workflow

Codex Cloud usage limits can terminate a session before the overall task is complete. A local commit inside the cloud workspace is not considered a durable project checkpoint until it has been pushed to GitHub.

For every substantial checkpoint:
1. implement only that checkpoint;
2. run its targeted checks;
3. commit it;
4. push the branch immediately;
5. confirm the remote branch contains the commit;
6. continue to the next checkpoint.

For multi-screen or multi-slice waves, repeat this cycle after **every** screen/slice. Do not defer the first push until final validation.

If the session is interrupted by usage limits, the first action after resuming is recovery:
- inspect current branch, `git status`, local commits and diff;
- preserve existing work;
- push completed commits;
- WIP-commit interrupted coherent work if needed;
- then resume implementation.

## Specialized Codex agents

Open a trusted checkout in a Codex client that supports project agents. Start a new session after changing [.codex/config.toml](../.codex/config.toml) or the [role files](../.codex/agents/). The primary Codex agent acts as Orchestrator. It owns the freshness gate, scope, delegation, acceptance, and GitHub handoff.

| Role | Delegate when you need |
| --- | --- |
| `product_critic` (Product Critic) | Milestone fit, operator value, and acceptance criteria |
| `architect` (Architect) | Canonical ownership, compatibility, and a change plan |
| `security_reviewer` (Security Reviewer) | Independent review of trust boundaries and side effects |
| `builder` (Builder) | An approved implementation with explicit writable paths |
| `qa_reviewer` (QA Reviewer) | Independent acceptance and regression review against a fixed diff |
| `integration_researcher` (Integration Researcher) | Evidence on existing and external options, including adoption costs |

Example prompt: `Delegate to architect to map the existing contract. After implementation, delegate to qa_reviewer to independently review the diff against the acceptance criteria without editing files.`

Give each agent the base SHA, scope, relevant contracts, and a short expected output. Assign a single writer for each path. Give reviewers the exact diff, base/head SHAs where available, and acceptance criteria. Start review in a separate agent that did not implement the change and share the Builder's conclusions after the independent findings. The Orchestrator resolves findings and checks the resulting diff before checkpointing.

### Decide before implementing

- **BUILD** when the approved need requires first-party behavior and an existing canonical owner can be extended safely.
- **INTEGRATE** when an existing service or library meets the acceptance criteria through a supported interface. Verify license, data access, write permissions, total cost, and an exit path.
- **PROTOTYPE** when a specific uncertainty prevents a decision. Set a time or usage budget, a success criterion, and a disposal plan. Use isolated fixtures and keep the prototype off production paths.
- **REJECT** when the work duplicates a capability, lacks milestone or user authorization, violates an invariant, or has no viable cost or risk profile. Record the decisive evidence and what would change the decision.

For a substantial decision, record the chosen option, evidence, affected contracts, and validation in the handoff or PR. Check existing callers, API and data compatibility, tenancy, Human Review and provider-write boundaries, and canonical pipeline ownership as applicable. Use [AGENTS.md](../AGENTS.md) and the relevant canonical contract. Pause for explicit approval if the work requires changing a protected contract.

### Cost and enforcement

| Control | Where it is enforced |
| --- | --- |
| GPT-5.6 Sol Medium and up to three concurrently open subagent threads per session | Project defaults and thread cap loaded by supporting Codex clients. The primary thread is excluded. Session or managed settings can affect the effective configuration. |
| Assign only roles that answer distinct questions, reuse evidence, keep prompts and reports bounded, avoid nested delegation, and release finished threads | Instructions for the Orchestrator and subagents. |
| Escalate model or reasoning changes and paid tools or integrations to the user with the reason and expected cost. Stop delegation at the agreed time or usage budget. | Instructions for the Orchestrator. The thread cap limits concurrency. A monetary or token budget requires a separate platform control. |
| Review and research roles refrain from edits, external writes, and tool escalation. The Builder stays within assigned paths. | Instructions to AI. Role files confer no separate credentials or filesystem permissions. |
| Local filesystem and process restrictions, network restrictions, and approval policy | The effective session sandbox and approval settings. For a worktree audit, start a read-only sandbox session and check separately which external tools and credentials the session exposes. |
| Contract behavior and remote writes | Existing tests cover the assertions they exercise. GitHub enforces repository permissions and any configured branch protections or required checks. Role output is advisory and carries no GitHub approval. |

## Required checks

Before finishing any task:

```bash
bash scripts/codex_check.sh
```

For UI work also run:

```bash
python scripts/ui_smoke.py
```

The browser smoke test verifies:
- desktop shell width,
- mobile/desktop navigation separation,
- startup JavaScript errors,
- theme controls,
- Library rendering width,
- Analytics mobile navigation,
- real Chromium rendering.

It writes screenshots to:
- `artifacts/ui-desktop.png`
- `artifacts/ui-mobile.png`

CI uploads these screenshots as the `content-os-ui-smoke` artifact.

## UI task definition of done

UI work is not done because CSS parses or screenshots were imagined from source.

Codex must:
1. Start preview.
2. Open the real app in Chromium.
3. Check desktop.
4. Check mobile.
5. Inspect browser console.
6. Run browser smoke.
7. Report what was visually verified.
8. Leave screenshots/artifacts available for review.

## Local-only boundary

The following cannot be declared proven from Codex Cloud alone:
- RTX 5080 performance,
- ComfyUI generation,
- MASTER FACE identity calibration,
- LM Studio VRAM handoff,
- real local media throughput,
- real Meta/TikTok publication,
- real Ads spend/write connectors.

Codex may implement up to those boundaries and must state exactly what requires local validation.

## Phone workflow

Once the Codex Cloud environment is created and published on desktop/web:
- start or continue cloud coding tasks from ChatGPT mobile,
- inspect diffs, results and screenshots,
- give follow-up instructions while the PC is off,
- use preview/forwarded port support when exposed by the environment.

For a persistent public/interactively clickable Content OS preview independent of the Codex task lifetime, add a separate preview deployment later. Do not expose the local production instance directly to the public internet.

## Merge policy

Feature branch -> dev:
- automated tests green,
- UI smoke green when relevant,
- visual review complete.

Dev -> main:
- CI green,
- no unresolved publication/Ads safety blockers,
- local Windows validation for features touching local services,
- explicit release decision.
