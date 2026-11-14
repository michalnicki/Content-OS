# UI Rewrite Phase 1 — CSS audit

Updated: 2026-11-11

## Dashboard loading order before Phase 1

1. `styles.css` — legacy base, theme variables, feature styles and several later shell patches.
2. `facebook-history.css` — screen-specific history styles.
3. `production.css` — Production screen.
4. `identities.css` — Character Library.
5. `review.css` — Review screen.
6. `product-ui.css` — product/Ads styles plus a legacy shell override block using `!important`.
7. `showcase.css` — legacy/showcase modules.
8. `first-use.css` — composer and onboarding interactions.
9. `ui-shell.css` — previous shell presentation layer.
10. `ui-interactions.css` — modal, Brand and interaction overrides.
11. `command-center.css` — Command Center screen.
12. `operator-ui.css` — final operator overrides spanning shell and feature screens.

The same shell selectors (`.shell`, `.sidebar`, `.topbar`, `.mobile-nav`) were defined in
multiple layers. `product-ui.css` and `operator-ui.css` then established precedence through
late loading and `!important` rules.

## Phase 1 isolation

`ui-foundations.css` and `app-shell.css` load immediately after the legacy base file and
before screen-specific styles. The new shell uses a separate `app-*` namespace, so later
legacy selectors do not define its layout. `ui-shell.css` is no longer loaded. Existing
feature styles remain available while their screens await dedicated rewrite phases.

Semantic tokens map the existing theme variables into surface, text, border, action, state
and focus roles. The AppShell consumes only those semantic roles. Current themes therefore
continue to work without making any reference palette a layout dependency.

Phase 1 adds zero `!important` rules. Legacy override debt remains documented for retirement
as screens migrate; it is not copied into the new shell architecture.
