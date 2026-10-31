# Phone-accessible Content OS preview

The repository includes `render.yaml` for a safe preview service built from `dev`.

The preview is intentionally not production:
- separate SQLite database,
- autonomy off,
- autopublish off,
- background indexing off,
- master archive off,
- no production social credentials,
- no ComfyUI / LM Studio / RTX dependency,
- deterministic repository-safe demo fixtures enabled only through `CONTENT_OS_DEMO_FIXTURES_ENABLED=true`.

## Demo fixture behavior

Render creates a clearly labelled **Demo · Studio North** profile (`preview_demo`) only when the preview-fixture gate is enabled; it never reuses or changes a real profile. Its bundled original fixture images and all related Review, Calendar, Analytics and Ads rows are marked as `preview_fixture` / `DEMO_FIXTURE:`; they never require Drive, Meta or local media.

To reset just that fixture namespace locally or in a preview shell:

```bash
CONTENT_OS_DEMO_FIXTURES_ENABLED=true python scripts/reseed_preview.py
```

The command deletes and recreates only the preview fixture records. It does not delete ordinary profiles, media or posts. Normal application starts do not create fixtures unless the dedicated environment flag is explicitly enabled.

## One-time activation

1. Sign in to Render.
2. Create a new Blueprint.
3. Connect GitHub and authorize access to the private repository `michalnicki/Content-OS`.
4. Select the repository. Render detects `render.yaml`.
5. Create the Blueprint.

The web service deploys from `dev` and receives an `onrender.com` URL that can be opened from a phone.

Do not add production secrets to this preview unless a specific test requires them.

## Expected workflow

Codex feature branch
-> PR / merge to dev
-> CI with browser smoke
-> dev preview auto-deploy
-> open preview URL on phone
-> visual approval
-> local-only testing if needed
-> release decision for main

## Limitations

The preview cannot prove:
- GPU generation,
- local ComfyUI,
- local media performance,
- production publishing,
- production Ads writes.

It is meant for:
- UI,
- navigation,
- responsive behavior,
- Review states,
- Calendar interaction,
- Library UX,
- Analytics,
- Ads control plane,
- API/business logic that does not require local private services.
