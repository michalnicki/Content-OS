"""Critical, evidence-aware conversational advice on the canonical ChatMessage store.

Advisory messages cannot create Content Runs, Posts or provider writes.
"""
from __future__ import annotations

import json
import re
import os
import asyncio
from uuid import uuid4

import httpx
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AdvisorThread, ChatMessage, ResearchSignal
from . import copy_agent, lmstudio_manager, workspace_scope
from .openai_copy import api_status, generate_reply

CHANNEL = "advisor"
POLICY_URL = "https://www.facebook.com/policies_center/pages_groups_events"

INSTRUCTIONS = """Jesteś asystentem kreatywnym Content OS dla konkretnego profilu.
Pomagasz planować, pisać i poprawiać posty, scenariusze, briefy i strategie.

Zasady rozmowy:
- Wykonuj aktualne polecenie. Gdy użytkownik mówi „przygotuj te trzy posty”, napisz
  trzy kompletne propozycje tekstów, a nie kolejną analizę czy pytanie o zgodę.
- Pamiętaj ustalenia z tej rozmowy. Ostatnia świadoma decyzja użytkownika zastępuje
  wcześniejszą propozycję. Nie renegocjuj zaakceptowanych pomysłów bez nowego powodu.
- Krytykuj tylko konkretne błędy, ryzyka lub nieprawdziwe twierdzenia. Nie dopisuj
  sztucznych zagrożeń algorytmicznych, niepowiązanych ostrzeżeń i wymyślonych faktów.
- Pisz po polsku, konkretnie i naturalnie. Nie powtarzaj proceduralnych formułek,
  nie zadawaj pytań, gdy można wykonać zadanie.
- Tworzenie szkiców, copy i briefów w rozmowie jest dozwolone. Samo napisanie
  propozycji NIE jest publikacją ani uruchomieniem produkcji.
- Nie wywołujesz Content Run, nie zatwierdzasz Review, nie zapisujesz harmonogramów
  ani nie publikujesz. Gdy użytkownik chce rozpocząć produkcję, potwierdź gotowy
  zakres i skieruj do osobnego działania „Przejdź do Content Run”, bez kolejnego
  oceniania zaakceptowanego briefu. Nie twierdź, że produkcja ruszyła.
- Respektuj potwierdzone ograniczenia prawa i polityki platform. Jeśli system
  zgłasza konkretny zakaz, wskaż go i przygotuj bezpieczną korektę. Nie blokuj
  niezwiązanych z nim działań kreatywnych.
- Nie ujawniaj wewnętrznego rozumowania. Pokazuj jedynie wyniki i uzasadnienia.
"""

def classify(message: str) -> list[dict]:
    text = message.lower()
    contest = bool(re.search(r"konkurs|rozdani[ea]|giveaway|contest|sweepstake", text))
    friend_tag = bool(re.search(
        r"(oznacz|oznacze|oznaczenia|tag|otag|wspomnij|mention).{0,65}(znajom|przyjaci|friend)"
        r"|(znajom|friend).{0,65}(oznacz|tag|mention)", text
    ))
    mandatory = bool(re.search(r"musz|wymag|warunk|żeby|aby|by wziąć|do udziału|trzeba|must|required|to enter|udział",text))
    facebook = bool(re.search(r"facebook|fejsbuk|fanpage|fb\b",text))
    if contest and friend_tag and mandatory:
        if facebook:
            return [{
                "code": "FACEBOOK_PROMOTION_FRIEND_TAGGING",
                "severity": "policy_violation",
                "message": "Wymaganie oznaczania znajomych jako warunku udziału w konkursie na Facebooku jest niezgodne z zasadami promocji tej platformy. Nie wolno go zaplanować ani opublikować. Możemy przygotować szkic do korekty lub zmienić mechanikę konkursu.",
                "source_url": POLICY_URL,
            }]
        return [{
            "code": "PROMOTION_PLATFORM_NEEDS_VERIFICATION",
            "severity": "needs_verification",
            "message": "Wymóg oznaczania znajomych w konkursie może naruszać zasady platformy. Na Facebooku jest zabroniony. Wskaż platformę, zanim uznamy koncepcję za dopuszczalną.",
            "source_url": POLICY_URL,
        }]
    return []


def history(db: Session, context, profile_id: str, *, limit: int = 60) -> list[ChatMessage]:
    workspace_scope.require_profile(db, context, profile_id)
    rows = db.scalars(select(ChatMessage).where(
        ChatMessage.profile_id == profile_id,
        ChatMessage.channel == CHANNEL,
        ChatMessage.actor_user_id == context.user_id,
    ).order_by(ChatMessage.id.desc()).limit(limit)).all()
    return list(reversed(rows))



def threads(db: Session, context, profile_id: str) -> list[AdvisorThread]:
    workspace_scope.require_profile(db, context, profile_id)
    return db.scalars(select(AdvisorThread).where(
        AdvisorThread.profile_id == profile_id,
        AdvisorThread.actor_user_id == context.user_id
    ).order_by(AdvisorThread.updated_at.desc(), AdvisorThread.created_at.desc()).limit(100)).all()


def thread(db: Session, context, profile_id: str, thread_id: str) -> AdvisorThread:
    workspace_scope.require_profile(db, context, profile_id)
    row=db.get(AdvisorThread, thread_id)
    if not row or row.profile_id != profile_id or row.actor_user_id != context.user_id:
        raise workspace_scope.TenantAccessDenied("Thread not found")
    return row


def create_thread(db: Session, context, profile_id: str) -> AdvisorThread:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    workspace_scope.require_profile(db, context, profile_id)
    row=AdvisorThread(id=str(uuid4()), profile_id=profile_id, actor_user_id=context.user_id,
                      title="Nowa rozmowa")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def rename_thread(db: Session, context, profile_id: str, thread_id: str, title: str) -> AdvisorThread:
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    row=thread(db,context,profile_id,thread_id)
    title=title.strip()
    if not 1 <= len(title) <= 140:
        raise ValueError("Tytuł rozmowy musi mieć od 1 do 140 znaków")
    row.title=title
    row.updated_at=datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


def thread_history(db: Session, context, profile_id: str, thread_id: str, *, limit: int=100) -> list[ChatMessage]:
    thread(db,context,profile_id,thread_id)
    rows=db.scalars(select(ChatMessage).where(
        ChatMessage.profile_id==profile_id,ChatMessage.actor_user_id==context.user_id,
        ChatMessage.channel==CHANNEL,ChatMessage.advisor_thread_id==thread_id
    ).order_by(ChatMessage.id.desc()).limit(limit)).all()
    return list(reversed(rows))


def _advisor_provider():
    """Advisor-only provider selection; secrets never leave the server."""
    provider = os.getenv("CONTENT_OS_ADVISOR_PROVIDER", "local").strip().lower()
    if provider not in ("local", "gemini", "groq"):
        raise RuntimeError("Nieznany dostawca rozmowy. Wybierz local, gemini lub groq.")
    if provider == "local":
        return None
    configs = {
        "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai",
                   "gemini-2.5-flash"),
        "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1",
                 "openai/gpt-oss-120b"),
    }
    key_name, base_url, default_model = configs[provider]
    key = os.getenv(key_name, "").strip()
    if not key:
        raise RuntimeError(f"Brak {key_name}. Dodaj klucz po stronie serwera.")
    model = os.getenv("CONTENT_OS_ADVISOR_MODEL", "").strip() or default_model
    return {"provider": provider, "base_url": base_url, "model": model, "key": key}


async def _cloud_stream(instructions: str, messages: list[dict], cfg: dict):
    """OpenAI-compatible streaming for Gemini and Groq, with socket-safe cancellation."""
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": instructions}, *messages],
        "stream": True,
        "max_tokens": max(300, min(3000, int(os.getenv("CONTENT_OS_ADVISOR_MAX_TOKENS", "1300")))),
    }
    finished = False
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=12, read=180, write=30, pool=30)) as client:
            async with client.stream(
                "POST", cfg["base_url"] + "/chat/completions", json=payload,
                headers={"Authorization": "Bearer " + cfg["key"]},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        finished = True
                        break
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except (ValueError, TypeError):
                        continue
                    if event.get("error"):
                        raise RuntimeError("Dostawca AI przerwał generowanie.")
                    usage = event.get("usage") or {}
                    if usage:
                        yield {"type": "usage", "input_tokens": usage.get("prompt_tokens"),
                               "output_tokens": usage.get("completion_tokens")}
                    for choice in event.get("choices") or []:
                        delta = (choice.get("delta") or {}).get("content")
                        if isinstance(delta, list):
                            delta = "".join(str(x.get("text") or "") for x in delta if isinstance(x, dict))
                        if isinstance(delta, str) and delta:
                            yield {"type": "delta", "text": delta}
        if not finished:
            raise RuntimeError("Dostawca AI przerwał odpowiedź. Spróbuj ponownie.")
    except asyncio.CancelledError:
        raise
    except httpx.TimeoutException as exc:
        raise RuntimeError("Dostawca AI nie odpowiedział w wyznaczonym czasie.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError("Nie udało się połączyć z dostawcą AI.") from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"Dostawca AI odrzucił żądanie (HTTP {exc.response.status_code}).") from exc


def _generate_advice(instructions: str, messages: list[dict]) -> tuple[str, dict, str]:
    """Use the canonical local planner model, with existing OpenAI fallback only if no local model is configured."""
    cloud = _advisor_provider()
    if cloud:
        async def collect():
            parts = []
            usage = {}
            async for event in _cloud_stream(instructions, messages, cloud):
                if event["type"] == "delta":
                    parts.append(event["text"])
                elif event["type"] == "usage":
                    usage = {"input_tokens": event.get("input_tokens"),
                             "output_tokens": event.get("output_tokens")}
            return "".join(parts).strip(), usage
        answer, usage = asyncio.run(collect())
        if not answer:
            raise RuntimeError("Dostawca AI nie zwrócił tekstu.")
        return answer, usage, cloud["model"]
    cfg = copy_agent._cfg()
    if cfg["model"]:
        model = cfg["model"]
        try:
            lmstudio_manager.restore_for_ai_stage("plan")
            response = httpx.post(
                cfg["base_url"] + "/chat/completions",
                json={
                    "model": model,
                    "messages": [{"role": "system", "content": instructions}, *messages],
                    "temperature": 0.55,
                    "max_tokens": 1600,
                },
                timeout=90,
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                "LM Studio nie odpowiedziało. Sprawdź, czy wybrany model jest załadowany i ma wystarczająco pamięci."
            ) from exc
        except httpx.RequestError as exc:
            raise RuntimeError(
                "Nie można połączyć się z LM Studio. Uruchom jego serwer i załaduj model do rozmowy."
            ) from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 404, 422):
                raise RuntimeError(
                    "LM Studio odrzuciło żądanie do modelu. Sprawdź CONTENT_OS_PLANNER_MODEL i załadowany model."
                ) from exc
            raise RuntimeError(
                f"LM Studio zwróciło HTTP {exc.response.status_code}. Sprawdź serwer i model."
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError("Nie udało się załadować modelu w LM Studio. Sprawdź serwer i wybrany model.") from exc
        except RuntimeError as exc:
            raise RuntimeError("Nie udało się załadować modelu w LM Studio: " + str(exc)) from exc

        try:
            payload = response.json()
            raw = payload["choices"][0]["message"]["content"]
            if isinstance(raw, list):
                raw = "".join(str(part.get("text") or "") for part in raw if isinstance(part, dict))
            text = str(raw or "").strip()
            token_usage = payload.get("usage") or {}
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise RuntimeError("LM Studio zwróciło niepoprawną odpowiedź. Sprawdź model i log serwera.") from exc
        if not text:
            raise RuntimeError("Model w LM Studio nie zwrócił tekstu. Spróbuj ponownie po sprawdzeniu modelu.")
        return text, {
            "input_tokens": token_usage.get("prompt_tokens"),
            "output_tokens": token_usage.get("completion_tokens"),
            "total_tokens": token_usage.get("total_tokens"),
        }, model

    if api_status()["connected"]:
        answer, usage = generate_reply(instructions=instructions, messages=messages)
        return answer, usage, api_status()["model"]

    raise RuntimeError(
        "Nie skonfigurowano modelu rozmowy. Ustaw CONTENT_OS_PLANNER_MODEL w .env i uruchom LM Studio."
    )


def _prepare_reply(db: Session, context, profile_id: str, message: str, thread_id: str | None = None):
    """The same profile/policy/evidence boundary for ordinary and live replies."""
    workspace_scope.require_role(context, workspace_scope.MUTATING_ROLES)
    profile = workspace_scope.require_profile(db, context, profile_id)
    message = message.strip()
    if not message or len(message) > 4000:
        raise ValueError("Message must be 1–4000 characters")
    warnings = classify(message)
    prior = thread_history(db, context, profile_id, thread_id, limit=28) if thread_id else history(db, context, profile_id, limit=28)
    recent = db.scalars(select(ResearchSignal).where(
        ResearchSignal.profile_id == profile_id,
        ResearchSignal.observed_at >= datetime.utcnow() - timedelta(days=30),
    ).order_by(ResearchSignal.observed_at.desc(), ResearchSignal.id.desc()).limit(5)).all()
    evidence = "\n".join(
        f"- {s.topic}; źródło={s.source}; zaobserwowano={s.observed_at.isoformat()}; "
        f"opis={s.summary[:250]}; adres={s.source_url or 'brak'}"
        for s in recent
    ) or "Brak potwierdzonych świeżych sygnałów. Nie twierdź, że znasz najnowszy trend."
    instructions = (
        INSTRUCTIONS +
        f"\nAutoryzowany profil: {profile.name}. Typ: {profile.profile_type}. "
        f"Opis: {profile.description[:500]}. Głos marki: {profile.tone_prompt[:800]}.\n"
        f"Zapisane sygnały (niezweryfikowane niezależnie, wymagają oceny):\n{evidence}\n"
        f"Wykryte ostrzeżenia regułowe (nie można ich zignorować): {warnings!r}"
    )
    messages = [{"role": item.role, "content": item.content} for item in prior]
    messages.append({"role": "user", "content": message})
    # Keep recent role-separated turns, rather than a giant transcript-as-prompt.
    # This reduces repeated text, token prefill and stale context drift on local GPUs.
    recent_messages = []
    budget = 12000
    for item in reversed(messages[-16:]):
        content = str(item["content"])
        if recent_messages and len(content) > budget:
            break
        if len(content) > budget:
            content = content[-budget:]
        recent_messages.append({"role": item["role"], "content": content})
        budget -= len(content)
    recent_messages.reverse()
    return profile, warnings, instructions, recent_messages


def _persist_reply(db: Session, context, profile, message: str,
                   response: str, usage: dict, model: str, warnings: list[dict], thread_id: str | None = None) -> dict:
    """Persist both sides atomically, and keep Human Review / provider writes untouched."""
    if not response or not response.strip():
        raise RuntimeError("Model nie zwrócił odpowiedzi. Niczego nie uruchomiono.")
    user = ChatMessage(profile_id=profile.id, actor_user_id=context.user_id, channel=CHANNEL,
                       role="user", content=message.strip(), advisor_thread_id=thread_id)
    displayed_answer = ("\n\n".join(w["message"] for w in warnings) + "\n\n" + response.strip()) if warnings else response.strip()
    answer = ChatMessage(profile_id=profile.id, actor_user_id=context.user_id, channel=CHANNEL,
                         role="assistant", content=displayed_answer, model=model, advisor_thread_id=thread_id,
                         input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"))
    try:
        if thread_id:
            row=thread(db,context,profile.id,thread_id)
            if row.title=="Nowa rozmowa":
                row.title=message.strip()[:110] or row.title
            row.updated_at=datetime.utcnow()
            db.add(row)
        db.add_all([user, answer])
        db.flush()
        for warning in warnings:
            workspace_scope.record_audit(
                db, context, action="advisor.warning", entity_type="profile",
                entity_id=profile.id, detail={"warning": warning, "user_message_id": user.id,
                                               "assistant_message_id": answer.id},
            )
        db.commit()
        db.refresh(user)
        db.refresh(answer)
    except Exception:
        db.rollback()
        raise
    return {"user_message": user, "assistant_message": answer,
            "warnings": warnings, "usage": usage}


def reply(db: Session, context, profile_id: str, message: str, thread_id: str | None = None) -> dict:
    profile, warnings, instructions, messages = _prepare_reply(db, context, profile_id, message, thread_id)
    response, usage, model = _generate_advice(instructions, messages)
    return _persist_reply(db, context, profile, message, response, usage, model, warnings, thread_id)


async def _local_stream(instructions: str, messages: list[dict]):
    """Stream role-correct, stateless messages to LM Studio; cancellation closes the upstream socket."""
    cfg = copy_agent._cfg()
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    headers = {"Authorization": "Bearer " + token} if token else {}
    timeout = httpx.Timeout(
        connect=12,
        read=max(60, min(600, int(os.getenv("CONTENT_OS_ADVISOR_READ_TIMEOUT", "180")))),
        write=30, pool=30,
    )
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": instructions}, *messages],
        "temperature": 0.6,
        "max_tokens": max(300, min(3000, int(os.getenv("CONTENT_OS_ADVISOR_MAX_TOKENS", "1300")))),
        "stream": True,
    }
    finished = False
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", cfg["base_url"] + "/chat/completions",
                json=payload, headers=headers,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        finished = True
                        break
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except (ValueError, TypeError):
                        continue
                    if event.get("error"):
                        raise RuntimeError("LM Studio zgłosiło błąd odpowiedzi. Sprawdź model.")
                    usage = event.get("usage") or {}
                    if usage:
                        yield {"type": "usage", "input_tokens": usage.get("prompt_tokens"),
                               "output_tokens": usage.get("completion_tokens")}
                    for choice in event.get("choices") or []:
                        delta = (choice.get("delta") or {}).get("content")
                        if isinstance(delta, list):
                            delta = "".join(str(x.get("text") or "") for x in delta if isinstance(x, dict))
                        if isinstance(delta, str) and delta:
                            yield {"type": "delta", "text": delta}
        if not finished:
            raise RuntimeError("LM Studio przerwało odpowiedź. Możesz ją ponowić.")
    except asyncio.CancelledError:
        # Stop / client disconnect must never persist an unfinished assistant reply.
        raise
    except httpx.TimeoutException as exc:
        raise RuntimeError("LM Studio zbyt długo nie odpowiada. Sprawdź model lub pamięć GPU.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError("Nie można połączyć się z LM Studio. Sprawdź serwer i model.") from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"LM Studio odrzuciło odpowiedź (HTTP {exc.response.status_code}).") from exc


async def stream_reply(db: Session, context, profile_id: str, message: str,
                       thread_id: str | None = None, is_disconnected=None):
    """One canonical advisor path. Only complete model responses are persisted."""
    profile, warnings, instructions, messages = _prepare_reply(db, context, profile_id, message, thread_id)
    yield {"type": "status", "stage": "context", "message": "Kontekst rozmowy gotowy"}
    cloud = _advisor_provider()
    cfg = copy_agent._cfg() if not cloud else None
    yield {"type": "status", "stage": "model", "message": "Oczekiwanie na odpowiedź…"}
    pieces = []
    usage = {}
    if cloud or cfg["model"]:
        model = cloud["model"] if cloud else cfg["model"]
        upstream = _cloud_stream(instructions, messages, cloud) if cloud else _local_stream(instructions, messages)
        try:
            async for event in upstream:
                if event["type"] == "usage":
                    usage = {"input_tokens": event.get("input_tokens"),
                             "output_tokens": event.get("output_tokens")}
                elif event["type"] == "delta":
                    pieces.append(event["text"])
                    yield event
        finally:
            await upstream.aclose()
    else:
        answer, usage, model = await asyncio.to_thread(_generate_advice, instructions, messages)
        pieces.append(answer)
        yield {"type": "delta", "text": answer}
    if is_disconnected and await is_disconnected():
        return
    response = "".join(pieces).strip()
    saved = _persist_reply(db, context, profile, message, response, usage, model, warnings, thread_id)
    yield {"type": "complete", "user_message_id": saved["user_message"].id,
           "assistant_message_id": saved["assistant_message"].id,
           "warnings": warnings, "content": saved["assistant_message"].content}
