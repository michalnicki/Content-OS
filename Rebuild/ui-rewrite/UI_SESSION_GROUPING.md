# UI Rewrite execution note — session grouping

Updated: 2026-11-11

The numbered phases in `docs/ui/UI_IMPLEMENTATION_PLAN.md` are **scope/acceptance boundaries**, not a requirement to consume one Codex session or one weekly usage allocation per phase.

To conserve Codex usage, multiple phases may be executed in one session/branch when:
- they remain separate checkpoints;
- each has its own validation;
- each is committed separately;
- the agent does not work on them in parallel;
- one phase's failure does not trigger unrelated changes in another.

Current recommended grouping after Phase 2:

### Wave 2
- Content Run
- Review
- Library

### Later wave
- Calendar / Planner
- Brand
- Integrations
- Settings
- Analytics
- final legacy retirement
- theme round

The exact later grouping may change based on complexity and available Codex budget.
