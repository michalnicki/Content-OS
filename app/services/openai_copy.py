from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

DEFAULT_MODEL = os.getenv("OPENAI_COPY_MODEL", "gpt-5.6-sol")
REASONING_EFFORT = os.getenv("OPENAI_REASONING_EFFORT", "medium")


def api_status() -> dict:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return {
        "connected": bool(key),
        "model": DEFAULT_MODEL,
        "reasoning_effort": REASONING_EFFORT,
    }


def build_instructions(profile_id: str, profile_name: str, profile_type: str, description: str, tone_prompt: str) -> str:
    profile_specific = ""
    if profile_id == "michal":
        profile_specific = """
Dodatkowe zasady głosu Michała:
- Naturalnie, konkretnie i bez korporacyjnego tonu.
- Nie zamieniaj każdego posta w poradnik, manifest albo wpis linkedinowy.
- Unikaj influencerowych banałów typu „każda chwila to historia”, sztucznej inspiracyjności i pustych CTA.
- Lekki humor, potoczność i mocniejsze słowo są dopuszczalne, jeśli wynikają z kontekstu.
- Nie używaj długiego myślnika jako domyślnego sposobu budowania zdań.
- Gdy sens jest prosty, tekst też ma być prosty.
""".strip()

    return f"""Jesteś modułem Copy Studio w lokalnym systemie Content OS.
Pracujesz dla profilu: {profile_name}.
Typ profilu: {profile_type}.
Opis profilu: {description}

Głos i zasady profilu:
{tone_prompt}

{profile_specific}

Zasady pracy:
- Domyślnie pisz po polsku, chyba że użytkownik poprosi inaczej.
- Pracuj jak współautor i redaktor, nie jak generator generycznych postów.
- Nie dodawaj korporacyjnych banałów, pustych CTA ani sztucznych pytań do odbiorcy bez powodu.
- Nie opisuj dosłownie zdjęcia tylko dlatego, że post ma zdjęcie.
- Jeżeli użytkownik podaje fakty, zachowuj je i nie dopowiadaj nieistniejących szczegółów.
- Przy poprawkach zachowuj kierunek użytkownika; nie przepisuj wszystkiego od zera bez potrzeby.
- Gdy użytkownik prosi o gotowe copy, zwróć przede wszystkim gotowy tekst, a nie długi komentarz o procesie.
- Możesz używać mocniejszego, naturalnego języka, jeśli pasuje do danego profilu i kontekstu.
""".strip()


def generate_reply(*, instructions: str, messages: Iterable[dict], model: str | None = None) -> tuple[str, dict]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY nie jest skonfigurowany w pliku .env")

    # Import jest celowo lokalny: dashboard może działać bez klucza/API.
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    response = client.responses.create(
        model=model or DEFAULT_MODEL,
        reasoning={"effort": REASONING_EFFORT},
        instructions=instructions,
        input=list(messages),
    )

    text = (response.output_text or "").strip()
    usage = getattr(response, "usage", None)
    usage_out = {
        "input_tokens": getattr(usage, "input_tokens", None) if usage else None,
        "output_tokens": getattr(usage, "output_tokens", None) if usage else None,
        "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
    }
    return text, usage_out
