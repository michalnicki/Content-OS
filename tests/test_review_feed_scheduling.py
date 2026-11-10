import json
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ContentSession, EditorialSlot, Post, Profile, ProfilePolicy, ReviewFeedback, ReviewOption
from app.services import review_service as review, scheduler
from app.services.time_utils import local_now


@pytest.fixture
def data(tmp_path,monkeypatch):
    engine=create_engine(f"sqlite:///{tmp_path/'review.db'}")
    Base.metadata.create_all(engine)
    factory=sessionmaker(engine)
    db=factory()
    db.add(Profile(id='food',name='Food',workspace_id='w'))
    db.add(ProfilePolicy(profile_id='food',publishing_enabled=False,primary_platform='facebook',audience_timezone='Europe/Warsaw'))
    session=ContentSession(profile_id='food',kind='content_run');db.add(session);db.flush()
    slots=[];options=[]
    for n in range(3):
        slot=EditorialSlot(profile_id='food',session_id=session.id,slot_key=str(n),theme=f'Food {n}',format='text',platform='facebook',status='WAITING_FOR_HUMAN',scheduled_for=local_now()+timedelta(days=n+2))
        db.add(slot);db.flush()
        option=ReviewOption(profile_id='food',slot_id=slot.id,option_no=1,status='READY',caption=f'Caption {n}')
        db.add(option);slots.append(slot);options.append(option)
    db.commit()
    from app.services import meta_api, publication_service
    transport=Mock(side_effect=AssertionError('provider write before explicit permission'))
    monkeypatch.setattr(meta_api,'_request',transport)
    monkeypatch.setattr(publication_service,'publish_post',transport)
    yield db,factory,slots,options,transport
    db.close();engine.dispose()


def test_feed_decisions_edit_and_policy_disabled(data):
    db,factory,slots,options,transport=data
    first=review.feed(db,'food')
    assert [g['slot_id'] for g in first['items']]==[s.id for s in slots]
    assert review.feed(db,'food')==first
    review.modify_option(db,options[0].id,'Edited')
    review.modify_option(db,options[0].id,'Edited')
    approved=review.approve_option(db,options[0].id)
    pid=approved['post_id']
    assert approved['scheduling_status']=='INTERNAL_SCHEDULED'
    assert db.get(Post,pid).caption=='Edited'
    assert review.approve_option(db,options[0].id)['post_id']==pid
    review.reject_option(db,options[1].id);review.reject_option(db,options[1].id)
    assert review.feed(db,'food')['remaining']==1
    assert len(db.scalars(select(Post)).all())==1
    assert len(db.scalars(select(ReviewFeedback).where(ReviewFeedback.action=='APPROVE')).all())==1
    assert len(db.scalars(select(ReviewFeedback).where(ReviewFeedback.action=='REJECT')).all())==1
    with pytest.raises(ValueError):review.approve_option(db,options[1].id)
    with pytest.raises(ValueError):review.reject_option(db,options[0].id)
    with pytest.raises(RuntimeError):review.modify_option(db,options[0].id,'Too late')
    assert scheduler.run_due_once(db)['published']==[]
    transport.assert_not_called()


def test_sibling_approval_cannot_masquerade_as_selected_option(data):
    db,_,slots,options,_=data
    sibling=ReviewOption(profile_id='food',slot_id=slots[0].id,option_no=2,status='READY',caption='Alternative')
    db.add(sibling);db.commit()
    review.approve_option(db,options[0].id)
    with pytest.raises(ValueError,match='Another option'):review.approve_option(db,sibling.id)
    assert len(db.scalars(select(Post)).all())==1


def test_internal_conflict_is_durable_and_never_overwrites(data):
    db,factory,slots,options,transport=data
    occupied=Post(profile_id='food',status='APPROVED',review_state='APPROVED',publish_at=slots[0].scheduled_for,caption='Existing')
    db.add(occupied);db.commit()
    result=review.approve_option(db,options[0].id)
    assert result['scheduling_status']=='BLOCKED' and result['scheduling_error']
    assert db.get(Post,result['post_id']).publish_at is None
    assert occupied.caption=='Existing' and occupied.publish_at==slots[0].scheduled_for
    assert review.feed(db,'food')['last_decision']['scheduling_error']
    # Existing date controls can resolve the internal blocker; old receipt text must not hide success.
    post=db.get(Post,result['post_id']);post.publish_at=slots[0].scheduled_for+timedelta(days=1);db.commit()
    current=review.feed(db,'food')['last_decision']
    assert current['scheduling_status']=='INTERNAL_SCHEDULED' and not current['scheduling_error']
    transport.assert_not_called()


def test_restart_before_commit_rolls_back_decision(data,monkeypatch):
    db,factory,slots,options,transport=data
    oid=options[0].id
    monkeypatch.setattr(scheduler,'choose_review_time',Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):review.approve_option(db,oid)
    db.close();db=factory()
    assert db.scalar(select(Post)) is None
    assert db.get(ReviewOption,oid).status=='READY'
    assert review.feed(db,'food')['remaining']==3
    db.close()


def test_restart_after_atomic_post_commit_reuses_receipt(data,monkeypatch):
    db,factory,slots,options,transport=data
    oid=options[0].id
    monkeypatch.setattr(review,'handoff_approved',Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):review.approve_option(db,oid)
    db.close();db=factory()
    result=review.approve_option(db,oid)
    assert result['post_id']==db.scalar(select(Post.id))
    assert result['publish_at'] is not None
    assert review.feed(db,'food')['remaining']==2
    assert len(db.scalars(select(Post)).all())==1
    transport.assert_not_called();db.close()


def test_manual_non_facebook_post_enters_same_feed_and_schedule(data):
    db,_,_,_,transport=data
    post=Post(profile_id='food',status='WAITING_FOR_HUMAN',review_state='IN_REVIEW',caption='Manual',platforms='["instagram"]')
    db.add(post);db.commit()
    assert any(g.get('manual_post_id')==post.id for g in review.feed(db,'food')['items'])
    result=review.approve_manual_post(db,post)
    assert result['status']=='SCHEDULED' and result['publish_at']>local_now()
    assert review.approve_manual_post(db,post)['post_id']==post.id
    assert not any(g.get('manual_post_id')==post.id for g in review.feed(db,'food')['items'])
    transport.assert_not_called()


def test_concurrent_approval_reuses_single_materialization(data):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    db,factory,slots,options,transport=data
    oid=options[0].id
    barrier=Barrier(2)
    def approve():
        with factory() as session:
            barrier.wait()
            return review.approve_option(session,oid)['post_id']
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=list(executor.map(lambda _:approve(),range(2)))
    assert results[0]==results[1]
    assert len(db.scalars(select(Post)).all())==1
    transport.assert_not_called()


def test_schedule_migration_is_additive_and_repeatable(tmp_path):
    from app.services import db_migrations
    engine=create_engine(f"sqlite:///{tmp_path/'legacy.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql('CREATE TABLE editorial_slots (id INTEGER PRIMARY KEY, post_id INTEGER, status TEXT)')
        connection.exec_driver_sql("INSERT INTO editorial_slots VALUES (1,42,'APPROVED')")
        db_migrations._review_internal_schedule(connection)
        db_migrations._review_internal_schedule(connection)
        assert tuple(connection.exec_driver_sql('SELECT * FROM editorial_slots').one())==(1,42,'APPROVED','')
    engine.dispose()


def test_expired_timing_finds_gap_without_rewriting_occupied_post(data):
    db,_,slots,options,_=data
    slots[0].scheduled_for=local_now()-timedelta(days=1)
    tomorrow=(local_now()+timedelta(days=1)).replace(hour=18,minute=10,second=0,microsecond=0)
    existing=Post(profile_id='food',caption='Keep',review_state='APPROVED',status='APPROVED',publish_at=tomorrow)
    db.add(existing);db.commit()
    result=review.approve_option(db,options[0].id)
    assert result['publish_at']==tomorrow+timedelta(days=1)
    assert existing.publish_at==tomorrow and existing.caption=='Keep'


def test_provider_blocker_is_visible_and_replay_never_retries(data,monkeypatch):
    from app.services import distribution_service
    db,_,slots,options,transport=data
    db.get(ProfilePolicy,'food').publishing_enabled=True;db.commit()
    write=Mock(side_effect=ValueError('Reconnect provider'))
    monkeypatch.setattr(distribution_service,'schedule',write)
    result=review.approve_option(db,options[0].id)
    assert result['scheduling_status']=='BLOCKED'
    assert 'Reconnect' in review.feed(db,'food')['last_decision']['scheduling_error']
    assert review.approve_option(db,options[0].id)['post_id']==result['post_id']
    assert write.call_count==1
    transport.assert_not_called()


def test_pending_and_rejected_candidates_never_write_even_when_publishing_enabled(data):
    db,_,slots,options,transport=data
    db.get(ProfilePolicy,'food').publishing_enabled=True;db.commit()
    assert review.feed(db,'food')['remaining']==3
    review.reject_option(db,options[0].id)
    assert review.feed(db,'food')['remaining']==2
    assert db.scalar(select(Post)) is None
    assert scheduler.run_due_once(db)['published']==[]
    transport.assert_not_called()
