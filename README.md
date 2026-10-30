# Content OS — V0.3 integration foundation

Lokalny, wieloprofilowy system do zarządzania treściami i późniejszej automatycznej publikacji.

## Co działa

- profile: Michał, Modelka AI, Kulinarny, Publicystyka
- Dashboard / Content / Calendar / Library / Analytics / AI Chat / Integracje
- skanowanie lokalnych folderów, deduplikacja SHA-256, miniatury
- AI Chat / Copy Studio przez OpenAI Responses API
- osobna historia i prompt stylu dla każdego profilu
- panel statusów i testów integracji
- warstwa publikacji `publish(post)`: asset -> R2 -> adapter platformy
- per-profile konfiguracja kont Meta/TikTok w `secrets/accounts.json`

## Fundament API

### OpenAI
- Copy Studio
- później Vision / QA / scoring / klasyfikacja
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
- sprawdzenie lokalnego API
- wysyłanie workflow do kolejki `/prompt`
- źródło generacji dla modelki AI

## Start Windows

1. `setup_windows.bat`
2. `start_windows.bat`
3. `http://127.0.0.1:8000`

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

- OAuth Meta/TikTok z dashboardu zamiast ręcznego wklejania tokenów
- scheduler + retry + log publikacji
- Telegram inline approve/reject
- automatyczny upload zaakceptowanych masterów do Drive
- AI Vision i clustering archiwum
- zapis copy jako draft posta
- analytics i feedback loop
