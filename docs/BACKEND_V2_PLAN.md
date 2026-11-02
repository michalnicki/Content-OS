# Content OS — Backend V2 implementation plan

Updated: 2026-11-02
Status: active development plan

## Goal

Build the backend contract required by the Product V2 UI and commercial SaaS direction before rebuilding the interface.

The current working pipelines, Review flow, Calendar, Library, Analytics and Ads foundation must remain compatible while the new domain layer is introduced incrementally.

The first implementation wave is cloud-safe and must not require:
- Meta credentials,
- Google credentials,
- ComfyUI,
- LM Studio,
- RTX 5080,
- local media archive.

## Product surfaces this backend must support

- Command Center
- Campaigns
- Review
- Calendar
- Library / Media Intelligence
- Analytics / Revenue
- Ads
- Creative Studio
- Video Studio
- System / Integrations / Health

## Backend V2 domain direction

Workspace
-> Profiles
-> Campaigns
-> Editorial / Production / Review / Publishing / Analytics

Workspace
-> ProviderConnections
-> external social/media/ad accounts

Campaign
-> Strategy
-> Editorial slots
-> Content / production sessions
-> Posts / publication variants
-> Ads
-> Results / business events

Existing objects should be linked into this hierarchy instead of replaced wholesale.

---

# Wave 1 — commercial + campaign foundation

This is the first Codex task.

## 1. Workspace / tenant foundation

Add durable workspace domain objects suitable for future multi-tenant operation.

Minimum:
- Workspace
- WorkspaceMember

Requirements:
- every Profile belongs to one Workspace;
- existing databases are migrated into one default workspace;
- existing profile APIs continue to work;
- workspace ownership is persisted in the database;
- do not implement a custom password/auth system in this wave;
- structure WorkspaceMember so a future authenticated user subject can be attached without schema replacement;
- workspace-scoped service/query helpers must exist so future APIs do not rely on globally querying all data.

Suggested member roles:
- OWNER
- ADMIN
- EDITOR
- REVIEWER
- VIEWER

No permission enforcement is required until an authenticated actor exists, but the domain model must be ready for it.

## 2. Campaign domain

Add Campaign as the central business/workflow container.

Campaign should support at least:
- workspace_id
- profile_id
- name
- description / brief
- objective
- status
- start_at / end_at
- operator timezone
- audience timezone
- target platforms
- content / campaign type
- optional KPI targets
- created_at / updated_at

Suggested statuses:
- DRAFT
- PLANNED
- ACTIVE
- PAUSED
- COMPLETED
- ARCHIVED

Do not create a second parallel content pipeline.

Instead:
- make existing EditorialSlot / Post / ContentSession / relevant Ads objects campaign-aware with nullable campaign_id where appropriate;
- existing rows remain valid with campaign_id = null;
- future campaign creation can progressively attach new work to a Campaign.

## 3. ProviderConnection abstraction

Create a provider-neutral integration record.

It must NOT contain raw App Secrets in normal database columns.

Minimum fields:
- workspace_id
- optional profile_id
- provider
- connection_type
- status
- external_account_id
- external_account_name
- capabilities
- granted_scopes
- token_reference / secret_reference placeholder
- expires_at
- last_verified_at
- last_error
- metadata
- created_at / updated_at

Suggested providers:
- META
- INSTAGRAM
- FACEBOOK
- GOOGLE_DRIVE
- TIKTOK
- GOOGLE_ADS
- OTHER

Suggested statuses:
- DISCONNECTED
- CONNECTING
- CONNECTED
- DEGRADED
- EXPIRED
- ERROR

Required behavior:
- API can create/update fake/mock connections for preview/tests;
- health/readiness can distinguish configured vs connected vs degraded;
- no real OAuth implementation in Wave 1.

## 4. Command Center aggregation service

Add a read-only backend contract that can power the future V2 Command Center.

Example endpoint:
GET /api/workspaces/{workspace_id}/command-center

It should return normalized sections based on real DB state:
- workspace/profile identity;
- active campaigns;
- items waiting for Review;
- scheduled/calendar coverage;
- active/failed pipeline jobs;
- autonomy state;
- provider connection health;
- Ads recommendations / relevant paid warnings;
- latest analytics/business summary where data exists;
- explicit readiness/blockers.

Do not fabricate data.

Empty systems should return useful empty/readiness states rather than fake metrics.

## 5. Campaign API

Minimum cloud-testable API:
- create campaign
- list campaigns by workspace/profile
- get campaign detail
- update campaign metadata/status
- archive campaign
- campaign summary endpoint that counts/aggregates linked existing objects

Do not implement campaign deletion if it risks orphaning data. Prefer ARCHIVED.

## 6. Migration / compatibility

Required:
- migration or startup migration compatible with the current SQLite workflow;
- create one default workspace for existing installations;
- attach all existing Profiles to it;
- no destructive rewrite of existing content rows;
- preserve current API behavior where feasible;
- all new foreign keys nullable when required for backward compatibility.

## 7. Tests

Add tests for:
- default workspace migration/seeding;
- profile -> workspace ownership;
- campaign CRUD/status;
- campaign summary from linked objects;
- ProviderConnection state/readiness;
- workspace isolation at service/query level;
- Command Center aggregation;
- old APIs still returning existing profiles/content.

Run:
- bash scripts/codex_check.sh
- targeted pytest/unittest suite
- API smoke

No visual UI work is required in Wave 1.

---

# Wave 2 — commercial connection framework

After Wave 1:
- authenticated actor integration;
- workspace role enforcement;
- OAuth state/PKCE/callback framework;
- provider adapter interface;
- secure secret/token storage;
- reconnect/revocation flow;
- connection wizard API;
- fake provider used in CI;
- Meta implementation only after credentials/review work is available.

---

# Wave 3 — Campaign intelligence contract

Backend needed for Campaigns workspace UI:
- CampaignStrategy
- campaign research evidence/provenance
- campaign objectives/KPI targets
- campaign content portfolio
- experiment definitions
- campaign production coverage
- campaign result aggregation
- strategy change history / rationale

Reuse current ResearchSignal, Strategy, EditorialSlot and analytics infrastructure where possible.

---

# Wave 4 — Creative / production control plane

Unify current production state behind stable contracts:
- production brief
- ContentSession / PipelineJob orchestration
- creative variants
- QA results
- Review options
- generation/readiness blockers
- worker capability model

Do not redesign the fixed ComfyUI workflow rule.

Cloud can implement orchestration/contracts.
Real Comfy/RTX validation remains local.

---

# Wave 5 — Analytics / Ads / business unification

Expose campaign/profile/workspace-level normalized reporting:
- organic performance
- paid performance
- revenue/business events
- conversion funnel
- campaign KPIs
- strategy learning evidence
- attributed result confidence

No invented attribution.

---

# Wave 6 — UI V2

Only after the backend contracts above are stable:
1. Command Center
2. Campaigns
3. Review
4. Calendar
5. Library
6. Analytics
7. Ads
8. Creative Studio
9. Video Studio
10. System

UI should consume backend contracts instead of reconstructing domain logic in browser JavaScript.

## Binding constraints

- Keep external publishing OFF by default.
- Keep Ads writes OFF by default.
- Do not require customer-created Meta developer apps in the commercial design.
- Do not add real provider secrets to preview/CI.
- Do not fake external account state.
- Do not replace existing working pipelines merely to make the schema look cleaner.
- Prefer additive migrations and compatibility layers.
- Local GPU features remain separate from cloud-safe development.
