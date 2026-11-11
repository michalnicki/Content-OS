# Integrations — approved A hub -> C detail implementation reference

Status: APPROVED / binding for Phase 8
Updated: 2026-11-11

Approved direction: **A hub, C after entering an integration**

## Product role

Integrations is the commercial connection surface for external services and provider capabilities.

Normal customers should understand:
- what is connected;
- what account/resource is connected;
- whether attention is required;
- what capability is available;
- how to connect/reconnect/disconnect safely.

They should not be exposed to provider implementation details by default.

## Existing canonical implementation

Preserve the current durable route `#/integrations`, which currently maps to the canonical Settings view with `systemTarget=connections`.

Reuse existing state/APIs:
- `/api/integrations`;
- `/api/provider-connections`;
- readiness;
- system health where relevant;
- publication reconciliation state;
- existing provider connection/secret-store boundaries.

Do not create another Integrations store merely to make a new page.

## A: Connections Hub

Default hub:
- clear page title and one obvious Connect/Add action where supported;
- integration cards/rows grouped by useful category;
- provider logo/name;
- status;
- connected account/resource;
- concise capabilities;
- attention/reconnect state;
- last meaningful error only when actionable.

Avoid equal-weight technical cards for readiness/runtime configuration.

## C: Integration detail

After selecting an integration:
- account/resource identity;
- connection status;
- permissions/capabilities;
- safe enable/disable or reconnect actions;
- platform-specific options;
- relevant publishing/read capabilities;
- destructive actions clearly separated.

Advanced/Developer:
- raw provider diagnostics;
- technical IDs where useful;
- low-level error payloads;
- configuration-only flags.

Never expose secrets/tokens.

## Commercial OAuth rule

Normal SaaS UX must not require the customer to:
- create a Meta developer app;
- paste App ID/App Secret;
- manage raw provider credentials.

BYOK/developer configuration remains Advanced/future enterprise/self-hosted behavior only.

## Publication ambiguity

Existing UNKNOWN/ambiguous publication reconciliation is a safety workflow, not normal connection configuration.

Keep it accessible when present, but do not let it dominate the hub when there is no unresolved ambiguity.

## Mobile

- cards/list stack cleanly;
- integration detail opens as full contextual page/sheet;
- connect/reconnect actions remain obvious;
- raw diagnostic information stays collapsed.

## Acceptance

- `#/integrations` remains durable across refresh/back-forward;
- hub and detail are visually distinct;
- status/account/capabilities readable at a glance;
- no raw credentials;
- provider safety and tenant isolation unchanged.
