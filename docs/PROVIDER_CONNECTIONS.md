# Provider connections (C2)

`ProviderConnection` is the tenant-owned record for an external account. Every
connection carries both `workspace_id` and `profile_id`; service queries always
use the server-resolved `TenantContext` and verify that the profile belongs to
the same workspace. Client-supplied `X-Workspace-ID` still passes through C1
membership validation.

## Domain contract

Capabilities are `analytics`, `publish`, `ads_read`, and `ads_write`. Normalized
statuses are `disconnected`, `connecting`, `connected`, `error`, and
`reauth_required`.

The adapter boundary in `app/providers/base.py` separates:

- authorization URL creation;
- callback validation and external account identity;
- granted capabilities;
- token lifecycle metadata;
- disconnect/revoke;
- health normalization.

The fake adapter implements the same contract without network access or
credentials. It is available only when `CONTENT_OS_FAKE_PROVIDER_ENABLED=true`
or isolated preview fixtures are enabled. CI and Render preview set this flag;
normal production configuration does not.

## OAuth state protection

Connect/reconnect creates a cryptographically random, ten-minute state value.
Only its SHA-256 digest is persisted. The saved OAuth session binds the state to
the actor, workspace, profile, provider, connection, and requested
capabilities. Callback processing resolves the current tenant on the server,
checks all bindings, and atomically changes the session from `pending` to
`used`. Invalid, expired, replayed, or tenant-mismatched state is rejected.
Optional workspace/profile values in a callback are assertions only and can
never replace the saved session ownership.

## Server and browser boundaries

The database stores external account metadata and token lifecycle timestamps.
`token_reference` is an opaque server-side secret-store locator; a real adapter
must put credential material in an encrypted secret store and persist only its
reference. The explicit browser serializer never returns that reference,
token type, access/refresh tokens, client secrets, or application credentials.

Browser-safe APIs:

- `GET /api/provider-connections`
- `GET /api/provider-connections/{connection_id}`
- `GET /api/provider-connections/capabilities?profile_id=...`
- `POST /api/provider-connections/connect`
- `POST /api/provider-connections/{connection_id}/disconnect`
- `POST /api/provider-connections/{connection_id}/reconnect`
- `GET /api/provider-oauth/{provider}/authorize`
- `GET /api/provider-oauth/{provider}/callback`

The fake authorization endpoint supports deterministic `success`, `error`,
`reauth_required`, and `invalid_code` outcomes. System displays only account
label, status, health/error text, and granted capabilities.

## Deferred work

C3 owns the onboarding/connect UI and customer-facing recovery flow. C4 owns a
real Meta adapter, capability-to-permission mapping, token exchange/refresh,
App Review, and external end-to-end validation. C2 does not implement Meta
OAuth, publishing, Ads writes, or any third-party user-auth provider.
