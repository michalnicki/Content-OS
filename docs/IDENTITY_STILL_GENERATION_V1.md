# E3 — Identity-Controlled Still Generation v1

Active milestone: Rolling Autonomy / Content Orchestration. Base dev:
`22edd0c47519f264a67d0a5b9414e83e11456822`.

`approved PHOTO_BRIEF / SHOT_LIST → frozen Identity → PipelineJob → Prompt Agent → fixed Comfy → Asset / child FINAL_MEDIA → QA → Copy → Review`

No Post or publication operation is created by generation. Human Review and downstream
publishing policy remain the existing C/D/E boundary. No video, voice, LoRA training/download,
workflow router, graph builder, new queue or second generation engine is implemented.

## Audit and scope

E2 persisted Identity bindings/configuration but performed no generation. The existing
session worker uses `comfy_workflow`; the manual stateless path uses `comfy_engine`. The
legacy `workflows/modelka_api.json` is not committed. The bundled generic diffusion template
has no LoRA/reference conditioning hook. Pretending that template conditions identity would
be incorrect.

E3 adds a narrow `identity_image_renderer` over the existing `comfy_engine.submit` and
`collect_to_library`. The existing worker dispatches a MEDIA_SELECT_OR_GENERATE job with
mode `identity_still`. Existing collection, GPU handoff, QA/Copy/Review jobs and startup
recovery are reused. Workflow values are substituted in a frozen server-loaded template;
node classes, connections and topology are never added/reconnected by an Identity or LM.

The bundled generic workflow is unchanged. Execution requires an operator-approved local
identity-capable fixed template and its explicit mapping. Without those resources, E3 is
BLOCKED, not silently generic generation. Automated fixtures prove the parameter/execution
contract; they do not approve a production graph/model/license or establish identity quality.

## Trusted workflow/resource configuration

Two server-side settings select **one** approved template and trusted adapter registry:

```text
CONTENT_OS_IDENTITY_STILL_TEMPLATE_ID=approved_identity_still
CONTENT_OS_IDENTITY_IMAGE_ADAPTERS_FILE=/trusted/config/identity-adapters.json
```

The template is installed through the existing COMFYUI_WORKFLOW_DIR mechanism. Identities
cannot upload workflow JSON or select another template. Optional image.workflow_key must
match this pinned template exactly. Client model_reference paths are not executable in E3.

Example trusted registry (illustrative IDs, not installed/validated weights):

```json
{
  "kasia-portrait": {
    "workspace_id": "workspace-id",
    "version": "v1",
    "base_model": "approved-base-family-v1",
    "lora_name": "approved/kasia-v1.safetensors"
  }
}
```

The identity's frozen image.adapter_id is an opaque key; image.version and image.base_model
must match the registry and approved workflow. Registry workspace_id must match the actual
artifact Workspace. Only those four resource fields are accepted; credentials do not belong
there. Unsafe absolute/traversal names and client paths are rejected. The resolved lora_name
must be advertised by Comfy's LoraLoader model discovery. Registry versions are operator
resource-version declarations; discovery checks the advertised name, not the binary weights,
license or GPU quality. Keep versioned resources immutable for reproducibility.

The approved template's existing `.meta.json` must declare:

```json
{
  "category": "image",
  "identity_inputs": {
    "version": 1,
    "base_model": "approved-base-family-v1",
    "lora_name": "IDENTITY_LORA",
    "lora_strength": "IDENTITY_STRENGTH",
    "reference_image": "IDENTITY_REFERENCE"
  },
  "defaults": {}
}
```

reference_image is optional. It must be omitted when the approved graph cannot consume a
reference. This mapping declares existing parameter slots; it does not insert nodes.

Supported identity inputs in v1:

- `{{IDENTITY_LORA}}` in existing **LoraLoader.inputs.lora_name**;
- `{{IDENTITY_STRENGTH}}` in **strength_model / strength_clip**, with positive strength ≤ 2;
- optionally `{{IDENTITY_REFERENCE}}` in existing **LoadImage.inputs.image**;
- existing POSITIVE_PROMPT / NEGATIVE_PROMPT / SEED / FILENAME_PREFIX and WIDTH / HEIGHT;
- additional fixed template defaults supplied only by its trusted local sidecar.

Names may differ if declared in the mapping. Hooks must be distinct, attached to the stated
input classes, and connected to the fixed SaveImage output. Other LoRA node classes, constant
extra LoRAs, unmapped LoadImage references and unmapped nonempty CLIP prompt text are blocked;
the fixed graph must not quietly retain another persona's conditioning. The backend does not
adapt incompatible graphs. The approved template must produce exactly one still, batch size 1,
within existing local image limits. E3 supplies 1024×1024 where dimensions are parameterized;
other fixed dimensions remain subject to the 1536px / 1.6MP guard.

## Frozen definition, references and prompts

Generation reads the canonical source artifact's identity_profile_id, identity_revision and
frozen production_spec snapshot, never a later generation_config. New work still checks current
E2 authorization/availability. Changes to current Identity metadata do not retarget a queued
job's adapter, guidance, template or seed. Unsupported renderer contract versions fail closed.

The request freezes the actual server-loaded workflow, its hash, resolved adapter/version,
allowed defaults, reference pack, seed, source/profile context and Prompt Agent model key.
References are checked for Workspace ownership and matching frozen Asset content_hash.
When reference conditioning is mapped, select one image deterministically by role:
MASTER_IDENTITY → FACE → FULL_BODY → BODY → STYLE → OUTFIT → REFERENCE, then priority and Asset ID.
Only that image is uploaded/used. Its actual input bytes are hashed and rechecked before
submission. The upload is content-addressed, workspace-namespaced and overwrite-idempotent;
Library files/provenance remain the source. No filename matching or second avatar library is
introduced. Without the hook, reference_conditioning is explicitly UNSUPPORTED and used
reference_assets is empty; the full frozen reference pack remains history/dependency context.

The existing local LM Prompt Agent is mandatory, stateless and produces one candidate per
production request. There is no raw-prompt fallback. The original brief/structured shots and
frozen Profile context drive semantic planning. Deterministic composition separately records:
semantic content, selected trigger/appearance guidance, optional payload.style_guidance and
negative constraints. It never appends the entire Identity definition, notes or provider IDs.

The accepted prompt plan is committed before submission and reused on safe retry. Asset
provenance records both composition components and **actual rendered** positive/negative
prompts, including approved template text, effective inputs, seed and workflow hash.

## Production / Content Run integration

`POST /api/production/artifacts/{id}/generate-still` accepts only:

```json
{"request_key":"still-1"}
```

The source must be an approved PHOTO_BRIEF or SHOT_LIST in TO_PRODUCE/IN_PRODUCTION, with an
eligible canonical Identity and configured Prompt Agent/generated-media QA. This creates one
FINAL_MEDIA child under the same ContentItem/parent, linked to one execution ContentSession,
EditorialSlot and existing MEDIA → QUALITY → COPY → REVIEW PipelineJobs, atomically. It does
not overwrite the source. A generation action produces one still, not a whole storyboard batch.

Production Board shows the action, durable job/phase/error, child results and linked image
preview. Generation status refreshes while read-only details are open; draft/control edits
remain protected. Character Library has an explicit **Sprawdź generowanie obrazu** check:
`GET /api/identities/{id}/image-readiness?profile_id=...`. It returns EXECUTION_AVAILABLE or
BLOCKED with causes, always NOT_VALIDATED. CONFIGURED metadata alone is not execution readiness.
Probing is explicit, avoiding Comfy/model discovery on ordinary app startup/listing.

Existing artifact Content Runs can prepare photo briefs/shot lists with explicit or Profile
default identity, then the approved artifacts drive E3. Their frozen binding is copied into
the generated child. SOCIAL_POST_CANDIDATE behavior is intentionally unchanged; automatic
identity-driven multi-image social batches are not added in this slice.

## Durable receipts, fingerprint and restart

The dependency fingerprint includes source identity/revision, request key, frozen production
payload/profile context, identity snapshot, adapter resource/version, workflow content/mapping,
reference hashes, seed and prompt contract/model key. The final generation fingerprint adds
the accepted deterministic prompt composition. Identity/resource/reference changes cannot
silently replace those dependencies. Replaying changed reference/committed-Asset dependencies
is blocked; historical artifacts remain readable.

States persisted in PipelineJob.result_json:

- PREPARED / PROMPT_READY: no generation write; bounded safe retry reuses the accepted prompt;
- SUBMITTING: authorization and source state rechecked under the write claim, then this
  uncertainty marker commits **before** `/prompt`;
- SUBMITTED: prompt_id is durably known; restart collects, never re-submits;
- ASSET_COMMITTED: Asset ID/hash and explicit child/slot links are durable; restart reuses;
- UNKNOWN / invalid receipt: generation may have happened; no automatic retry/new-key bypass;
- REJECTED: Comfy definitively returned no image; explicit bounded regeneration may proceed.

The stable source/request-key relationship uses the existing artifact uniqueness constraint.
Repeated requests return the same child/work. Existing Asset hashing plus the generation
fingerprint reuses an already committed output after interruption. Conflicting provenance or
changed bytes are blocked rather than overwriting an earlier Asset. No schema migration is
needed; durable state uses the existing E/E2 tables and job JSON.

Planning/read errors use existing bounded retry/backoff, and collection errors have the
existing three-read budget. At most three explicit generation requests are allowed per
source; active/ambiguous work blocks another key. Hard QA rejection does not auto-loop through
new generations: an operator may request another bounded attempt or derive a corrected brief.
E3 respects the single local GPU across outstanding Comfy work; it does not introduce leases
or distributed workers. Cancellation preserves received media/history and does not resurrect
Review. It does not promise to abort an already accepted remote Comfy computation.

## Asset provenance and QA

Asset.tags.generation records canonical E2 identity provenance plus used/frozen references,
adapter name/version/base-model declaration, workflow ID/hash, effective prompts/parameters,
seed, fingerprints, originating source/child/session/job and Prompt Agent model. Identity
validation remains NOT_VALIDATED. Metadata is committed with the Asset before later linking;
a crash cannot leave a reusable E3 Asset without its generation provenance.

Existing automatic visual/technical, relevance/brief-fit and generated-media QA still gate
Copy/Review. Intent metadata is not QA evidence. Identity-dependent receipt keys include
frozen/current identity, reference hashes, source media, adapter/model/workflow and generation
metadata. Canonical still QA deliberately does not use the unrelated global legacy identity
reference or turn an LM identity_score into validated similarity. The receipt says
NOT_VALIDATED; no face-similarity benchmark/verifier is fabricated.

QA rejection keeps the source, generated Asset and child history, exposes BLOCKED and creates
no ready Review candidate/Post. Valid output enters the existing Review feed; only a later
human decision may materialize a Post under unchanged distribution/publishing policy.

## Acceptance boundary

Automated tests use actual SQLite/Asset/lineage/QA/Review services with controlled local-model
and Comfy transports. They cover resolution/ownership, frozen execution, stateless prompt
composition, canonical provenance, replay/restart windows, ambiguity, bounded regeneration,
reference changes, mid-planning revocation, cancellation and existing E2/generic/C/D flows.

Real workstation acceptance still needs an approved compatible graph/sidecar, workspace-owned
versioned adapter registry, installed resources, LM Studio, Comfy GPU execution, reference
conditioning/quality calibration and restart during a real render. An adapter string or
successful mocked response is not proof of identity-controlled image quality. No LoRA training,
voice, video, full Identity Engine or completion of Rolling Autonomy is claimed.

Local automated acceptance: 35 E3 regressions, 300 full pytest, 15 repository unittest,
Python compile, JavaScript syntax, repository check, browser UI smoke and Import/API smoke
passed. Rendered port-8000 checks at 1440px and 390px covered Character readiness, an approved
photo brief, the actual Generate action and its explicit missing-configuration block. Cloud
checks did not execute a GPU render. GitHub CI is tracked separately in the E3 PR.

**E3 identity-controlled still-generation automated acceptance complete; real workstation GPU/Comfy identity quality and identity-similarity validation remain acceptance work.**
