# ComfyUI workflow templates

Content OS treats ComfyUI as an external generation engine. Each template is an API-format
ComfyUI workflow JSON stored as:

- `<template_id>.json`
- optional `<template_id>.meta.json`

Example:
- `social_image.json`
- `social_image.meta.json`

## Export from ComfyUI

Use ComfyUI's **Save (API Format)** / API workflow export, not the regular UI workflow JSON.
The exported object should map node IDs to node definitions and be accepted by ComfyUI's
`POST /prompt` endpoint.

## Supported placeholders

Content OS substitutes these tokens anywhere in the workflow JSON:

- `{{POSITIVE_PROMPT}}`
- `{{NEGATIVE_PROMPT}}`
- `{{SEED}}`
- `{{FILENAME_PREFIX}}`
- `{{WIDTH}}`
- `{{HEIGHT}}`

You can also use custom placeholders, for example `{{LORA_NAME}}` or
`{{CFG}}`. Send them through the `inputs` object in the generation API.

A workflow is rejected if any `{{PLACEHOLDER}}` remains unresolved.

## Metadata sidecar

Optional example `social_image.meta.json`:

```json
{
  "name": "Social Image",
  "description": "General brand image generation workflow",
  "category": "image"
}
```

## Output handling

The workflow should end in a Save Image / Save Video compatible output node.
After generation Content OS reads ComfyUI history, downloads output through `/view`,
copies it to `CONTENT_OS_GENERATED_DIR/<profile_id>/<prompt_id>/`, hashes it,
and registers it in Library as an `Asset` with `source="comfyui"`.

This path does not require Content OS to share ComfyUI's local output directory.


## Git hygiene

Production-ready workflow templates belong in `workflows/comfyui/` and should normally be committed to Git together with any matching `.meta.json` sidecar.

Keep local experiments out of the tracked template set. Use folders such as `tmp/`, `scratch/`, `backup/`, or local files with extensions such as `.bak`, `.backup`, `.tmp`, or `.old`. These are ignored by Git.

Do not store model weights, checkpoints, generated images/videos, cache, or ComfyUI output folders under `workflows/`.

Before committing a new workflow, verify that it:
- is exported in ComfyUI API format;
- contains only approved placeholders;
- ends in a supported Save Image / Save Video output;
- does not reference secrets or machine-specific credentials;
- is intended to be a reusable Content OS production workflow rather than a local experiment.


## Manual generation isolation and debugging

The manual ComfyUI generator is stateless: every request supplies new positive/negative prompts,
workflow and settings. After a successful submission the browser clears both prompt fields
and the seed. The workflow must contain `{{POSITIVE_PROMPT}}`; manual generation rejects
templates that ignore the current prompt. Custom inputs cannot override reserved prompt/seed
slots.

For every successfully queued manual generation, Content OS persists a workspace-scoped
`AuditEvent` with action `comfy.generation_queued`, indexed by its ComfyUI prompt ID
(`entity_type = comfy_prompt:<profile_id>`). `detail_json` includes `user_prompt`,
`final_positive_prompt`, `final_negative_prompt`, `workflow`, `seed`,
`additional_instructions_source`, `workflow_prompt_nodes`, and
`fixed_instruction_node_ids`. The last two fields help identify text hardcoded in
local workflow JSON. These records can contain user prompts, so do not publish raw audit
logs or put them in repository fixtures.


## E3 identity inputs (explicit local approval required)

See `docs/IDENTITY_STILL_GENERATION_V1.md` for the exact v1 contract. E3 pins one
server-configured template and a Workspace-owned adapter registry, validates named LoRA
and optional LoadImage slots, freezes the template/inputs and calls this existing engine.
It never inserts/reconnects nodes or accepts workflow JSON from an Identity request.
The bundled generic graph has no identity hooks and is not silently modified or advertised
as identity-capable. Install/map an already approved compatible local graph for GPU acceptance.
