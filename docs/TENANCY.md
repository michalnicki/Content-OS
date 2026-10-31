# Workspace tenancy (C1)

Content OS now has a deterministic tenant boundary without an external authentication provider.

- Existing installations are migrated in place to `default_workspace`; existing rows are never deleted or reset.
- `default_user` is the local/CI owner identity.
- Render preview uses `preview_user` and `preview_workspace`; only `preview_demo` is assigned there.
- The fake actor and workspace come from server-controlled environment variables. An optional `X-Workspace-ID` request header is accepted only after active membership validation; it cannot grant access by itself.
- Profile reads and mutations use `app.services.workspace_scope`, which always filters by the resolved workspace.
- Owner, admin and member can mutate profiles. Reviewer is read-only. Owner/admin can manage membership.
- New important mutations write `AuditEvent` rows with both actor and workspace attribution.

External auth providers, login UI, invitations, billing and Meta OAuth remain outside C1.
