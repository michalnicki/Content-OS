# Command Center: critical conversational advisor (V1 foundation)

Status: APPROVED DIRECTION — implementation checkpoint, 2026-11-13.
Canonical: `AGENTS.md`, `docs/CURRENT_MILESTONE.md`, `docs/ui/UI_REWRITE_SPEC_V2.md`.
This extends Command Center / existing content-run contract; no parallel engine or approval path.

## Intended behavior
- The operator talks naturally about goals, vague ideas, campaign concepts, evidence and production. The default action is **discuss**, never execute.
- The adviser challenges false assumptions, poor expected performance, brand mismatch, dubious statistics, unsupported trend claims, platform restrictions and legal/policy risk. It explains what is wrong, why, the evidence and a better alternative.
- Never treat operator assertions or model suggestions as authoritative facts; distinguish verified fact, inference, judgment and unknown. The assistant must also question *its own* recommendation when evidence does not support it.
- Ask the minimum materially needed clarification. When asked for "the hottest dish", do not invent a current winner: use dated/sourced scoped research (market, time, platform, audience) or state that evidence is unavailable.
- When permitted user choice conflicts with strategic advice, explain and respect it. Confirmed platform/legal violations are not merely a "not recommended" scenario; they are explicit restrictions. Uncertain issues remain "needs verification", not fabricated legal conclusions.
- Stronger model effort is appropriate for advice when justified by complexity/risk, but model size alone is not the safety gate; evaluate critical thinking and false positives with adversarial tests.

## Decision/safety boundaries
`DISCUSS -> RESEARCH/CLARIFY -> CHALLENGE/PROPOSE -> BRIEF READY -> explicit START CONTENT RUN -> REVIEW -> scheduling/publishing policy`

- Discussion may persist conversation and auditable warnings; it may not create ContentSession, PipelineJob, Post, provider schedule, or publish.
- Proposal/brief is editable and independently confirmed by the operator; no selection of additional profiles or identity by inference.
- Run creation uses existing `POST /api/content-runs` with canonical request-key idempotency.
- Provider writes remain OFF without explicit Review and destination policy. An acknowledgement may be logged, but **never overrides a confirmed prohibited provider action**.
- A confirmed Facebook contest participation rule requiring tags of friends is prohibited under Meta Pages/Groups/Events Promotions. Source: https://www.facebook.com/policies_center/pages_groups_events (checked 2026-11-13). Do not assume Instagram has identical text; recheck current applicable policies before enforcement decisions.
- Store user, Workspace, Profile, exact warning, rule/source version, explicit acknowledgement and time in canonical AuditEvent if/when acknowledgement is requested. Acknowledgement must be a distinct operator action, not inferred from normal conversational assent. Creating a *draft only* can remain possible while prohibited external writes stay blocked.
- Brand context and ResearchSignal are scoped to the authorized profile/workspace. ResearchSignal is evidence to review, not self-certifying proof of a trend. Do not leak other workspace context.
- Reuse canonical persisted ChatMessage history and existing language model adapter, with isolated adviser roles; never build a second job queue or browser-only conversation state.

## Acceptance gate for initial vertical slice
1. Profile authorization + Workspace isolation on history and submit, with no foreign messages.
2. Stored user/assistant messages survive request restart; existing legacy chat history is isolated.
3. A critical campaign concept prompts substantive scrutiny, not mere validation.
4. Vague/current trend request includes data freshness and truthful evidence limitations, not fabricated popularity.
5. Known Facebook friend-tag contest condition receives a visible *explicit policy violation* warning and a safer alternative; warning is auditable. No permission to schedule/publish is created.
6. Model outages are truthful errors; no fake conversational answers and no partially persisted invented reply.
7. Any advice or confirmation keeps Content Runs, Posts, Review approvals and provider write counts unchanged.
8. Real desktop and mobile UI shows conversation, prior turns, missing data, warnings and a separate explicit production action.
9. Quality evaluation eventually includes adversarial cases: user insists "I know better", dated conflicting research, misleading campaign claims, unsupported ROI, and policy ambiguity without overblocking.
10. This is a foundation, not a claim that research retrieval, rigorous legal verification, creative ranking or complete chat-to-brief execution is finished.
