# Content OS — Communication DNA and Copy Governance

Status: binding product and architecture rule.

## Goal

A customer who spends time defining their communication style must be able to trust that Content OS will actually enforce it.

Brand communication rules are not optional prompt context.

They are a durable contract checked before content reaches Human Review or publication.

## Communication DNA

Communication DNA belongs to Brand Brain and should include:

### Explicit rules
- tone / formality;
- sentence length preference;
- humour level;
- emoji policy;
- CTA style;
- vocabulary preferences;
- forbidden words / phrases;
- required disclaimers;
- hashtag policy;
- preferred hook patterns;
- prohibited communication patterns.

### Examples
- customer-supplied copy;
- approved Content OS outputs;
- manually selected references from the global Copy Library;
- generated examples explicitly approved by the customer.

### Negative memory
- rejected outputs;
- recurring edits;
- disliked phrases;
- disliked CTA patterns;
- unwanted stylistic habits;
- operator/client comments.

### Performance memory
- successful hooks;
- successful structures;
- high-performing content styles;
- format/platform-specific observations.

## Three onboarding paths

The customer should be able to build Communication DNA in three ways.

### 1. Own copy

Import or paste:
- social posts;
- website copy;
- newsletters;
- product descriptions;
- campaign copy;
- brand manifesto;
- other owned communication.

Content OS analyses the material and proposes a structured style profile.

The raw archive remains retrievable, but it is not injected wholesale into every prompt.

### 2. Choose from Copy Library

Content OS maintains a library of communication profiles and copy patterns.

Examples:
- Expert without corporate tone;
- Premium concise;
- Lifestyle editorial;
- Direct sales;
- Warm local brand;
- Bold / provocative;
- Educational;
- Founder voice;
- Storytelling.

The user sees real example outputs, selects what fits, and can blend or modify the profile.

The library is a reference system, not a repository for copying third-party text.

### 3. Generate communication directions

The customer answers a small structured questionnaire.

Content OS produces several communication directions, each with example outputs.

The customer approves or edits one direction before it becomes Communication DNA.

## Memory hierarchy

Do not send the full communication archive to the LLM.

Use hierarchical retrieval.

### L1 — always-on compact profile

A concise structured Communication DNA summary.

Example:

- direct / warm / expert;
- formality 2/5;
- humour 3/5;
- short sentences;
- soft CTA;
- max 1 emoji;
- no corporate clichés;
- preferred hooks: problem / curiosity.

This should remain small enough to include in most copy tasks.

### L2 — dynamic retrieval

For each task, retrieve only the most relevant approved examples and negative examples.

Retrieval should consider:
- theme;
- platform;
- content format;
- campaign objective;
- funnel stage;
- recency;
- historical performance;
- semantic similarity.

### L3 — archive analysis

Use the full archive only for dedicated analysis tasks, for example:
- communication evolution;
- large brand audit;
- rebuilding Communication DNA.

## Rule classes

Communication rules should be explicitly classified.

### HARD

Must never be violated.

Examples:
- forbidden phrase;
- required legal disclaimer;
- max emoji count;
- prohibited claim;
- prohibited competitor mention;
- required language;
- maximum caption length.

Violation result: **BLOCK**.

### STRONG

Expected default, but may have controlled exceptions.

Examples:
- short sentences;
- soft CTA;
- preferred level of formality;
- typical paragraph structure.

Violation result: lower Brand Fit score and trigger rewrite when threshold is missed.

### PREFERENCE

Soft stylistic preference.

Examples:
- storytelling;
- question-based hooks;
- light humour;
- preferred rhythm.

These influence generation and ranking but should not create brittle copy.

## Generation pipeline

Canonical copy pipeline:

Content brief
+ Communication DNA
+ Campaign context
+ platform constraints
+ retrieved approved examples
+ relevant negative memory
+ performance memory
-> Copy Generator
-> deterministic validation
-> Brand Fit evaluation
-> similarity / style checks
-> PASS / FIX / REJECT
-> Human Review.

The LLM is not the final authority.

## Deterministic validation

Where possible, rules should be enforced in normal code rather than by another model.

Examples:
- emoji_count <= limit;
- forbidden_phrases == 0;
- required_disclaimer == true;
- caption_length <= platform/profile limit;
- hashtag_count <= limit;
- language matches policy.

A generated output that fails a HARD deterministic rule must not enter Review as an acceptable candidate.

## Brand Fit evaluator

Soft communication properties require an evaluator.

Possible dimensions:
- tone fit;
- formality fit;
- sentence/rhythm fit;
- CTA fit;
- brand vocabulary fit;
- similarity to approved examples;
- unwanted generic-AI language;
- excessive sales pressure;
- consistency with platform style.

The evaluator may use:
- a separate model;
- a different system prompt;
- a future task-specific classifier/ranker.

Do not rely only on the generator to judge its own output.

## Automatic correction

When validation fails:

1. return exact violations to the generator;
2. request a targeted correction;
3. re-run validation;
4. if still below threshold, retry with another candidate or stronger model;
5. fail safely rather than silently showing obviously non-compliant copy.

Premium/cloud escalation may be used later when local generation repeatedly fails quality thresholds.

## Review learning

Human Review is durable learning data.

Actions such as:
- Approve;
- Reject;
- Edit;
- More like this;

should update Communication Memory.

Recurring manual edits should generate explicit proposed rule updates.

Example:

> "You removed emoji from 8 of the last 10 approved posts. Set emoji policy to NONE?"

Only an approved rule change should become HARD policy.

Do not silently infer permanent brand rules from one edit.

## Copy Taste Profile

Brand voice and operator preference are related but not identical.

Future architecture may represent:

Brand Communication DNA
+ Client preference
+ Operator Copy Taste
= final generation constraints.

This allows the same operator to preserve their quality standards without overwriting the customer's brand identity.

## Copy Library architecture

Separate:

### Global Copy Intelligence
- hook patterns;
- CTA structures;
- storytelling structures;
- educational frameworks;
- platform-specific copy patterns;
- reusable communication profiles.

### Profile Communication Memory
- customer-owned examples;
- approved outputs;
- rejected outputs;
- edit history;
- Communication DNA.

### Performance Memory
- actual outcomes for those patterns on that profile.

Global patterns teach Content OS how good communication can be structured.

Profile memory defines how this specific brand communicates.

Performance memory shows what actually works for this audience.

## Explainability

A reviewed copy candidate should eventually expose:

Brand Fit: 94/100

- PASS: no forbidden phrases;
- PASS: emoji policy;
- PASS: CTA matches policy;
- PASS: similar to approved examples;
- PASS: platform length;
- WARN: slightly more formal than profile median.

The customer should be able to see that onboarding choices materially influence output.

## Binding rules

1. Never treat Communication DNA as prompt-only guidance.
2. HARD rules are enforced before Review/publish.
3. Use deterministic checks wherever possible.
4. Use Brand Fit evaluation for soft rules.
5. Retrieve a small number of relevant examples instead of injecting the whole archive.
6. Preserve negative memory and recurring edits.
7. Do not automatically convert one user edit into a permanent rule.
8. A style-violating output should be corrected or blocked before the customer sees it as an acceptable candidate.
9. Raw third-party examples are references, not copy sources.
10. Communication governance remains independent of the underlying LLM/provider.
