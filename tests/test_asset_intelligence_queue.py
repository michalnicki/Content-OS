from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Asset, Profile, User, Workspace, WorkspaceMember
from app.services import library_indexer


def make_db(tmp_path):
    engine=create_engine(f"sqlite:///{tmp_path / 'asset-intelligence.db'}")
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)
    db=Session()
    db.add_all([
        User(id="u",email="u@example.invalid",display_name="U"),
        Workspace(id="w",name="W",slug="w"),
    ])
    db.flush()
    db.add(WorkspaceMember(user_id="u",workspace_id="w",role="owner"))
    db.add(Profile(id="p",workspace_id="w",name="P",description="Food photography"))
    db.commit()
    return db,engine


def test_progress_and_restart_recovery(tmp_path):
    db,engine=make_db(tmp_path)
    db.add_all([
        Asset(profile_id="p",source="local_folder",path="/tmp/a.jpg",filename="a.jpg",
              media_type="image",content_hash="a",index_status="PENDING"),
        Asset(profile_id="p",source="local_folder",path="/tmp/b.jpg",filename="b.jpg",
              media_type="image",content_hash="b",index_status="INDEXING"),
        Asset(profile_id="p",source="local_folder",path="/tmp/c.jpg",filename="c.jpg",
              media_type="image",content_hash="c",index_status="DONE",ai_score=88,
              tags=json.dumps({"vision":{"subject":"dish","tags":["food"]}}),indexed_at=datetime.utcnow()),
    ])
    db.commit()

    before=library_indexer.progress(db,"p")
    assert before["total"]==3
    assert before["done"]==1
    assert before["pending"]==1
    assert before["indexing"]==1

    assert library_indexer.recover(db)==1
    recovered=library_indexer.progress(db,"p")
    assert recovered["pending"]==2
    assert recovered["indexing"]==0
    db.close();engine.dispose()


def test_failed_asset_retries_without_blocking_batch(tmp_path,monkeypatch):
    db,engine=make_db(tmp_path)
    first=Asset(profile_id="p",source="local_folder",path="/tmp/fail.jpg",filename="fail.jpg",
                media_type="image",content_hash="fail",index_status="PENDING")
    second=Asset(profile_id="p",source="local_folder",path="/tmp/ok.jpg",filename="ok.jpg",
                 media_type="image",content_hash="ok",index_status="PENDING")
    db.add_all([first,second]);db.commit()

    def assess(asset,profile_description,use_vision=True,**kwargs):
        if asset.filename=="fail.jpg":
            raise RuntimeError("vision unavailable for one asset")
        return {
            "overall_score":91,
            "vision":{"subject":"fresh pasta","tags":["food","pasta"],"issues":[],"suggested_formats":["photo"]},
        }

    monkeypatch.setattr(library_indexer.ai_quality,"assess",assess)
    monkeypatch.setattr(library_indexer.fingerprint_service,"ensure",lambda *args,**kwargs:None)
    monkeypatch.setattr(library_indexer.embedding_service,"available",lambda:False)

    result=library_indexer.process_batch(db,"p",limit=2)
    assert result["processed"]==1
    assert len(result["errors"])==1

    failed=db.get(Asset,first.id)
    done=db.get(Asset,second.id)
    assert failed.index_status=="RETRY"
    assert failed.index_attempts==1
    assert failed.index_error
    assert done.index_status=="DONE"
    assert done.ai_score==91
    assert library_indexer.progress(db,"p")["done"]==1
    db.close();engine.dispose()


def test_existing_analyzed_asset_is_not_reprocessed(tmp_path,monkeypatch):
    db,engine=make_db(tmp_path)
    asset=Asset(
        profile_id="p",source="local_folder",path="/tmp/already.jpg",filename="already.jpg",
        media_type="image",content_hash="already",index_status="PENDING",ai_score=85,
        tags=json.dumps({"vision":{"subject":"restaurant table","tags":["food"],"issues":[]}}),
    )
    db.add(asset);db.commit()

    monkeypatch.setattr(
        library_indexer.ai_quality,"assess",
        lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError("should not re-analyze")),
    )
    monkeypatch.setattr(library_indexer.fingerprint_service,"ensure",lambda *args,**kwargs:None)
    monkeypatch.setattr(library_indexer.embedding_service,"available",lambda:False)

    result=library_indexer.process_batch(db,"p",limit=1)
    assert result["processed"]==1
    db.refresh(asset)
    assert asset.index_status=="DONE"
    assert asset.ai_score==85
    db.close();engine.dispose()
