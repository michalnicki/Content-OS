# Content OS — local AI runtime on RTX 5080 16 GB

Updated: 2026-10-31

This is the recommended starting configuration, not a hard dependency. Model names remain environment settings so the pipeline can evolve without code changes.

## GPU scheduling rule

The RTX 5080 is treated as a shared compute device, not as permanently reserved by one model.

Canonical AI-model sequence:
1. LM Studio loads planner.
2. The editorial cycle is split into bounded generation sessions (default prompt budget: ~60 candidates). ONE Session Prompt Agent call plans every prompt inside each generation session; never one LLM call per image.
3. Content OS unloads managed LM Studio models through the official LM Studio v1 model-management API.
4. ComfyUI runs the complete fixed-workflow queue for that generation session.
5. When every prompt in that generation session is finished, Content OS asks ComfyUI to unload model/cache memory. If another generation session remains, planner is restored; after the last one, Vision/QA is restored.
6. Content OS restores the local Vision/generative-QA model.
7. QA rejects failures and ranks survivors.
8. Planner/copy model is restored for Copy.
9. Review receives max three final options.

Do not intentionally keep a large LLM and a full ComfyUI generation stack resident on the 16 GB GPU at the same time.

Enable automatic LM Studio lifecycle management only after local verification:
CONTENT_OS_LMSTUDIO_MODEL_MANAGEMENT=true

Optional:
LM_STUDIO_NATIVE_BASE_URL=http://127.0.0.1:1234
LM_STUDIO_API_TOKEN=
CONTENT_OS_LOCAL_MODEL_CONTEXT=32768

LM Studio 0.4+ exposes native REST endpoints for list/load/unload under /api/v1/models.

## Planner + Copy + Research synthesizer

Recommended first test:
- Qwen3.5-9B, GGUF Q4_K_M or another good 4-bit revision available in LM Studio.

Why:
- current LM Studio catalog exposes Qwen3.5-9B with reasoning and vision support;
- 9B leaves materially more VRAM margin than 27B on a 16 GB GPU;
- structured JSON generation, multilingual work and reasoning are more important here than squeezing maximum benchmark score from a model that nearly fills VRAM.

Environment:
CONTENT_OS_PLANNER_MODEL=<exact LM Studio model key>

Suggested context:
- start at 32768;
- increase only if Session Prompt plans actually need more context.

A 27B 4-bit model can technically fit very tightly on an RTX 5080 in community measurements, but it leaves very little headroom and is not the default for this pipeline.

## Vision + general AI Quality

Two sensible starting options:

### Option A — simplest runtime
Use Qwen3.5-9B for both planner and Vision.

Pros:
- fewer model downloads;
- one model key can cover planning and image QA;
- simpler load/unload behavior.

### Option B — dedicated visual model
Use Qwen3-VL-8B for Vision/QA and Qwen3.5-9B for planner/copy.

Pros:
- dedicated visual model;
- LM Studio lists Qwen3-VL-8B as a vision model with relatively low minimum system-memory requirements.

Environment:
CONTENT_OS_VISION_MODEL=<model key>
CONTENT_OS_GENERATIVE_QA_MODEL=<same key initially>

Start with one Vision model for:
- visual metadata;
- aesthetic/publishability assessment;
- generated-image anatomy/artifact QA.

Only split CONTENT_OS_GENERATIVE_QA_MODEL later if real test images prove another model materially better.

## AI model identity QA

Optional:
CONTENT_OS_IDENTITY_REFERENCE_IMAGE=D:\...\approved_reference.jpg

If present, generated-image QA additionally scores whether the candidate visually remains the same fictional adult model.

If absent:
- anatomy,
- artifacts,
- realism
still run normally.

Identity score is a quality-control signal, not face recognition of real people.

## Embeddings

The current Content OS embedding adapter expects an OpenAI-compatible /embeddings endpoint.

Recommended LM Studio-compatible starting point:
- Qwen3 Embedding 0.6B if installed/served as an embedding model, or
- BGE-M3 as a strong multilingual fallback supported by LM Studio.

For Polish-only retrieval, the OPI-PIB PolDense family is especially interesting:
- PolDense models lead their size classes on the Polish PIRB benchmark;
- PolDense-400M is a strong efficiency target;
- PolDense-1B is stronger again.

However, use PolDense only after confirming it can be served through the interface expected by Content OS. Do not block Sunday on replacing a working LM Studio embedding model.

Environment:
CONTENT_OS_EMBEDDING_MODEL=<embedding model key>

Validation set should include Polish queries such as:
- "biało-czerwony motyw"
- "polska flaga"
- "para młoda w plenerze"
- "samochód nocą"
- "portret w miękkim świetle"

and check whether the expected visual descriptions rank near the top.

## ComfyUI

Binding rule:
- ONE approved API workflow;
- workflow topology is fixed;
- Content OS substitutes only prompt/negative/seed/filename prefix placeholders.

Environment:
COMFYUI_MODEL_WORKFLOW_FILE=./workflows/modelka_api.json
COMFYUI_OUTPUT_DIR=<real ComfyUI output directory>

The workflow is not committed until the user's actual approved ComfyUI graph is available.

## Recommended initial .env concept

CONTENT_OS_PLANNER_BASE_URL=http://127.0.0.1:1234/v1
CONTENT_OS_PLANNER_MODEL=<Qwen3.5-9B key>

CONTENT_OS_VISION_BASE_URL=http://127.0.0.1:1234/v1
CONTENT_OS_VISION_MODEL=<Qwen3.5-9B or Qwen3-VL-8B key>
CONTENT_OS_GENERATIVE_QA_MODEL=<same Vision model initially>

CONTENT_OS_EMBEDDING_BASE_URL=http://127.0.0.1:1234/v1
CONTENT_OS_EMBEDDING_MODEL=<small multilingual embedding key>

CONTENT_OS_LMSTUDIO_MODEL_MANAGEMENT=false
CONTENT_OS_LOCAL_MODEL_CONTEXT=32768

Turn model management on only after:
- GET /api/v1/models works;
- the configured model keys exactly match LM Studio keys;
- load/unload is verified;
- ComfyUI generation successfully resumes after the handoff.

## Local benchmark priorities

Do not optimize for tokens/sec alone.

Measure:
1. time for a full 30-day Strategy/Planner cycle;
2. JSON validity rate;
3. Polish copy quality;
4. Vision classification accuracy on the real archive;
5. QA rejection accuracy on intentionally bad generations;
6. semantic retrieval quality on Polish queries;
7. VRAM immediately before ComfyUI starts;
8. ComfyUI throughput per candidate;
9. VRAM release after ComfyUI /free;
10. end-to-end time until Review becomes populated.

The final model choice should be based on the Content OS workload, not generic leaderboards.
