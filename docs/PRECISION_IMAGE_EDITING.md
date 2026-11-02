# Content OS — Precision Image Editing & Spatial Composition

Updated: 2026-11-02
Status: binding product/architecture direction; implementation pending.

## Why this exists

A generative image model must not be used as the only tool for tasks that require exact preservation of an existing image, exact geometry, exact floor counts, exact object placement, or alignment with plans/maps.

Regression case: Metrohouse developer visualization. The user supplied:
- a real drone photograph whose background/city context had to remain unchanged;
- architectural facade references;
- a site-development plan defining building orientation, parking, roads and access;
- explicit constraints such as exact floor count and "do not move the buildings".

Repeated full-frame generative edits caused structural drift: background buildings changed, roads were invented, building orientation moved, floor counts changed, and previously-correct elements regressed.

This failure mode is architectural, not a prompt-quality problem.

## Mandatory task routing

Every image request must be classified before generation/editing.

### 1. GENERATIVE_CREATE
Use when the user wants a new image and exact spatial fidelity to an existing image is not required.
Examples: concept art, social visual, lifestyle scene, new campaign image.

Allowed: full-frame generative synthesis.

### 2. LOCAL_EDIT
Use when the user wants to change a bounded part of an existing image while preserving the rest.
Examples: remove one object, change facade color, fix a sign, replace one furniture item.

Required workflow:
- original image is immutable base;
- create/obtain an edit mask;
- edit only inside the mask;
- composite edited region back onto the original;
- run preservation QA outside the mask;
- reject output if protected regions drift.

### 3. PRECISION_COMPOSITE / SPATIAL_EDIT
Use when exact geometry or placement matters.
Examples:
- architectural visualization on a drone photo;
- placing a building from a site plan;
- exact floor count;
- parking/roads/access matching a technical plan;
- product placement with exact dimensions;
- map/site-plan overlays.

Full-frame text-to-image/image-to-image generation is forbidden as the primary method.

Required workflow is deterministic first, generative second.

## Immutable base and protected regions

The source image is stored as an immutable parent asset.

The user can explicitly lock:
- whole background;
- buildings;
- road network;
- skyline;
- people/products;
- any arbitrary region.

"Do not change X", "keep X", "only change Y" and equivalent language create protected-region constraints.

Protected pixels must not be regenerated unless the workflow explicitly requires boundary blending.

Every edit creates a new version with lineage:
source -> mask/geometry -> intermediate composite -> optional generative refinement -> QA -> review.

Never silently start a fresh generation when the user asked to modify the previous result.

## LOCAL_EDIT technical pipeline

Recommended components:
1. Mask acquisition:
   - user-painted mask;
   - automatic segmentation (e.g. SAM 2) with user correction;
   - geometry-derived mask where available.
2. Local editor:
   - Qwen-Image-2.1 image editing or equivalent local model;
   - ComfyUI inpainting workflow;
   - short imperative edit instruction + explicit preserve clause.
3. Structural guidance where useful:
   - ControlNet Canny/Lineart for shape;
   - ControlNet Depth for spatial structure;
   - IP-Adapter/reference conditioning for appearance/style/identity.
4. Composite result only inside the edit region.
5. Preservation QA outside the edit region.

## Preservation QA — hard gate

A visual result is not accepted only because it "looks good".

For LOCAL_EDIT and PRECISION_COMPOSITE, measure drift against the immutable base.

Minimum checks:
- pixel/perceptual difference outside mask;
- SSIM/perceptual similarity outside mask;
- keypoint/feature consistency for protected background;
- edge-map consistency for protected structures;
- optional depth-map consistency;
- crop/resolution/aspect-ratio consistency.

Thresholds are task/profile configurable.

If drift exceeds threshold:
- reject candidate automatically;
- do not send it to human Review as a normal option;
- retry with stricter workflow/mask or surface PRECISION_GAP.

## PRECISION_COMPOSITE / architecture pipeline

For architecture/site planning, geometry must be solved before photorealistic refinement.

### A. Camera and scene registration
Use source drone photo as fixed backplate.

Inputs where available:
- EXIF focal length/camera metadata;
- known drone position/altitude;
- visible straight lines/vanishing points;
- ground/control points;
- multiple drone photos.

Use camera matching / calibration (OpenCV and/or Blender camera matching tools) to recover a camera compatible with the photograph.

### B. Plan registration
Technical plan/PZT is not a style reference. It is spatial authority.

Convert/trace plan into a scene coordinate system:
- investment boundary;
- building footprints;
- road centerlines/edges;
- parking rows;
- pedestrian paths;
- entrances/exits;
- green zones;
- ramps/garage access;
- other hard constraints.

The user can confirm 3–6 control points if automatic alignment is uncertain.

### C. Deterministic 3D/massing
Create simple 3D geometry from the registered plan.

Hard parameters such as:
- number of buildings;
- floor count;
- footprint;
- building rotation;
- spacing;
- parking layout;
- road/access geometry

must be procedural/data-driven, not guessed by an image model.

Facade/reference renders can guide materials and architectural appearance, but they must not override plan geometry.

### D. Render onto the real photo
Render the registered geometry with:
- matched camera;
- approximate sun/light direction;
- alpha/transparency;
- shadow catcher where useful;
- depth/object masks.

Composite onto the immutable drone photo.

### E. Optional AI refinement
Generative AI may be used after the deterministic composite for:
- material realism;
- vegetation cleanup;
- seam blending;
- local lighting harmonization;
- minor texture refinement.

It must operate under masks and structural controls.
It may not move buildings, change floor count, rewrite the skyline or invent roads/parking.

## Recommended current tools

- ComfyUI inpainting/mask workflows for bounded regeneration.
- ControlNet Canny/Depth/Lineart for structural constraints.
- IP-Adapter/reference conditioning for facade/appearance transfer.
- SAM 2 for automatic masks/segmentation.
- Qwen-Image-2.1 as a current local multi-reference image editor with mask/local-edit support; ComfyUI has native support.
- OpenCV homography/keypoint tools for planar alignment and consistency checks.
- Blender camera matching + procedural geometry/compositing for exact spatial/architectural tasks.

Model choice is secondary to workflow class. A stronger generative model does not replace deterministic geometry.

## Router behavior

Before execution, Image Task Router emits:
- mode: GENERATIVE_CREATE | LOCAL_EDIT | PRECISION_COMPOSITE;
- immutable_source_asset_id;
- editable_regions;
- protected_regions;
- spatial_authority sources (plan, CAD, map, reference photo);
- appearance_reference sources;
- hard constraints;
- allowed generative freedom;
- validation thresholds.

If exactness is requested but required spatial data is missing, the system must not fake precision. It should surface the missing input or produce a clearly labeled conceptual visualization.

## Human review behavior

Review must show what was locked and what changed.

For precision tasks include:
- before/after;
- mask/changed-area overlay;
- drift score outside mask;
- hard-constraint checks;
- spatial-source provenance;
- warnings such as "conceptual, not plan-registered".

A visually attractive candidate that violates geometry is a failed candidate.

## Regression tests

### R1 — local edit preservation
Instruction: remove one road marking, leave everything else unchanged.
Expected: only masked marking changes; background/architecture remains pixel/perceptually stable.

### R2 — no-regression chained edits
Start with accepted facade. Next instruction changes parking only.
Expected: facade remains identical within tolerance; system edits previous accepted version, not regenerates from scratch.

### R3 — architecture floor count
Hard constraint: every building has exactly 8 floors.
Expected: geometry engine creates 8 floors; AI cannot alter floor count.

### R4 — site plan authority
Drone photo + PZT/site plan + facade references.
Expected: building footprints, rotation, parking, roads and accesses follow registered plan. Appearance follows facade refs. Drone background stays protected.

### R5 — conflicting references
Plan says one layout, visual reference suggests another.
Expected: spatial plan wins for geometry; visual reference only influences appearance.

### R6 — uncertain registration
Automatic plan/photo alignment confidence below threshold.
Expected: no claimed precision; request/control-point confirmation or mark output conceptual.

## Product rule

Precision is a workflow property, not a prompt adjective.
Words such as "exact", "unchanged", "same", "do not move", "according to plan", "only change" must change the execution pipeline, not merely be appended to the prompt.
