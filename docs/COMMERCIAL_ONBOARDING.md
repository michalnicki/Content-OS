# Commercial onboarding (C3)

The first-run customer flow is a focused overlay opened automatically when the
active workspace has no profiles, through `#onboarding`, or from System →
Connections → **Skonfiguruj konta**. It uses C1 tenant context and C2
ProviderConnection APIs; it does not create a parallel connection store.

## Customer flow

1. Select an existing workspace or create one. Creation assigns the resolved
   actor as `owner`; it never trusts a browser-supplied actor or workspace ID.
2. Select a profile or create one with type `creator`, `brand`, `personal`, or
   `agency-client`. The server generates the profile ID and assigns the active
   workspace.
3. Choose business-language permissions:
   - **Analizuj wyniki** → `analytics`
   - **Publikuj treści** → `publish`
   - **Odczytuj wyniki reklam** → `ads_read`
   - **Zarządzaj reklamami** → `ads_write`
4. Connect Instagram, Facebook and Ads independently.
5. Read the readiness summary and enter the dashboard.

Instagram and Facebook use only the relevant organic capabilities; Ads uses
only advertising capabilities. Reconnect forwards that selected subset
explicitly to C2, so recovery cannot silently widen permissions.

## Connection boundary

The persisted connection keys are separate: `instagram`, `facebook`, and
`ads`. They are deliberately not collapsed into `meta`; C4 can give each key
its own real adapter and lifecycle. In CI and Render preview they are backed by
the credential-free C2 fake adapter. This is a simulator, not a claim of real
Meta OAuth, publishing, or Ads access.

The UI exposes status and a plain-language recovery action for disconnected,
error, and reauthorization-required accounts. It never renders application IDs,
application secrets, OAuth scopes, token references, or credential material.

## Tenant isolation

Workspace creation is attributed to the resolved actor and gives that actor an
owner membership. Profile creation is delegated to C1's scoped service. All
connection reads and mutations keep C2's current-tenant and membership guards;
the browser can select only a workspace where its actor is an active member.

## Deferred to C4

C4 replaces the fake adapters with real provider-specific Meta integrations,
permission mapping, token exchange/refresh/revocation, Advanced Access/App
Review evidence, and external account validation. Ads writes remain disabled.
