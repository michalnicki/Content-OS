# Phone-accessible Content OS preview

The repository includes `render.yaml` for a safe preview service built from `dev`.

The preview is intentionally not production:
- separate ephemeral SQLite database,
- autonomy off,
- autopublish off,
- background indexing off,
- master archive off,
- no production social credentials,
- no ComfyUI / LM Studio / RTX dependency.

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
