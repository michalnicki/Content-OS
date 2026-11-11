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
