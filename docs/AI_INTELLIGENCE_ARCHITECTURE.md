# Content OS — AI Intelligence Architecture

Status: binding architectural direction for AI orchestration.  
Purpose: explain what "our intelligence" means and prevent the product from becoming coupled to one model/provider.

## Core principle

Content OS should **not** build or train its own general-purpose foundation model.

The product's intelligence is created by combining:
- replaceable LLM / VLM / embedding / generative engines;
- durable product memory and domain state;
- deterministic business rules;
- tools and integrations;
- task-specific agents;
- evaluators / QA;
- structured feedback and performance learning.

The model is an execution engine. Content OS owns the reasoning context, workflow, memory, policies, tools, evaluation and learning loop.

Canonical mental model:

External/local models
+ Content OS memory
+ business / platform data
+ rules and policies
+ tools / actions
+ evaluation
= Content OS intelligence.

## What is ours vs what is a model

### External or replaceable AI engines

Examples:
- planner / reasoning LLM;
- copy model;
- vision-language model;
- embeddings;
- reranker;
- speech-to-text;
- image/video generation;
- precision image editing.

These engines can run:
- locally through an OpenAI-compatible endpoint;
- locally through ComfyUI or another dedicated runtime;
- through a cloud API;
- through a future remote worker.

The application must not assume that one vendor/model will remain best forever.

### Content OS-owned intelligence

Content OS owns:
- Campaign / ContentItem / PublicationVariant context;
- Brand Brain;
- Research evidence;
- Business Signals;
- social / campaign performance history;
- Review decisions and operator preferences;
- provider capabilities;
- publishing state;
- calendar constraints;
- budgets and policies;
- provenance / rights;
- task routing;
- confidence and evidence;
- action permissions;
- retry / idempotency;
- structured learning.

This layer is the actual product moat.

## Agent architecture

Do not build one unbounded marketing agent.

Use specialized agents/services sharing durable state.

Suggested logical agents:
- Research Agent;
- Opportunity Agent;
- Strategy Agent;
- Planner Agent;
- Copy Agent;
- Creative Direction Agent;
- Media Retrieval Agent;
- Generation Prompt Agent;
- Quality Agent;
- Repurposing Agent;
- Video Rough-Cut Agent;
- Community Agent;
- Analytics / Insight Agent;
- Experiment Agent;
- Ads Recommendation Agent.

Each agent:
1. reads only relevant context;
2. uses one or more approved models/tools;
3. returns structured output;
4. stores evidence/provenance;
5. is evaluated before expensive or external actions;
6. can route material decisions through Human Review.

## Model routing

Do not use one large model for every task.

Example:
- fast/small local LLM -> classification, tagging, simple copy variants;
- stronger planner LLM -> monthly strategy and difficult reasoning;
- VLM -> visual understanding / QA;
- embeddings -> retrieval and semantic memory;
- reranker -> final search ordering;
- ComfyUI -> image/video generation;
- cloud premium model -> optional fallback for tasks where local quality is materially insufficient.

The chosen model should depend on:
- task quality requirements;
- latency;
- VRAM;
- cost;
- privacy;
- commercial license;
- availability.

## Current local-first stack

On the current RTX 5080 workstation, the preferred first architecture is:

LM Studio / compatible local runtime
- planner / strategy / copy;
- vision / QA;
- embeddings.

ComfyUI
- approved generation workflows;
- future editing workflows.

Content OS
- orchestration;
- memory;
- policy;
- tools;
- review;
- analytics;
- performance learning.

Do not intentionally keep the full LLM and full ComfyUI generation stack resident on the GPU at the same time if VRAM pressure is material. Use lifecycle management and job scheduling.

## Cloud models

Cloud AI is optional, not the architectural center.

Possible uses:
- premium strategy fallback;
- difficult multilingual work;
- specialized reasoning;
- emergency capacity when local worker is unavailable;
- benchmark candidate against local models.

Cloud providers should be behind the same model adapter/routing boundary.

The customer-facing product should not expose internal model/provider choice unless useful.

## Memory and learning

The system must not rely on chat history as memory.

Use structured durable memory.

Examples:
- Brand rules;
- approved/rejected hooks;
- format performance;
- campaign outcome;
- operator Review feedback;
- competitor observations;
- successful content characteristics;
- platform-specific preferences;
- Business Signals and outcomes.

Retrieval should combine:
- structured SQL filters;
- semantic embeddings;
- freshness;
- confidence;
- profile/workspace boundaries.

## Performance learning

Performance learning is initially analytical, not model training.

Example:
1. Content OS records that educational food Reels with close-up opening shots have unusually high saves.
2. Strategy Engine stores this as a hypothesis with evidence/sample size.
3. Future planning increases probability of similar concepts.
4. Experiment Engine validates whether the effect repeats.

Do not retrain a foundation model for this.

## When custom training may make sense

Only after enough proprietary labelled data exists.

Potential future task-specific training:
- culling ranker trained from accepted/rejected shoot selections;
- hook / creative ranker;
- brand-fit classifier;
- publishability classifier;
- review preference model;
- performance predictor;
- lightweight reranker.

Prefer:
- small classifiers/rankers;
- adapters / LoRA where appropriate;
- distillation;
- retrieval and rules;

before expensive full-model training.

Never train a general LLM from scratch for Content OS.

## RAG / retrieval

Most "knowing the business" should come from retrieval, not model weights.

Before an AI decision, Content OS can retrieve:
- Brand Brain;
- active Campaign;
- recent content;
- previous similar campaigns;
- high-performing and low-performing examples;
- Research Signals;
- competitor signals;
- Business Signals;
- Review feedback;
- current platform capabilities.

Then the LLM receives only the relevant context.

This makes reasoning:
- cheaper;
- more auditable;
- easier to update;
- profile-specific;
- safer across tenants.

## Intelligence loop

Canonical loop:

Observe
-> Retrieve relevant context
-> Reason / propose
-> deterministic validation
-> Quality / policy checks
-> Human Review when required
-> Execute
-> Measure
-> Store result
-> update hypotheses / memory
-> next decision.

## Confidence and evidence

Every substantial recommendation should eventually be able to expose:
- confidence;
- supporting evidence;
- freshness;
- sample size;
- assumptions.

Example:

Recommendation: increase educational Reels from 25% to 35%.
Confidence: 0.82.
Evidence:
- last 12 educational Reels: +41% saves vs profile median;
- 8/12 exceeded profile median reach;
- recent research shows rising interest in the topic.

This is preferable to an opaque AI statement.

## Model Lab relationship

Model Lab discovers and benchmarks better execution engines.

It does not own product intelligence.

Changing:
Qwen -> another local LLM
or
local -> cloud

should not erase:
- Brand Brain;
- campaign history;
- performance memory;
- Review learning;
- business logic.

This decoupling is a strategic requirement.

## Long-term moat

The moat is not "we use model X."

The moat is:
- accumulated profile/workspace knowledge;
- structured Brand Brain;
- performance memory;
- Review preference data;
- campaign/creative lineage;
- business and platform integrations;
- Opportunity Engine;
- autonomous workflow orchestration;
- deterministic execution and governance.

Models will keep changing. Content OS should improve when better models appear without needing to rebuild the product.

## Binding rules

1. Do not train a general foundation model for Content OS.
2. Keep models replaceable through adapters/configuration.
3. Prefer local/open-weight inference where quality is sufficient and privacy/cost benefit.
4. Allow cloud fallback when it materially improves quality or availability.
5. Store business intelligence in durable structured state, not only in prompts.
6. Use retrieval before large-context prompting.
7. Separate reasoning from deterministic validation and external actions.
8. Treat performance learning as evidence/hypothesis updates before considering custom training.
9. Only train task-specific models after enough high-quality proprietary labels exist.
10. Human Review and policy boundaries remain independent from model confidence.


## Communication governance

Brand communication is governed by the binding rules in `docs/COMMUNICATION_DNA.md`.

Communication DNA is not prompt-only context. HARD brand rules must be validated deterministically where possible, soft style must pass Brand Fit evaluation, and violating outputs must be corrected or blocked before becoming acceptable Review candidates.
