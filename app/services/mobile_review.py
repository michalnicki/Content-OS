from __future__ import annotations
import html
import json
import os
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Asset, ConnectorCursor, EditorialSlot, Profile, ReviewDelivery, ReviewOption
)
from . import ai_quality, review_service, telegram_api
from .previews import thumbnail_for

CHANNEL="telegram"

def enabled()->bool:
    return (
        os.getenv("CONTENT_OS_TELEGRAM_REVIEW_ENABLED","").strip().lower() in {"1","true","yes"}
        and bool(os.getenv("TELEGRAM_BOT_TOKEN","").strip())
        and bool(os.getenv("TELEGRAM_CHAT_ID","").strip())
    )

def _buttons(option_id:int)->dict:
    return {"inline_keyboard":[[
        {"text":"✕ Odrzuć","callback_data":f"rv:r:{option_id}"},
        {"text":"↻ Więcej","callback_data":f"rv:m:{option_id}"},
        {"text":"✓ Akceptuj","callback_data":f"rv:a:{option_id}"},
    ]]}

def _first_asset(db:Session,option:ReviewOption)->Asset|None:
    try:ids=json.loads(option.asset_ids_json or "[]")
    except Exception:ids=[]
    for aid in ids:
        asset=db.get(Asset,aid)
        if asset and asset.media_type in {"image","video"}:
            return asset
    return None

def _card_text(slot:EditorialSlot,option:ReviewOption,label:str="")->str:
    date=slot.scheduled_for.strftime("%d.%m.%Y %H:%M")
    score=round(float(option.score or 0)*100)
    caption=(option.caption or "").strip()
    if len(caption)>650:
        caption=caption[:647]+"..."
    return (
        f"<b>{html.escape((label+' · ') if label else '')}{html.escape(slot.theme or 'Post')}</b>\n"
        f"{html.escape(slot.platform)} · {html.escape(slot.format)} · {date}\n"
        f"QA: <b>{score}/100</b> · cel: {html.escape(slot.objective or '')}\n\n"
        f"{html.escape(caption)}"
    )

def _send_option(db:Session,slot:EditorialSlot,option:ReviewOption,label:str,chat_id:str)->dict:
    asset=_first_asset(db,option)
    text=_card_text(slot,option,label)
    if asset and asset.media_type=="image":
        source=ai_quality.resolve_image(asset)
        path=thumbnail_for(asset.id,str(source),size=720)
        return telegram_api.send_photo(str(path),caption=text,chat_id=chat_id,reply_markup=_buttons(option.id))
    if asset and asset.media_type=="video":
        path=Path(asset.path)
        if path.is_file():
            return telegram_api.send_video(str(path),caption=text,chat_id=chat_id,reply_markup=_buttons(option.id))
    return telegram_api.send_message(text,chat_id=chat_id,reply_markup=_buttons(option.id))

def send_next(db:Session,workspace_id:str|None=None)->dict:
    if not enabled():
        return {"enabled":False}
    chat_id=os.getenv("TELEGRAM_CHAT_ID","").strip()
    stmt=select(EditorialSlot)
    if workspace_id:
        stmt=stmt.join(Profile,Profile.id==EditorialSlot.profile_id).where(Profile.workspace_id==workspace_id)
    slots=db.scalars(stmt.where(
        EditorialSlot.status=="WAITING_FOR_HUMAN"
    ).order_by(EditorialSlot.scheduled_for).limit(100)).all()
    for slot in slots:
        options=db.scalars(select(ReviewOption).where(
            ReviewOption.slot_id==slot.id,
            ReviewOption.status=="READY"
        ).order_by(ReviewOption.option_no)).all()[:3]
        pending=[]
        for option in options:
            delivered=db.scalar(select(ReviewDelivery.id).where(
                ReviewDelivery.channel==CHANNEL,
                ReviewDelivery.option_id==option.id
            ).limit(1))
            if not delivered:
                pending.append(option)
        if not pending:
            continue
        sent=[]
        labels={1:"A",2:"B",3:"C"}
        for option in pending:
            response=_send_option(db,slot,option,labels.get(option.option_no,str(option.option_no)),chat_id)
            message=((response.get("result") or {}) if isinstance(response,dict) else {})
            delivery=ReviewDelivery(
                channel=CHANNEL,option_id=option.id,slot_id=slot.id,
                external_message_id=str(message.get("message_id") or ""),status="SENT"
            )
            db.add(delivery);db.commit()
            sent.append(option.id)
        return {"enabled":True,"sent":bool(sent),"slot_id":slot.id,"option_ids":sent}
    return {"enabled":True,"sent":False}

def _cursor(db:Session)->int|None:
    row=db.scalar(select(ConnectorCursor).where(ConnectorCursor.connector=="telegram_review"))
    if not row or not row.cursor:
        return None
    try:return int(row.cursor)
    except Exception:return None

def _save_cursor(db:Session,value:int):
    row=db.scalar(select(ConnectorCursor).where(ConnectorCursor.connector=="telegram_review"))
    if not row:
        row=ConnectorCursor(connector="telegram_review",cursor=str(value))
    else:
        row.cursor=str(value)
    db.add(row);db.commit()

def poll_callbacks(db:Session,timeout:int=1)->dict:
    if not enabled():
        return {"enabled":False,"handled":0}
    expected_chat=os.getenv("TELEGRAM_CHAT_ID","").strip()
    payload=telegram_api.get_updates(offset=_cursor(db),timeout=timeout)
    updates=payload.get("result") or []
    handled=0;errors=[]
    for update in updates:
        uid=int(update.get("update_id") or 0)
        if uid:
            _save_cursor(db,uid+1)
        callback=update.get("callback_query") or {}
        message=callback.get("message") or {}
        chat=str((message.get("chat") or {}).get("id") or "")
        if expected_chat and chat!=expected_chat:
            continue
        data=str(callback.get("data") or "")
        parts=data.split(":")
        if len(parts)!=3 or parts[0]!="rv":
            continue
        action=parts[1]
        try:option_id=int(parts[2])
        except Exception:continue
        try:
            delivery=db.scalar(select(ReviewDelivery).where(
                ReviewDelivery.channel==CHANNEL,ReviewDelivery.option_id==option_id
            ))
            if action=="a":
                review_service.approve_option(db,option_id)
                answer="Zaakceptowane i zaplanowane ✓"
            elif action=="r":
                review_service.reject_option(db,option_id)
                answer="Wariant odrzucony"
            elif action=="m":
                result=review_service.feedback_action(db,option_id,"MORE_LIKE_THIS")
                revision=(result.get("revision") or {})
                answer="Uruchomiono nowe warianty ✓" if revision.get("created") else "Zapisano: więcej podobnych"
            else:
                continue
            if delivery and action in {"a","r"}:
                delivery.status="ACTED";db.add(delivery);db.commit()
            telegram_api.answer_callback(str(callback.get("id") or ""),answer)
            handled+=1
        except Exception as exc:
            db.rollback();errors.append({"option_id":option_id,"error":str(exc)})
            try:telegram_api.answer_callback(str(callback.get("id") or ""),"Nie udało się wykonać akcji")
            except Exception:pass
    return {"enabled":True,"handled":handled,"errors":errors}
