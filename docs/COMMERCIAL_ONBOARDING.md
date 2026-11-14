# Commercial onboarding v2

The customer-facing setup flow is now the intended entry point for every normal
Content OS profile. Manual token / account ID entry is a developer fallback, not
the product UX.

## Customer flow

1. Select or create a Workspace.
2. Create a Profile or choose an existing one.
3. Configure Brand Kit:
   - category;
   - website/tagline;
   - primary / secondary / accent colors;
   - heading/body fonts;
   - tone of voice;
   - logo reference.
   When no brand exists, Content OS can propose a starter system that the user
   may edit before saving.
4. Select capabilities in business language.
5. Connect providers through OAuth.
6. After authorization, list the resources available to that user and select
   the concrete destination, for example a Facebook Page.
7. Finish with a readiness summary and enter the dashboard.

The top bar exposes **+ Nowy profil**, so onboarding is not restricted to first
run.

## Facebook / Meta

When server-side `META_APP_ID` and `META_APP_SECRET` are configured,
`facebook` uses the real Meta adapter rather than the CI/demo provider.

The user flow is:

Content OS -> Meta OAuth -> Content OS callback -> list Facebook Pages ->
select Page -> save ProviderConnection.

The browser never receives or stores Meta bearer tokens. A local installation
stores provider credentials under the ignored `secrets/` boundary and
persists only an opaque `token_reference` in the database. Cloud deployment
must replace that local secret file with an encrypted managed secret store.

The selected Facebook Page becomes the runtime account used by the existing
publishing and analytics services. Legacy `accounts.json`, `META_ACCESS_TOKEN`
and manual Page IDs remain compatibility/developer fallbacks only.

## Provider resource contract

Provider adapters may expose selectable resources after OAuth. The same UI and
backend contract is intended for:
- Facebook Pages;
- Instagram professional accounts;
- ad accounts;
- Google Drive / folders or other Google resources where selection is useful;
- TikTok accounts;
- future providers.

This avoids provider-specific ID fields in customer settings.

## Preview / CI

When real provider credentials are absent and
`CONTENT_OS_FAKE_PROVIDER_ENABLED=true`, CI/demo uses deterministic fake
resources. Tests cover profile creation, Brand Kit save, OAuth, resource
discovery and explicit resource selection.

## Security boundary

Workspace/profile ownership remains enforced by TenantContext.
OAuth state is actor/workspace/profile bound and one-time.
Provider tokens are never serialized to browser responses.
Resource selection is audited.

## Remaining provider rollout

Facebook is the first real adapter. Instagram, Google and TikTok should follow
the same server-owned OAuth + resource-picker pattern. Customer-facing setup
must not regress to manual token or account-ID entry.
