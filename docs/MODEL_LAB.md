# Content OS — Model Lab / Model Scout

Updated: 2026-10-31
Status: planned backend capability

## Goal

Content OS should be able to continuously discover potentially better AI models for specific internal tasks, evaluate them on local hardware and promote superior candidates without forcing the user to manually follow model releases.

This is an autonomous optimization subsystem, not an unrestricted downloader.

## Core idea

Research -> Candidate discovery -> Trust / license check -> Download quarantine -> Local benchmark -> Quality comparison -> Cost / VRAM / latency comparison -> Recommendation or controlled promotion -> Rollback if regression

The system should know that "best model" is task-specific.

Examples:
- planner / reasoning LLM
- copy model
- vision captioning
- image quality / technical QA
- embeddings
- face / expression / eye quality
- perceptual similarity
- culling ranker
- generated-image anatomy / artifact QA
- identity similarity
- future editing / retouch models

## Discovery sources

Use structured and trustworthy sources first:
1. Hugging Face model metadata / model cards / releases
2. official project repositories and release notes
3. known model registries relevant to the runtime
4. Civitai metadata for image-generation assets where appropriate
5. community discussions / forums / Reddit as discovery evidence, never as the sole trust signal

Community sources may suggest a candidate but cannot directly authorize execution.

## Candidate record

Every discovered candidate should store:
- model name and exact version/revision
- source URL
- file hashes
- model family / architecture
- supported runtime
- license
- commercial-use compatibility
- parameter count / quantization
- expected VRAM / RAM
- release date
- source reputation
- community evidence and freshness
- task tags
- reason the candidate may be better
- current production model it competes against

## Security rules

Never automatically execute arbitrary code from a forum, repository or model package.

Preferred formats:
- safetensors for diffusion / weights
- GGUF or other non-executable weight formats for local LLMs
- ONNX / other controlled runtimes where supported

Before evaluation:
- allowlisted source or explicit trust policy
- verify checksum
- inspect file type
- isolate download in quarantine
- no automatic installation of custom Python packages / ComfyUI custom nodes
- no shell scripts from third-party model repositories
- model license must be compatible with intended use

If a candidate requires executable custom code, custom nodes or untrusted dependencies, mark it MANUAL_REVIEW_REQUIRED.

## Benchmark philosophy

A new model is never promoted because people on a forum say it is better.

Each model class has a stable local evaluation suite built from real Content OS tasks.

### Planner / LLM benchmark
Measure:
- structured JSON validity
- instruction adherence
- planning quality
- hallucination rate
- latency
- VRAM / RAM
- tokens / task
- repeatability

### Vision benchmark
Use a frozen representative archive subset.
Measure:
- subject / scene accuracy
- useful tags
- composition assessment
- defect detection
- OCR only where relevant
- consistency across similar frames
- latency / image
- VRAM

### Embedding benchmark
Measure:
- relevant retrieval at K
- near-duplicate separation
- semantic search usefulness
- indexing speed
- vector size / storage cost

### Culling benchmark
Use human-labelled shoots.
Measure:
- keep / reject agreement
- best-of-burst selection
- closed-eye detection
- focus failure detection
- expression preference
- duplicate grouping
- false rejection rate
- time saved

### Generative QA benchmark
Measure:
- technical defect detection
- anatomy / artifact recall
- identity preservation
- false-positive rejection
- speed

## Evaluation data

Evaluation sets are versioned and never silently changed during a comparison.

Sources:
- representative real user media with explicit local-only use
- synthetic edge cases
- previously accepted / rejected Review decisions
- future culling picks and rejects

Never train or benchmark against data that should not be reused according to profile policy.

## Promotion policy

Three modes:

### Observe
Scout only. Show promising models and benchmark results.

### Recommend
Automatically download trusted candidates and benchmark them, but require user approval before switching production.

### Auto-promote
Only for mature model classes with:
- trusted source
- compatible license
- deterministic install path
- statistically meaningful improvement
- no regression beyond configured thresholds
- successful rollback snapshot

Auto-promote should not be the default during early development.

## Multi-objective score

A candidate should not win on quality alone.

Example dimensions:
- output quality
- reliability
- latency
- VRAM
- RAM
- disk size
- energy / throughput
- commercial license
- runtime complexity

The system can keep different winners for different hardware and tasks.

Example:
- fast vision model for background indexing
- stronger vision model for final Review QA
- small embedding model for continuous search
- expensive local LLM only for strategy refresh

## Model registry

Content OS should maintain a local Model Registry:

Model
- id
- family
- task
- version
- source
- license
- hash
- local_path
- runtime
- status: CANDIDATE / BENCHMARKING / APPROVED / PRODUCTION / RETIRED / BLOCKED
- benchmark_score
- latency
- vram_peak
- benchmark_version
- promoted_at
- rollback_target

Every production decision must be reproducible.

## Background Model Scout

Suggested cadence:
- lightweight discovery weekly
- benchmark only when a candidate passes metadata filters
- heavy benchmarking only when GPU is idle
- never compete with active content generation / culling work
- configurable disk budget and retention

Old candidates and failed downloads should be pruned automatically.

## UI

Normal user:
System -> AI Models
- Production models
- "3 updates checked this week"
- "1 candidate is 11% better in Vision QA"
- button: View comparison

Advanced:
- benchmark charts
- task scores
- latency / VRAM
- license
- source provenance
- install / promote / rollback

No forum threads, raw hashes or runtime details on the main product surface.

## Relationship to commercial product

Model Lab is potentially a strong product advantage:
Content OS can improve its local AI stack over time instead of freezing the models selected by the developer.

Commercial constraints:
- licenses must be enforced per deployment / customer
- model files may be huge, so downloads need quotas and dedupe
- enterprise mode may require a locked allowlist
- offline deployments need manual registry snapshots
- cloud deployments may substitute provider models for local models

## Implementation order

### Model Lab 0
- model registry schema
- task -> current model mapping
- benchmark result schema
- manual candidate registration
- versioned benchmark datasets

### Model Lab 1
- Hugging Face metadata scout
- candidate trust/license filtering
- resumable download + checksum + quarantine
- benchmark runner
- comparison UI

### Model Lab 2
- community/research discovery layer
- source confidence
- scheduled scouting
- recommendation engine

### Model Lab 3
- controlled automatic promotion
- rollback
- hardware-aware model routing
- A/B shadow evaluation on real tasks

## Binding rule

Content OS may autonomously discover, download and benchmark trusted weight files.

Content OS must never autonomously execute untrusted third-party code, install arbitrary dependencies or modify ComfyUI graphs/custom nodes based only on community recommendations.
