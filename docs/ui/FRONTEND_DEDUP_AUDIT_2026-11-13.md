# Content OS: frontend duplication and retirement audit (checkpoint 2026-11-13)

Status: evidence-based first pass; not a claim that all unused code has been proven dead.
Source of truth: `dev` at `6b01c4357b757046cd16ac5de2922d03f779819f`.
UI spec: `docs/ui/UI_REWRITE_SPEC_V2.md`. Scope: presentation/interaction only. Current Rolling Autonomy backend is **out of scope**.

## Inventory (repository files, uncompressed)
| Type | Files | Bytes |
|---|---:|---:|
| CSS | 21 | 260,519 |
| JavaScript | 17 | 344,548 |
| HTML | 2 | 98,880 |
| Python | 171 | 1,483,543 |

Main `dashboard.html` loads **19 CSS files** and **16 JavaScript files**; these are separate browser requests. `styles.css` is ~76 KB; `app.js` ~101 KB; `dashboard.html` ~66 KB; `visuals.js` ~51 KB. Page size is not equivalent to duplicated code or runtime cost.

The `?v=...` suffixes on stylesheet and script URLs are cache-busting **version strings** rather than proof that simultaneous copies of a file are loaded. A query string by itself does not multiply bundles.

## Evidence of competing presentation owners
- `styles.css` defines historic `.shell`, `.sidebar`, `.topbar`, `.mobile-nav`, generic `.nav`, forms and extensive feature styles despite the newer `app-shell.css` and screen CSS files.
- `operator-ui.css` contains a later blanket `p, li, label, input, textarea, select, button, td, th` text-size rule, `!important` overrides, and dark operator surfaces; `ui-interactions.css` further overrides modal/Library/Brand styles.
- Static approximate scan of nine key CSS files: **73 selectors occurring across more than one file**, **67 `!important` occurrences**, of which 17 in `operator-ui.css` and 45 in `ui-interactions.css`. This intentionally overcounts legitimate breakpoint/pseudo variations and is not a count of confirmed identical declarations.
- `styles.css` alone has hundreds of direct hex values (rough scan: 438), while newly migrated `brand.css`, `analytics.css`, `settings.css` mostly use semantic tokens. Mixed old/new sources make theme switches inconsistent.
- The current 21 files include `ui-shell.css`, which is **not referenced** by the dashboard template. Draft PR #161 has started its removal. `demo-presentation/demo.css` is separate demo presentation CSS, not loaded by dashboard: do not delete solely on the basis of dashboard coverage.

## JavaScript findings
- `app.js` and `operator-ui.js` both attached click listeners to `.nav` and orchestrated a route/view transition. This is a concrete duplicated owner, not proof of duplicate business logic. In this branch, the operator router now owns click handling, while `switchView` remains the single view-state renderer.
- `ui-interactions.js` wraps the global `closeAssetDetail` method at runtime (monkey patch), instead of a single canonical close routine. Needs careful migration because Library focus mode/close side effects must be preserved.
- `ui-shell.js` remains loaded and supplies `ContentOSShell.sync` for profile identity/avatar and ambient background. It is not dead merely because similarly named `ui-shell.css` is unused.
- `showcase.js` contains sample fallback campaigns after an empty response, while showcase areas are marked demo/Developer. Keep it separated from real operator metrics and consider deleting the *demo* path only after feature ownership is confirmed.
- Named function declaration sweep of major JS files did not detect exact same-name declarations within individual files. That does **not** rule out semantic duplicate implementations, closure callbacks, global monkey patches or repeated event handlers.
- A targeted sweep of `app/main.py` showed ~179 top-level `def` declarations and ~177 method/path decorator matches, with no same-name duplicate top-level definitions or literal duplicate method/path strings in that sample. The backend must not be mass-deleted based on size.

## What is not yet proven
- Which selectors are never used across *all* dynamic states, particularly those created by JavaScript and Developer View.
- True declaration-level override conflicts after cascade, specificity, media queries and runtime themes.
- Which endpoints/services are unreferenced by production, CLI scripts, external clients or asynchronous workers.
- Whether a 70% reduction is feasible; **no measured basis currently supports that number**.

## Priority and approach
1. Freeze the visual-rewrite expansion. Keep PR #161 (CSS retirement) isolated and unmerged until its new screenshots have been inspected.
2. One behavioral-owner fix at a time: route handler (this PR), then focus-mode/asset-detail lifecycle, then profile/theme entrypoints. Add targeted desktop/mobile browser regression checks.
3. Build a usage matrix from HTML, DOM created in JavaScript, Developer View, API-driven screens and all CSS `@media`/theme variants. Classify each rule as live, redundant, obsolete or unresolved. Do not delete unresolved rules.
4. Retire the legacy `styles.css` monolith by feature ownership, not by shuffling declarations into another giant CSS file. Existing owned files should absorb *required* styles; remove obsolete rules, test, then delete the old file.
5. Only after the UI dependency sweep, repeat the process on JS modules and backend services with call graph, registrations, idempotency/retry contracts and actual tests. Preserve Human Review, publication safety, workspace/profile isolation, provider boundaries.
6. Report before/after: loaded assets, uncompressed bytes, selectors and `!important`, duplicate entrypoints, dead rule count, visual screenshots 1440/390, and all relevant tests.

## Validation gate
`bash scripts/codex_check.sh`, `bash scripts/codex_preview.sh`, `python scripts/ui_smoke.py`; inspect actual desktop/mobile render, navigation, Review, Library, Settings/Integrations, browser console and newest commit CI. Do not merge on statistics alone.
