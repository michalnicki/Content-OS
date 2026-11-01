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

## HTTP enforcement

All `/api/*` routes except `/api/health` require a valid configured tenant identity.

Tenant-owned identifiers are checked centrally after route resolution:
- profile_id
- post_id
- asset_id
- session_id
- slot_id
- option_id
- job_id
- recommendation_id
- publication attempt id

Child resources are scoped through their owning Profile -> Workspace relation.

Collection and operational endpoints that do not carry an owned ID are explicitly workspace-scoped:
- session listing;
- pipeline job claim;
- scheduler run-due;
- autonomy status/replenish/tick/intelligence refresh;
- System Health profile/pipeline counts;
- storage retention;
- master archive runs;
- mobile Review delivery;
- publication UNKNOWN listing.

Background scheduler/autonomy/archive workers remain intentionally global internal processes because they are server-owned and are not driven by a tenant request.

Global technical status endpoints may expose only installation/provider readiness, not another workspace's business objects. `/api/health` remains public so deployment health checks can function.
