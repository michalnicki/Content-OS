# Content OS — Business Signals future extension

Status: non-blocking exploration.  
This document records a future product direction and does **not** change the current Content OS roadmap or implementation priorities.

## Principle

Content OS may understand signals from the wider business, but it should not become the system of record for the whole business.

The product remains a marketing/content operating system.

External systems keep ownership of their native domains:
- inventory / ERP / WMS;
- CRM;
- project management;
- finance/accounting;
- calendars and meetings;
- e-commerce/order systems.

Content OS may consume selected events from those systems and convert them into marketing decisions.

Canonical future pattern:

Business event
-> normalized BusinessSignal
-> marketing relevance / confidence
-> proposed content or campaign action
-> Human Review when appropriate
-> Calendar / production / distribution
-> measured outcome
-> performance memory.

## Examples

Useful marketing-adjacent signals:
- product.restocked;
- inventory.low;
- product.price_changed;
- sales.velocity_spike;
- event.created;
- project.completed;
- new_service_launched;
- customer_case_completed;
- seasonal_deadline_approaching.

Example:

WooCommerce reports that a product has 5 units left.

Content OS may:
1. check whether the product is strategically relevant;
2. inspect recent posting frequency and performance;
3. find suitable assets in Library;
4. propose a Story / Reel / post such as "ostatnie sztuki";
5. send the proposal through Review;
6. schedule it if approved.

Content OS does **not** manage the inventory itself.

Another example:

ClickUp marks a customer project as completed.

Content OS may propose:
- case study;
- before/after carousel;
- BTS Reel;
- LinkedIn project summary.

It does not become the project-management or employee time-tracking system.

## Product boundary

Fits Content OS:
- read-only sales/product/inventory context used to make marketing decisions;
- launch/restock/low-stock/event/project-complete triggers;
- meeting/transcript facts that materially change content strategy;
- CRM signals relevant to marketing;
- marketing and campaign budgets;
- content/creative capacity signals when they affect deliverability.

Does not become core Content OS responsibility:
- accounting;
- full company budgeting;
- payroll / HR;
- employee time tracking;
- warehouse operations;
- order fulfilment;
- general project management;
- company-wide meeting management.

Those areas may later belong to a separate business/CEO operating system sharing platform infrastructure.

## Architecture direction

Prefer an event/connector boundary rather than importing entire external systems.

Possible normalized object:

BusinessSignal
- workspace_id;
- profile / brand scope;
- source;
- event_type;
- entity_type / entity_id;
- observed_at;
- payload / summary;
- confidence;
- marketing_relevance;
- provenance;
- expiry / freshness.

Potential future connectors:
- Shopify;
- WooCommerce;
- ERP/WMS;
- CRM;
- ClickUp;
- Google Calendar;
- Notion;
- POS;
- analytics / commerce platforms.

## Non-goal

Do not turn Content OS into an ERP, CRM, HR suite or generic CEO dashboard.

The value is:

**Business signal -> marketing decision -> content -> result.**

This extension should only be implemented after the core autonomous content loop is proven end-to-end.
