from __future__ import annotations

import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
STORE=Path(os.getenv("CONTENT_OS_PROVIDER_SECRET_FILE",ROOT/"secrets"/"provider_tokens.json"))


def _read()->dict:
    if not STORE.is_file():
        return {}
    try:
        data=json.loads(STORE.read_text(encoding="utf-8"))
        return data if isinstance(data,dict) else {}
    except Exception:
        return {}


def _write(data:dict)->None:
    STORE.parent.mkdir(parents=True,exist_ok=True)
    tmp=STORE.with_suffix(STORE.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    try:
        os.chmod(tmp,0o600)
    except Exception:
        pass
    tmp.replace(STORE)


def put(connection_id:int,payload:dict)->str:
    data=_read()
    key=str(int(connection_id))
    data[key]=payload
    _write(data)
    return f"local-secret://provider/{key}"


def get(reference:str)->dict:
    prefix="local-secret://provider/"
    if not str(reference or "").startswith(prefix):
        return {}
    key=str(reference)[len(prefix):]
    value=_read().get(key,{})
    return value if isinstance(value,dict) else {}


def delete(reference:str)->None:
    prefix="local-secret://provider/"
    if not str(reference or "").startswith(prefix):
        return
    key=str(reference)[len(prefix):]
    data=_read()
    if key in data:
        data.pop(key,None)
        _write(data)
