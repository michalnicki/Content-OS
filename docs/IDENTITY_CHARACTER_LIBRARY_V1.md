# E2 — Identity Foundation / Character Library v1

Active milestone: Rolling Autonomy / Content Orchestration. Built after Production Artifacts
Slice E, from dev `17ab1a1d63a4a26461726dfd81296b3a363bd8f4`.

`Workspace → IdentityProfile → references / declarative configuration → ProductionArtifact / Content Run`

E3 follow-up: `IDENTITY_STILL_GENERATION_V1.md` adds controlled fixed-Comfy execution from approved photo briefs/shot lists and explicit image-readiness checks. The E2 baseline below remains the domain contract; real identity similarity is not validated.

This E2 slice is the durable domain and operator selection boundary. It executes no identity renderer,
image/video generator, LoRA training/download, TTS, voice cloning or cloud avatar provider.
The existing fixed ComfyUI workflow and stateless generation contract are unchanged.

## Schema and ownership

Additive migration **12** creates:

- `identity_profiles`: workspace-local unique slug, stable ID, name/description, identity type,
  REAL/SYNTHETIC classification, active flag, first-class visual/voice authorization and
  commercial-use states, language, personality/appearance guidance, notes/provenance,
  structured generation configuration, revision and timestamps;
- `identity_references`: existing Asset ID, role and priority; unique identity/Asset/role;
- `identity_availability`: explicit allowed Profiles; isolated by default;
- `profile_identity_defaults`: an optional default per existing Profile;
- `identity_revisions`: immutable definition snapshots with actor and timestamp.

Two nullable fields on ProductionArtifact link its canonical IdentityProfile and selected
revision. The frozen definition also lives in production_spec. No existing JSON is rewritten,
no legacy identity_ref is auto-mapped, and no existing production/content/publication row is
replaced. There is no new campaign, project or avatar orchestration hierarchy.

Identity types OWNER, EMPLOYEE, LICENSED_TALENT, FICTIONAL_AI, VIRTUAL_CREATOR and BRAND_MASCOT
are descriptive labels. They grant no permissions.

## Consent and production selection

Visual and voice authorization independently use NOT_REQUIRED / PENDING / AUTHORIZED / REVOKED.
REAL identities cannot use NOT_REQUIRED for either dimension. A real identity requires
AUTHORIZED visual consent for production selection; unused voice consent may remain PENDING.
SYNTHETIC identities may explicitly use NOT_REQUIRED. Any REVOKED dimension or a disabled
identity blocks new production selection. Commercial-use state is PENDING / ALLOWED /
PROHIBITED; production selection requires ALLOWED. These are operator declarations, not a
legal-document repository or proof of a provider/model's license.

Selection additionally requires same Workspace and explicit availability for the target
Profile. Asset possession, identity type, shared Workspace, model paths and legacy JSON never
grant authorization. A future real-voice executor must separately require voice AUTHORIZED;
this slice does not implement voice execution.

Read/detail/history remains available after disable/revocation. New artifact selection,
production transitions, handoff, pending artifact-run output creation and queued final-media
QA check current eligibility. A new Review approval checks identity authorization and current
QA receipts. Replaying an already materialized Post retains the existing Slice D receipt;
E2 does not rewrite/cancel existing Posts or provider objects.

## Reference pack and configuration

References point to original Library Assets, never copied files. FACE, BODY, FULL_BODY,
STYLE, OUTFIT and MASTER_IDENTITY require image Assets; REFERENCE also accepts video. Audio
import/preview is not a proven Library path, so audio reference attachment is not introduced;
VOICE metadata may describe an external voice reference for future execution.

Reference Assets must be in the same Workspace. Linking from another profile is an explicit
operator action; using the identity on a different profile still requires its separate allow
relationship. Repeated identical association is a no-op, priority changes create a revision,
and removing an association leaves the Asset and its provenance intact. Portrait selection
prefers MASTER_IDENTITY, FACE, FULL_BODY, then REFERENCE images with priority ordering.

`generation_config.image` and `.video` accept adapter_id, version, provider_type, base_model,
trigger_token, workflow_key, model_reference and strength. `.voice` accepts voice_reference,
provider_type, version and languages. Unknown configuration keys, including credential fields,
are rejected. Provider credentials remain outside IdentityProfile. Paths/IDs are optional
implementation metadata, never canonical character identity.

Readiness reports references and image/video/voice as CONFIGURED or NOT_CONFIGURED, production
selection blockers, and validation **NOT_VALIDATED**. Configuration does not prove installed
models, valid rights, identity similarity, working providers or successful GPU execution.

## Character Library and defaults

In the existing Production view, **Postacie / Avatary** opens Character Library. Cards show
portrait, name/type, REAL/SYNTHETIC, active/disabled state, visual/voice consent, commercial-use
state, capabilities, allowed Profiles and blockers. The editor supports guidance, consent,
enable/disable, structured configuration, reference roles/priority and explicit profile access.
It uses the existing Library source/preview APIs; no new media store or SPA is introduced.

Creating a character can explicitly allow the current Profile. Additional Profiles require
explicit allow actions. Setting a default requires current eligibility and availability.
Removing availability clears a matching default; disabling/revoking leaves the default
readable but makes new default-based production fail until corrected or explicitly bypassed
with NONE. No default means no automatic character.

The Production intake and DRAFT artifact editor expose:

- PROFILE_DEFAULT: resolve the Profile default for **new** work;
- EXPLICIT: select a canonical IdentityProfile ID, overriding the default;
- NONE: explicitly no identity;
- AUTO: reserved and rejected, not implemented or planner-selected.

Draft editing can retain its frozen selection without rebinding to today's default/version.
Changing selection is explicit. Deriving a new artifact retains the parent's identity ID
unless explicitly changed; the new child captures the currently selectable definition.

## Artifact and Content Run contract

Example artifact request:

```json
{"profile_id":"profile-id","artifact_key":"reel-script-december","artifact_type":"SCRIPT","title":"December Reel","payload":{"text":"Show preparation and serve the dish."},"production_spec":{"identity_profile_id":42,"identity_mode":"EXPLICIT"}}
```

The server validates selection, replaces any client-supplied snapshot/revision with its own,
and exposes `identity_profile_id`, `identity_revision` and useful frozen/current identity
summary in artifact serialization. Legacy identity_ref JSON remains visible as unresolved
history, never an authorization substitute. Artifacts without identity continue normally.

Example production-artifact Content Run:

```json
{"target_profile_ids":["profile-id"],"brief":"Prepare 5 Reel scripts for next month using Kasia","target_count":5,"output_type":"SCRIPT","request_key":"kasia-december-scripts","production_spec":{"identity_profile_id":42}}
```

The existing ContentSession context stores the raw selection request and a separate resolved
frozen binding. The existing worker supplies identity name/guidance/language to script/brief
planning and records that same binding in every output. Later default or definition changes
do not change a replay or mix revisions inside one run. Reusing a request_key with a different
identity/mode conflicts. Current revocation/availability still blocks missing work; completed
outputs are reused and remain readable. Old runs without a frozen binding do not suddenly
inherit a newly configured default.

SOCIAL_POST_CANDIDATE keeps its existing behavior and does not apply defaults or perform
canonical identity-controlled generation. Explicit canonical selection is accepted only for
artifact outputs in E2. Generated scripts remain non-Post artifacts. Final media continues
through existing QA/Copy/Review and subsequent approval, with no provider execution added.

## Versioning, provenance and QA boundary

Every meaningful definition/reference/availability change increments a compare-and-set
revision and snapshots the accepted definition. Equal edit/attach/allow replays do not add
versions; stale different edits return 409. Stable create slugs return the existing identity
and never overwrite later edits. Relationships and snapshots survive restart.

Artifacts retain their selected identity revision, guidance, configuration and reference
Asset hashes even after the current identity changes. Original Asset provenance is unchanged.
The standard **future** generated-Asset shape at `Asset.tags.generation.identity` is produced
by `identities.asset_provenance`: identity ID/revision, capability, adapter/model version,
reference Asset IDs/hashes, frozen definition hash and NOT_VALIDATED. This slice does not
write generated media or retrofit old Assets with invented identity provenance.

QA receipt keys now include canonical frozen selection, current identity revision/configuration,
reference-pack hashes, generation metadata/model/workflow and source/context. Relevant changes
invalidate cached receipts. Legacy content without canonical identity retains its receipt-key
behavior. Existing global CONTENT_OS_IDENTITY_REFERENCE_IMAGE is a legacy QA mechanism; it is
not silently bound to a workspace IdentityProfile or treated as canonical validation.

No new identity similarity engine or expensive benchmark is implemented. Passing current
visual/brief QA does not mean identity similarity is validated. Identity changes may require
fresh existing QA or a newly derived final artifact before Review approval; accepted historical
artifacts/receipts remain auditable. Future E3 must verify the exact selected definition,
reference content, authorized capability and approved workflow before executing generation.

## Workspace API

All routes reuse existing tenant/role patterns. Foreign workspace IDs return 404. Mutations
require existing mutating roles. Listing may be restricted to an explicitly allowed profile.

- `GET/POST /api/identities`: list / stable-slug create; optional initial_profile_id.
- `GET /api/identities/{id}`: detail and version history.
- `PATCH /api/identities/{id}`: full editable definition plus revision, including active/config.
- `POST /api/identities/{id}/references/{asset_id}`: revision, role, priority.
- `DELETE /api/identities/{id}/references/{asset_id}/{role}`: revision body.
- `PUT/DELETE /api/identities/{id}/profiles/{profile_id}`: revision body, allow/remove availability.
- `GET/PUT /api/profiles/{profile_id}/default-identity`: optional identity_profile_id.

## Acceptance boundaries

Regressions cover synthetic/authorized real identities, consent/revocation/disable, explicit
profile availability/defaults, reference ownership/replay/removal, stale revisions, frozen
artifact/run selection, raw-request conflicts, restart, additive migration over actual legacy
columns, foreign-workspace API operations, QA dependency invalidation and existing final-media
QA → Review → approval. Existing no-identity production and Slice C/D flows remain required.
Browser smoke covers Character Library at 1440/390 px, references, defaults, artifact selection,
disable/history and reload alongside existing navigation/theme/console checks.

Not implemented: LoRA training/downloading/execution, identity-controlled still generation,
voice synthesis/cloning, talking avatars, video generation, character replacement, AUTO
selection or performance learning by avatar. Local model/GPU/provider acceptance and real
reference-pack quality remain follow-up; CONFIGURED is not VALIDATED.

Automated acceptance: **21 focused E2 regressions**, **265 full pytest passed**, **15 repository
unittest passed**, Python compile, JavaScript syntax, repository check, browser smoke and
Import/API smoke. Character Library was rendered and visually inspected at port 8000 at
1440/390 px. GitHub CI results are recorded in the E2 PR; local checks alone are not a CI claim.

New selection/default writes and production/Review transitions check current authorization
inside the SQLite write transaction. A regression covers revocation between the initial read
and the transition claim. Historical reads and completed replay do not rebind or erase work.

**Identity Foundation / Character Library automated acceptance complete; identity-controlled generation, voice and avatar/video execution remain follow-up work.**

The full Identity & Avatar Engine and Rolling Autonomy remain incomplete. Real reference-pack
quality and local Windows/LM Studio/GPU/provider execution are not established by this acceptance.
