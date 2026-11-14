# Content OS — autonomous editorial system · active development

Lokalny, wieloprofilowy system do autonomicznego researchu, planowania, produkcji, selekcji, review, publikacji i analizy treści.

## Co działa

- profile: Michał, Modelka AI, Kulinarny, Publicystyka
- Review / Content / wizualny Calendar / Library / Analytics / Integracje
- skanowanie lokalnych folderów, deduplikacja SHA-256, miniatury
- lokalny planner/copy/vision/embeddings przez OpenAI-compatible API (np. LM Studio), OpenAI opcjonalnie
- osobna historia i prompt stylu dla każdego profilu
- panel statusów i testów integracji
- trwałe Session/Job Queue, research providers, Strategy Engine, Session Planner, Media Intelligence, AI Quality i scheduler
- warstwa publikacji `publish(post)`: asset -> R2 -> adapter platformy
- per-profile konfiguracja kont Meta/TikTok w `secrets/accounts.json`

## Fundament API

### OpenAI
- Copy Studio
- Vision / QA / scoring / klasyfikacja przez skonfigurowane modele
- konfiguracja przez `OPENAI_API_KEY`

### Google Drive
- OAuth Desktop App
- upload masterów i zaakceptowanych assetów
- `secrets/google_drive_credentials.json`
- autoryzacja dostępna z panelu Integracje

### Meta
- Instagram Professional: photo / carousel / reel
- Facebook Page: text / photo
- konta przypisywane per profil w `secrets/accounts.json`

**Uwaga:** oficjalna automatyzacja Facebooka dotyczy Stron, nie zwykłego prywatnego profilu użytkownika.

### TikTok Content Posting API
- Direct Post video
- Direct Post photo
- pobieranie statusu publikacji
- konta przypisywane per profil

W trybie testowym nieaudytowana aplikacja TikTok ma ograniczenia widoczności. Dla `PULL_FROM_URL`/zdjęć TikTok wymaga URL z zaakceptowanej/zweryfikowanej domeny.

### Cloudflare R2
- S3-compatible storage
- publishing cache
- presigned URLs
- opcjonalny publiczny/custom domain przez `R2_PUBLIC_BASE_URL`

### Telegram
- bot
- wysyłanie alertów/podsumowań
- fundament pod approve/reject z telefonu

### ComfyUI
- wspólny lokalny / zdalny silnik generacji dla Content OS
- health check przez `COMFYUI_URL`
- workflow templates w `workflows/comfyui/<template_id>.json`
- wysyłanie workflow do kolejki `/prompt`
- monitoring przez `/history/{prompt_id}`
- pobieranie outputów przez `/view`
- automatyczny import wyników do Library jako `source=comfyui`
- istniejący stały workflow modelki pozostaje wspierany jako legacy path

Pierwszy test:
1. uruchom ComfyUI na `127.0.0.1:8188`;
2. wyeksportuj workflow przez **Save (API Format)**;
3. zapisz go jako np. `workflows/comfyui/social_image.json`;
4. zamień pola wejściowe na tokeny `{{POSITIVE_PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`, `{{WIDTH}}`, `{{HEIGHT}}` i `{{FILENAME_PREFIX}}`;
5. w Content OS otwórz **System → Połączenia → ComfyUI Generation Engine**;
6. przetestuj połączenie, wybierz workflow, wpisz prompt i kliknij **Generuj w ComfyUI**;
7. po zakończeniu kliknij **Zbierz do Library**.

Pełny kontrakt workflow: `workflows/comfyui/README.md`.

## Start Windows

Pierwsze przygotowanie:
1. `setup_windows.bat`
2. skonfiguruj modele i integracje w `.env`

Codzienny start:
1. uruchom `start_all_windows.bat`
2. launcher sprawdzi/uruchomi LM Studio server, ComfyUI i Content OS
3. przeglądarka otworzy się dopiero po potwierdzeniu gotowości usług

Jeżeli ComfyUI nie jest w typowej lokalizacji, ustaw raz:
`CONTENT_OS_COMFYUI_ROOT=C:\\sciezka\\do\\ComfyUI_windows_portable`

Zaawansowane override:
- `CONTENT_OS_COMFYUI_START_CMD`
- `CONTENT_OS_LMSTUDIO_START_CMD`

Stare `start_windows.bat` nadal uruchamia wyłącznie backend Content OS i pozostaje dostępne do diagnostyki/developmentu.

## Aktualizacje przez GitHub

Repozytorium: `https://github.com/michalnicki/Content-OS`

Po jednorazowym sklonowaniu repo nie trzeba pobierać kolejnych ZIP-ów.

```text
git clone https://github.com/michalnicki/Content-OS.git
```

Potem aktualizacja sprowadza się do uruchomienia:

```text
update_windows.bat
```

Updater robi `git pull --ff-only` i odświeża zależności Pythona. Nie dotyka `.env`, lokalnej bazy ani plików z tokenami w `secrets/`, bo są wykluczone z repozytorium.

## Konfiguracja API

Uruchom:

```text
configure_integrations.bat
```

Otworzy:
- `.env` dla usług globalnych,
- `secrets/accounts.json` dla kont social poszczególnych profili,
- katalog `secrets/` dla OAuth Google.

### Google Drive

1. W Google Cloud włącz Drive API.
2. Utwórz OAuth Client typu **Desktop app**.
3. Pobraną konfigurację zapisz jako:
   `secrets/google_drive_credentials.json`
4. W Content OS -> **Integracje** kliknij **Autoryzuj** przy Google Drive.

### Konta social

Przykład `secrets/accounts.json`:

```json
{
  "michal": {
    "meta": {
      "access_token": "...",
      "page_id": "...",
      "ig_user_id": "..."
    },
    "tiktok": {
      "access_token": "...",
      "open_id": "..."
    }
  }
}
```

Sekrety są ignorowane przez Git i nie są wysyłane do frontendu.

## Ważna architektura

Globalne integracje:
- OpenAI
- Google Drive
- R2
- Telegram
- ComfyUI

Per profil:
- Instagram / Facebook Page (Meta)
- TikTok

Dzięki temu Michał, Modelka, Kulinarny i Publicystyka mogą mieć całkowicie różne konta, ale korzystać z jednego backendu i dashboardu.

## Co jeszcze przed stabilnym V1

- lokalny test E2E całego pipeline'u na realnej bibliotece i RTX 5080
- weryfikacja publikacji Meta na koncie testowym przed włączeniem autopublishing
- lokalna walidacja jednego pełnego AI-model cycle na RTX 5080 i finalnym workflow ComfyUI
- realny test jakości wybranego planner/Vision/embedding modelu na własnym archiwum
- końcowe strojenie progów Quality Gate i eksperymentów częstotliwości na rzeczywistych danych
- OAuth Meta/TikTok z dashboardu zamiast ręcznej konfiguracji tokenów
- mocniejsza analiza wideo niż pojedynczy poster frame
- migracja bazy dopiero gdy realna równoległość uzasadni odejście od SQLite

Pełna kolejność: `docs/EXECUTION_PLAN.md`.


## Autonomia

Po skonfigurowaniu lokalnych modeli można włączyć:
`CONTENT_OS_AUTONOMY_ENABLED=true`.

Worker:
1. pobiera własne statystyki i research,
2. buduje strategię oraz częstotliwość,
3. tworzy miesięczne sloty,
4. Creative Planner zamienia abstrakcyjne tematy na konkretne wizualne briefy,
5. indeksuje Vision/embeddings,
6. dobiera media albo dzieli modelkę na kontrolowane generation sessions i wysyła je do jednego stałego workflow ComfyUI,
7. przepuszcza wynik przez AI Quality, w tym generative anatomy/artifact QA,
8. pisze copy na podstawie finalnych mediów + research provenance,
9. wystawia maksymalnie trzy warianty do Review.

Rolling replenishment pilnuje minimalnego pokrycia kalendarza. Autopublishing jest osobnym przełącznikiem i domyślnie pozostaje wyłączony do testu E2E.

### Research

Źródła są wymienne i normalizowane do `ResearchSignal`. Obecnie obsługiwane lub przygotowane:
- kalendarz polskich świąt,
- własne wyniki Instagram/Facebook,
- Brave News Search (opcjonalny klucz),
- SerpApi Google Trends (opcjonalny klucz),
- GDELT news momentum jako publiczny fallback bez klucza,
- Reddit Data API po zatwierdzeniu dostępu,
- publiczne discovery Reddit/TikTok przez Brave Search z obniżonym confidence,
- oficjalne Google Trends alpha / TikTok Research jako gated providers.

### Stały workflow ComfyUI

Profil modelki AI używa jednego workflow API wskazanego przez `COMFYUI_MODEL_WORKFLOW_FILE`.
Content OS nie przebudowuje grafu. Podmienia wyłącznie przygotowane sloty promptów/seed/prefix. Długi cykl dzieli na ograniczone generation sessions; każda session ma jedno wywołanie Prompt Agenta, nigdy jedno wywołanie LLM na zdjęcie.


## Development z Codex Cloud

Repo ma teraz wydzielony workflow developerski:

- `main` — stabilna wersja,
- `dev` — integracja zmian,
- `feature/*` — pojedyncze zadania Codexa.

Najważniejsze pliki:
- `AGENTS.md` — wiążące zasady pracy dla Codexa,
- `docs/CODEX_WORKFLOW.md` — setup i workflow cloud/mobile,
- `docs/PROVIDER_CONNECTIONS.md` — tenant-safe kontrakt połączeń i OAuth state,
- `scripts/codex_setup.sh` — przygotowanie środowiska,
- `scripts/codex_check.sh` — pełna walidacja kodu,
- `scripts/codex_preview.sh` — bezpieczny preview na porcie 8000,
- `scripts/ui_smoke.py` — realny test Chromium desktop + mobile,
- `render.yaml` — blueprint chronionego preview dostępnego z telefonu.

Zmiany UI nie są uznawane za zakończone wyłącznie na podstawie poprawnej składni. CI uruchamia prawdziwą przeglądarkę, sprawdza layout desktop/mobile, błędy konsoli i zapisuje screenshoty jako artefakty.

Lokalny Windows + RTX pozostaje środowiskiem produkcyjnym dla ComfyUI, LM Studio i realnych mediów.
