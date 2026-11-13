"""Critical, evidence-aware conversational advice on the canonical ChatMessage store.

Advisory messages cannot create Content Runs, Posts or provider writes.
"""
from __future__ import annotations

import json
import re
import os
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

INSTRUCTIONS = """Jesteś krytycznym doradcą kreatywnym i marketingowym Content OS.
Twoim celem są trafniejsze decyzje użytkownika, nie zgadzanie się z nim.
- Nie traktuj stanowczych twierdzeń użytkownika jako faktów. Sprawdzaj założenia.
- Kiedy pomysł jest słaby, powiedz wprost co jest nie tak, jakie są konsekwencje
  i co proponujesz zamiast. Nie sprzeciwiaj się dla samego sprzeciwu.
- Rozróżniaj fakt potwierdzony, przypuszczenie i ocenę strategiczną.
- Dostępne sygnały badawcze to obserwacje, nie dowód aktualnego trendu ani
  gwarancja wyników. Nie twierdź, że wykonałeś bieżące wyszukiwanie, jeśli go nie było.
- Jeśli użytkownik nie wie czego chce, pomóż mu porównać koncepcje.
  Zadawaj jedno konkretne pytanie, jeśli odpowiedź istotnie wpływa na decyzję.
- W razie ryzyka prawa lub polityki platformy nazwij je jasno i wskaż
  możliwą alternatywę. Nie przedstawiaj niezweryfikowanych przepisów jako pewnik.
- W przypadku potwierdzonego naruszenia reguł Facebooka, które jest dostarczone
  w ostrzeżeniu systemowym, nie minimalizuj go: nie wolno opublikować ani zaplanować
  naruszającego materiału. Możliwy jest wyłącznie szkic do korekty.
- Jesteś wyłącznie doradcą: nie uruchamiasz Content Run, nie akceptujesz Review,
  nie zapisujesz harmonogramów ani nie publikujesz. Wykonanie wymaga odrębnej
  decyzji użytkownika w Command Center.
Odpowiadaj naturalnie, po polsku, bez nadmiernych list i bez pustych pochwał.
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


def _generate_advice(instructions: str, messages: list[dict]) -> tuple[str, dict, str]:
    """Use the canonical local planner model, with existing OpenAI fallback only if no local model is configured."""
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
    return profile, warnings, instructions, messages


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


def _local_stream(instructions: str, messages: list[dict]):
    """Native LM Studio events where available; OpenAI-compatible stream for older servers."""
    cfg = copy_agent._cfg()
    model = cfg["model"]
    native = os.getenv("LM_STUDIO_NATIVE_BASE_URL", "").strip().rstrip("/")
    if not native:
        native = cfg["base_url"].removesuffix("/v1").rstrip("/")

    # LM Studio native API takes a user-input string (not assistant-role history).
    # Keep the canonical transcript in Content OS and pass a bounded conversation recap.
    transcript = "\n\n".join(
        f"{'Użytkownik' if item['role']=='user' else 'Asystent'}:\n{item['content']}"
        for item in messages
    )[-26000:]
    payload = {
        "model": model, "system_prompt": instructions,
        "input": "Dotychczasowa rozmowa, kontynuuj odpowiedź na ostatnią wiadomość:\n\n"+transcript,
        "stream": True, "store": False, "reasoning": "off",
        "temperature": 0.55, "max_output_tokens": 1800,
    }
    token = os.getenv("LM_STUDIO_API_TOKEN", "").strip()
    headers = {"Authorization": "Bearer "+token} if token else {}
    timeout = httpx.Timeout(connect=12, read=max(90, min(600, int(os.getenv("CONTENT_OS_ADVISOR_READ_TIMEOUT", "240")))), write=30, pool=30)

    def compatible():
        with httpx.stream("POST", cfg["base_url"]+"/chat/completions",
                          json={"model": model,
                                "messages": [{"role": "system", "content": instructions}, *messages],
                                "temperature": 0.55, "max_tokens": 1800, "stream": True},
                          headers=headers, timeout=timeout) as response:
            response.raise_for_status()
            finished=False
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data=line[5:].strip()
                if data=="[DONE]":
                    finished=True
                    continue
                if not data:
                    continue
                event=json.loads(data)
                usage=event.get("usage") or {}
                if usage:
                    yield {"type":"usage","input_tokens":usage.get("prompt_tokens"),
                           "output_tokens":usage.get("completion_tokens")}
                for choice in event.get("choices") or []:
                    delta=(choice.get("delta") or {}).get("content")
                    if isinstance(delta,list):
                        delta="".join(str(part.get("text") or "") for part in delta if isinstance(part,dict))
                    if isinstance(delta,str) and delta:
                        yield {"type":"delta","text":delta}
            if not finished:
                raise RuntimeError("LM Studio przerwało odpowiedź przed zakończeniem transmisji.")

    def native_events(request_payload):
        with httpx.stream("POST",native+"/api/v1/chat",json=request_payload,
                          headers=headers,timeout=timeout) as response:
            if response.status_code in (404,405):
                yield from compatible()
                return
            if response.status_code==400 and "reasoning" in response.read().decode("utf-8",errors="replace").lower() and "reasoning" in request_payload:
                retry={k:v for k,v in request_payload.items() if k!="reasoning"}
                yield from native_events(retry)
                return
            response.raise_for_status()
            produced=False
            ended=False
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                raw=line[5:].strip()
                if not raw or raw=="[DONE]":
                    continue
                event=json.loads(raw)
                typ=event.get("type")
                if typ=="model_load.start":
                    yield {"type":"status","stage":"load","message":"Ładowanie modelu w LM Studio…"}
                elif typ=="model_load.progress":
                    progress=event.get("progress")
                    if isinstance(progress,(float,int)):
                        yield {"type":"status","stage":"load","message":f"Ładowanie modelu: {round(progress*100)}%"}
                elif typ=="prompt_processing.start":
                    yield {"type":"status","stage":"prompt","message":"Model przetwarza kontekst rozmowy…"}
                elif typ=="message.delta":
                    chunk=event.get("content")
                    if isinstance(chunk,str) and chunk:
                        produced=True
                        yield {"type":"delta","text":chunk}
                elif typ=="error":
                    raise RuntimeError("LM Studio zgłosiło błąd generowania. Sprawdź model i pamięć GPU.")
                elif typ=="chat.end":
                    ended=True
                    stats=event.get("stats") or {}
                    yield {"type":"usage","input_tokens":stats.get("input_tokens"),
                           "output_tokens":stats.get("total_output_tokens")}
                    if not produced:
                        for part in event.get("output") or []:
                            if isinstance(part,dict) and part.get("type")=="message" and part.get("content"):
                                produced=True
                                yield {"type":"delta","text":str(part["content"])}
            if not ended:
                raise RuntimeError("LM Studio przerwało transmisję bez zakończenia odpowiedzi.")
            if not produced:
                raise RuntimeError("LM Studio nie zwróciło treści. Sprawdź, czy model potrafi odpowiadać bez trybu reasoning.")

    try:
        yield from native_events(payload)
    except httpx.TimeoutException as exc:
        raise RuntimeError("LM Studio nie zwróciło danych przez zbyt długi czas. Sprawdź model, VRAM i log serwera.") from exc
    except httpx.RequestError as exc:
        raise RuntimeError("Nie można połączyć się z LM Studio. Sprawdź uruchomiony serwer i model.") from exc
    except httpx.HTTPStatusError as exc:
        code=exc.response.status_code
        raise RuntimeError(f"LM Studio odmówiło odpowiedzi (HTTP {code}). Sprawdź wybrany model w LM Studio.") from exc


def stream_reply(db: Session, context, profile_id: str, message: str, thread_id: str | None = None):
    """NDJSON events: real backend milestones and answer deltas, no hidden reasoning."""
    profile, warnings, instructions, messages = _prepare_reply(db, context, profile_id, message, thread_id)
    yield {"type": "status", "stage": "context",
           "message": "Sprawdzono kontekst profilu, historię rozmowy i zapisane sygnały."}
    cfg = copy_agent._cfg()
    yield {"type": "status", "stage": "model", "message": "Oczekiwanie na LM Studio…"}
    pieces = []
    usage = {}
    if cfg["model"]:
        model = cfg["model"]
        for event in _local_stream(instructions, messages):
            if event["type"] == "usage":
                usage = {"input_tokens": event.get("input_tokens"),
                         "output_tokens": event.get("output_tokens")}
            elif event["type"] == "delta":
                pieces.append(event["text"])
                yield event
            elif event["type"] == "status":
                yield event
    else:
        answer, usage, model = _generate_advice(instructions, messages)
        pieces.append(answer)
        yield {"type": "delta", "text": answer}
    response = "".join(pieces).strip()
    yield {"type": "status", "stage": "saving", "message": "Zapisuję odpowiedź w rozmowie…"}
    saved = _persist_reply(db, context, profile, message, response, usage, model, warnings, thread_id)
    # The final event is an acknowledgement of durable storage, not an execution receipt.
    yield {"type": "complete", "user_message_id": saved["user_message"].id,
           "assistant_message_id": saved["assistant_message"].id,
           "warnings": warnings, "content": saved["assistant_message"].content}
