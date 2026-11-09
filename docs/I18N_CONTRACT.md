# Frontend Internationalization Contract

Status: foundation active  
Updated: 2026-11-09

Content OS must not continue growing as a mixed Polish/English UI.

## Product direction

The frontend is intended to support at least:

- Polish (`pl`)
- English (`en`)
- German (`de`)
- French (`fr`)
- Spanish (`es`)

Additional locales may be added later without changing domain models.

## Current implementation state

`app/static/i18n.js` is the lightweight runtime foundation.

It provides:

- locale normalization;
- local preference storage in `localStorage`;
- fallback to Polish;
- translation lookup via stable keys;
- variable interpolation;
- runtime registration of additional dictionaries;
- a `contentos:localechange` browser event.

Do **not** expose a global language selector yet.

A language selector becomes user-facing only when the normal daily-workflow surfaces have complete translation-key coverage. A selector that translates only a few controls is worse than the current state.

## Binding rule for new frontend work

New product UI should not add new user-facing strings directly into JavaScript unless there is a concrete reason.

Prefer:

```js
ContentOSI18n.t('namespace.key')
```

or HTML elements that can later be bound to stable translation keys.

Avoid using the visible Polish/English phrase itself as the translation key.

Good:

`review.approve`

Bad:

`Zatwierdź`

## Migration order after current parallel Codex streams merge

1. shell / navigation / profile switcher;
2. Review;
3. Library;
4. Terminarz;
5. Analytics;
6. System / integrations;
7. onboarding;
8. experimental/demo surfaces.

Command Center must be built translation-first from the beginning.

## Locale ownership

UI locale is an operator preference.

It is **not** the same thing as:

- profile content language;
- audience language;
- Research language;
- Copy Agent output language;
- Brand Brain tone/language.

Those are separate product concepts.

Changing Content OS UI from Polish to French must not silently change generated content language for a profile.

## Backend/API errors

Long-term, backend/domain errors should expose stable machine-readable error codes plus structured details. Frontend-localized messages should then be selected from the error code.

Do not duplicate business logic by translating arbitrary backend exception strings with fragile string matching.

Existing backend messages can remain during migration.

## Formatting

Locale-sensitive UI should eventually use:

- `Intl.DateTimeFormat`;
- `Intl.NumberFormat`;
- locale-aware relative time where appropriate.

Do not hardcode `pl-PL` in new generic components. Existing code will be migrated incrementally.

## Fallback policy

If a translation key is missing:

1. requested locale;
2. Polish;
3. stable key as visible developer fallback.

Missing translations must not crash normal product workflows.

## Separation from the current milestone

The i18n foundation is UI infrastructure only.

It must not change:

- Content Run orchestration;
- Asset Intelligence queue behavior;
- publishing policy;
- Review approval semantics;
- provider state;
- workspace/profile isolation.

Full migration should happen after the two active Rolling Autonomy implementation streams are integrated to avoid unnecessary merge conflicts.
