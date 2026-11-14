"""Durable Facebook lifecycle; fake HTTP only, never a live Page."""
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.database import Base
from app.models import (Asset, Post, PostAsset, PostDistribution, Profile, ProfilePolicy,
                        PublicationAttempt, PublicationOperation)
from app.services import distribution_service as service, meta_api, db_migrations


@pytest.fixture
def db(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'test.db'))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Profile(id='food', name='Food'))
        db.add(ProfilePolicy(profile_id='food', publishing_enabled=True, audience_timezone='UTC'))
        db.commit()
        yield db


@pytest.fixture
def remote(monkeypatch):
    objects, calls = {}, []
    account = {'connection_id': 42, 'page_id': 'page', 'access_token': 'SECRET'}
    monkeypatch.setattr(service.account_config, 'provider_connection_account', lambda *a, **k: dict(account))
    def request(method, path, **kw):
        calls.append((method, path, kw))
        params = kw.get('params', {})
        if path == 'page/feed':
            objects['page_post'] = {'id': 'page_post', 'is_published': params.get('published') != 'false',
                                    'scheduled_publish_time': int(params.get('scheduled_publish_time', 0))}
            return {'id': 'page_post'}
        if path == 'page/scheduled_posts':
            return {'data': [dict(x) for x in objects.values() if not x['is_published']]}
        if path not in objects:
            raise RuntimeError('Unsupported get: missing object OR access denied')
        if method == 'DELETE':
            del objects[path]
            return {'success': True}
        if method == 'POST':
            if 'scheduled_publish_time' in params:
                objects[path]['scheduled_publish_time'] = int(params['scheduled_publish_time'])
            if 'is_published' in params:
                objects[path]['is_published'] = True
            return {'success': True}
        return dict(objects[path])
    monkeypatch.setattr(meta_api, '_request', request)
    return objects, calls, account


def post(db, **kw):
    obj = Post(profile_id='food', title='Pasta', caption='Carbonara', format='text',
               platforms='["facebook"]', status='APPROVED', review_state='APPROVED',
               publish_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1), **kw)
    db.add(obj); db.commit()
    return obj


def test_schedule_reschedule_reconcile_publish_same_object_reload(db, remote):
    obj = post(db)
    service.schedule(db, obj)
    row = service.get(db, obj)
    assert row.state == 'REMOTE_SCHEDULED' and row.remote_id == 'page_post'
    assert row.connection_id == 42 and row.account_id == 'page'
    service.schedule(db, obj, obj.publish_at + timedelta(hours=2))
    remote[0]['page_post']['scheduled_publish_time'] += 3600
    service.reconcile(db, obj)
    assert row.confirmed_at == datetime.fromtimestamp(remote[0]['page_post']['scheduled_publish_time'], timezone.utc).replace(tzinfo=None)
    assert obj.publish_at == row.confirmed_at
    service.operate(db, obj, 'PUBLISH_NOW')
    assert row.state == 'PUBLISHED' and obj.review_state == 'APPROVED'
    with Session(db.bind) as reopened:
        saved = reopened.get(PostDistribution, row.id)
        assert saved.remote_id == 'page_post' and saved.state == 'PUBLISHED'
        events = reopened.scalars(select(PublicationOperation).order_by(PublicationOperation.id)).all()
        assert {x.operation for x in events} >= {'SCHEDULE', 'RESCHEDULE', 'RECONCILE', 'PUBLISH_NOW'}
        assert events[0].outcome == 'STARTED' # not overwritten
        assert all('SECRET' not in x.detail_json for x in events)
    assert sum(method == 'POST' and path == 'page/feed' for method, path, _ in remote[1]) == 1


def test_photo_schedule_and_cancel_preserves_review(db, remote, tmp_path, monkeypatch):
    image = tmp_path / 'pasta.jpg'; image.write_bytes(b'image')
    obj = post(db)
    asset = Asset(profile_id='food', path=str(image), filename='pasta.jpg', content_hash='photo')
    db.add(asset); db.flush(); db.add(PostAsset(post_id=obj.id, asset_id=asset.id, position=0)); db.commit()
    upload = Mock(return_value={'id': 'photo123'})
    monkeypatch.setattr(meta_api, 'upload_facebook_photo_file', upload)
    service.schedule(db, obj)
    upload.assert_called_once_with(str(image), profile_id='food', published=False)
    payload = next(kw['params'] for method, path, kw in remote[1] if path == 'page/feed')
    assert json.loads(payload['attached_media']) == [{'media_fbid': 'photo123'}]
    service.operate(db, obj, 'CANCEL')
    assert obj.status == 'APPROVED' and obj.review_state == 'APPROVED' and obj.publish_at is None
    assert service.get(db, obj).state == 'CANCELLED'
    assert service.get(db, obj).remote_id == 'page_post' # lineage survives cancel
    assert not remote[0]


@pytest.mark.parametrize('after_id', [False, True])
def test_ambiguous_write_never_retried_and_preserves_returned_id(db, remote, monkeypatch, after_id):
    obj = post(db)
    def ambiguous(*a, **kw):
        if after_id: kw['on_created']('page_post')
        raise RuntimeError('lost response')
    write = Mock(side_effect=ambiguous)
    monkeypatch.setattr(meta_api, 'schedule_facebook_page_post', write)
    with pytest.raises(RuntimeError): service.schedule(db, obj)
    row = service.get(db, obj)
    assert row.state == 'UNKNOWN'
    assert row.remote_id == ('page_post' if after_id else '')
    with pytest.raises(ValueError): service.schedule(db, obj)
    with pytest.raises(ValueError): service.operate(db, obj, 'PUBLISH')
    assert write.call_count == 1


def test_ambiguous_create_without_returned_id_recovers_from_one_unique_schedule_match(db, remote, monkeypatch):
    obj = post(db)

    def lost_response(message, scheduled_epoch, **kwargs):
        remote[0]["recovered_post"] = {
            "id": "recovered_post",
            "message": message,
            "is_published": False,
            "scheduled_publish_time": scheduled_epoch,
            "permalink_url": "https://facebook.invalid/recovered_post",
        }
        raise RuntimeError("response lost after remote create")

    write = Mock(side_effect=lost_response)
    monkeypatch.setattr(meta_api, "schedule_facebook_page_post", write)

    with pytest.raises(RuntimeError):
        service.schedule(db, obj)

    row = service.get(db, obj)
    assert row.state == "UNKNOWN"
    assert row.remote_id == ""

    result = service.reconcile(db, obj)

    db.refresh(row)
    db.refresh(obj)
    assert result["ok"] is True
    assert row.remote_id == "recovered_post"
    assert row.state == "REMOTE_SCHEDULED"
    assert obj.status == "SCHEDULED"
    assert write.call_count == 1
    recover_events = db.scalars(
        select(PublicationOperation).where(PublicationOperation.operation == "RECOVER")
    ).all()
    assert any(event.outcome == "REMOTE_ID_RECEIVED" for event in recover_events)


def test_ambiguous_create_with_multiple_matching_schedules_stays_unknown(db, remote, monkeypatch):
    obj = post(db)

    def lost_response(message, scheduled_epoch, **kwargs):
        for remote_id in ("candidate_a", "candidate_b"):
            remote[0][remote_id] = {
                "id": remote_id,
                "message": message,
                "is_published": False,
                "scheduled_publish_time": scheduled_epoch,
                "permalink_url": "",
            }
        raise RuntimeError("response lost after remote create")

    write = Mock(side_effect=lost_response)
    monkeypatch.setattr(meta_api, "schedule_facebook_page_post", write)

    with pytest.raises(RuntimeError):
        service.schedule(db, obj)

    result = service.reconcile(db, obj)

    row = service.get(db, obj)
    assert result["ok"] is False
    assert row.state == "UNKNOWN"
    assert row.remote_id == ""
    assert "wiele pasujących" in row.error
    assert write.call_count == 1


def test_remote_deletion_or_permission_loss_is_unknown_not_safe_to_retry(db, remote):
    obj = post(db); service.schedule(db, obj)
    remote[0].clear()
    result = service.reconcile(db, obj)
    assert not result['ok'] and service.get(db, obj).state == 'UNKNOWN'
    assert obj.review_state == 'APPROVED'
    with pytest.raises(ValueError): service.schedule(db, obj)


def test_remote_publication_detected(db, remote):
    obj = post(db); service.schedule(db, obj)
    remote[0]['page_post']['is_published'] = True
    service.reconcile(db, obj)
    assert obj.status == 'PUBLISHED'


def test_profile_destination_switch_cannot_redirect_writes(db, remote):
    obj = post(db); service.schedule(db, obj)
    count = len(remote[1]); remote[2]['page_id'] = 'other-page'
    with pytest.raises(ValueError, match='stronę'): service.schedule(db, obj, obj.publish_at + timedelta(hours=1))
    assert len(remote[1]) == count
    assert service.get(db, obj).account_id == 'page'


def test_restart_and_stale_session_cannot_write_twice(db, remote):
    obj = post(db); row = service.ensure(db, obj); db.commit()
    with Session(db.bind) as stale:
        old = stale.get(PostDistribution, row.id)
        service.schedule(db, obj)
        with pytest.raises(ValueError, match='Stan zmienił'):
            service._claim(stale, old, 'SCHEDULE', {})
    row.state = 'PUBLISHING'; db.commit()
    service.recover_interrupted(db)
    assert row.state == 'UNKNOWN' and obj.review_state == 'APPROVED'
    with pytest.raises(ValueError): service.operate(db, obj, 'PUBLISH')


def test_published_now_and_local_cancel(db, remote):
    obj = post(db); obj.publish_at = None; db.commit()
    service.operate(db, obj, 'PUBLISH')
    assert service.get(db, obj).state == 'PUBLISHED'
    second = post(db)
    service.cancel_local(db, second)
    assert second.status == 'APPROVED' and second.publish_at is None


def test_additive_migration_preserves_legacy_and_never_claims_confirmed_schedule(db):
    obj = post(db); obj.status = 'SCHEDULED'; obj.external_id = 'meta-scheduled:page_old'
    attempt = PublicationAttempt(post_id=obj.id, profile_id='food', platform='facebook', status='REMOTE_SCHEDULED',
                                 result_json='{"remote_post_id":"page_old","page_id":"page"}')
    db.add(attempt); db.commit()
    with db.bind.begin() as conn:
        before = dict(conn.execute(text('SELECT * FROM publication_attempts')).mappings().one())
        db_migrations._daily_distribution(conn)
        after = dict(conn.execute(text('SELECT * FROM publication_attempts')).mappings().one())
        assert before == after
        assert conn.execute(text('SELECT COUNT(*) FROM posts')).scalar() == 1
    db.expire_all()
    row = service.get(db, obj)
    assert row.state == 'UNKNOWN' and row.remote_id == 'page_old' and row.connection_id is None
    assert obj.review_state == 'APPROVED'
    assert db.scalar(select(PublicationOperation)).operation == 'MIGRATE'


def test_pagination_and_pinned_graph_version(monkeypatch):
    responses = iter([{'data': [{'id': 'a'}], 'paging': {'next': 'ignored-url', 'cursors': {'after': 'cursor'}}},
                      {'data': [{'id': 'b'}]}])
    request = Mock(side_effect=lambda *a, **k: next(responses))
    monkeypatch.setattr(meta_api, '_request', request)
    with meta_api.bound_account('food', {'page_id': 'page'}):
        assert [x['id'] for x in meta_api.scheduled_page_posts('food')] == ['a', 'b']
    assert request.call_args.kwargs['params']['after'] == 'cursor'
    monkeypatch.setenv('META_GRAPH_VERSION', '')
    assert meta_api.base().endswith('/v22.0')
    monkeypatch.delenv('META_GRAPH_VERSION')
    assert meta_api.base() == 'https://graph.facebook.com/v22.0'
    monkeypatch.setenv('META_GRAPH_VERSION', 'v23.0')
    assert meta_api.base() == 'https://graph.facebook.com/v23.0'


def test_autonomous_approval_and_linked_slot_share_native_lifecycle(db, remote):
    from app.models import ContentSession, EditorialSlot, ReviewOption
    from app.services import calendar_service, review_service
    session = ContentSession(profile_id='food', goal='Daily workflow')
    db.add(session); db.flush()
    slot = EditorialSlot(session_id=session.id, profile_id='food', slot_key='pasta', status='WAITING_FOR_HUMAN',
        scheduled_for=datetime.now(timezone.utc).replace(tzinfo=None)+timedelta(days=2),
        theme='Pasta', platform='facebook', format='text')
    db.add(slot); db.flush()
    option = ReviewOption(slot_id=slot.id, profile_id='food', option_no=1, status='READY', caption='Pasta')
    db.add(option); db.commit()
    result = review_service.approve_option(db, option.id)
    obj = db.get(Post, result['post_id'])
    row = service.get(db, obj)
    assert row.state == 'REMOTE_SCHEDULED' and obj.review_state == 'APPROVED'
    assert review_service.approve_option(db, option.id)['post_id'] == obj.id
    calendar_service.reschedule_slot(db, slot.id, slot.scheduled_for+timedelta(hours=2))
    assert row.remote_id == 'page_post' and slot.scheduled_for == obj.publish_at
    calendar = calendar_service.build_calendar(db, 'food', obj.publish_at.date().isoformat())
    assert [x['kind'] for x in calendar['items'] if x['post_id']==obj.id] == ['post']
    assert len([x for x in remote[1] if x[:2]==('POST','page/feed')])==1


def test_migration_ledger_is_idempotent_on_actual_pre_review_column_schema(db):
    obj = post(db)
    obj.status='SCHEDULED'; db.commit()
    with db.bind.begin() as conn:
        conn.execute(text('ALTER TABLE posts DROP COLUMN review_state'))
        conn.execute(text('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY,name TEXT,applied_at TEXT)'))
        for version in range(1,7):
            conn.execute(text("INSERT INTO schema_migrations VALUES (:v,'previous','now')"), {'v':version})
    assert db_migrations.apply(db.bind)['applied']==[7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    assert db_migrations.apply(db.bind)['applied']==[]
    db.expire_all()
    assert db.get(Post,obj.id).caption=='Carbonara'
    assert service.get(db,obj).state=='LOCAL_PLANNED'


@pytest.mark.parametrize('operation', ['CANCEL', 'RESCHEDULE', 'PUBLISH_NOW'])
def test_remote_publication_before_action_never_deletes_or_changes_published_object(db, remote, operation):
    obj=post(db); service.schedule(db,obj)
    remote[0]['page_post']['is_published']=True
    before=len(remote[1])
    if operation=='PUBLISH_NOW':
        assert service.operate(db,obj,operation)['status']=='PUBLISHED'
    else:
        with pytest.raises(ValueError,match='już opublikowało'):
            service.operate(db,obj,operation,obj.publish_at+timedelta(hours=1))
    assert service.get(db,obj).state=='PUBLISHED'
    assert all(method=='GET' for method, _, _ in remote[1][before:])
    assert 'page_post' in remote[0]


def test_external_meta_schedule_discovery_is_read_only_and_idempotent(db, remote):
    scheduled_epoch = int((datetime.now(timezone.utc) + timedelta(days=3)).timestamp())
    remote[0]["external_post"] = {
        "id": "external_post",
        "message": "Zaplanowano bezpośrednio w Business Suite",
        "is_published": False,
        "scheduled_publish_time": scheduled_epoch,
        "permalink_url": "https://facebook.invalid/external_post",
    }
    before_writes = len([x for x in remote[1] if x[0] in {"POST", "DELETE"}])

    first = service.discover_profile(db, "food")

    after_writes = len([x for x in remote[1] if x[0] in {"POST", "DELETE"}])
    assert first["created"] == 1
    assert first["problems"] == 0
    assert after_writes == before_writes

    imported = db.scalar(select(Post).where(Post.external_id == "external_post"))
    assert imported is not None
    assert imported.review_state == "APPROVED"
    assert imported.status == "SCHEDULED"
    assert imported.caption == "Zaplanowano bezpośrednio w Business Suite"
    row = service.get(db, imported)
    assert row.remote_id == "external_post"
    assert row.state == "REMOTE_SCHEDULED"
    assert row.account_id == "page"
    assert row.connection_id == 42

    second = service.discover_profile(db, "food")
    assert second["created"] == 0
    assert second["existing"] == 1
    assert db.scalars(select(Post).where(Post.external_id == "external_post")).all().__len__() == 1


def test_background_reconcile_scans_only_known_remote_profiles(db, remote):
    obj = post(db)
    service.schedule(db, obj)
    row = service.get(db, obj)
    original = row.confirmed_at
    remote[0]['page_post']['scheduled_publish_time'] += 1800

    summary = service.reconcile_known(db)

    db.refresh(obj); db.refresh(row)
    assert summary['profile_count'] == 1
    assert summary['checked'] == 1
    assert summary['problems'] == 0
    assert row.confirmed_at != original
    assert obj.publish_at == row.confirmed_at


def test_profile_reconcile_updates_remote_time_without_manual_button(db, remote):
    obj = post(db)
    service.schedule(db, obj)
    row = service.get(db, obj)
    original = row.confirmed_at
    remote[0]['page_post']['scheduled_publish_time'] += 5400
    summary = service.reconcile_profile(db, 'food')
    db.refresh(obj); db.refresh(row)
    assert summary['checked'] == 1
    assert summary['problems'] == 0
    assert row.confirmed_at != original
    assert obj.publish_at == row.confirmed_at



def test_calendar_never_marks_future_unconfirmed_post_as_published(db):
    from app.services import calendar_service
    obj = post(db)
    obj.status = "PUBLISHED"
    obj.published_at = None
    db.commit()

    calendar = calendar_service.build_calendar(db, "food", obj.publish_at.date().isoformat())
    row = next(x for x in calendar["items"] if x.get("post_id") == obj.id)

    assert row["status"] == "SCHEDULED"
    assert row["published_confirmed"] is False


def test_publish_now_projects_actual_time_and_cancel_removes_calendar_entry(db, remote):
    from app.services import calendar_service
    first = post(db)
    service.schedule(db, first)
    planned = first.publish_at
    service.operate(db, first, 'PUBLISH_NOW')
    assert first.status == 'PUBLISHED'
    assert first.publish_at != planned
    assert first.published_at is not None
    published_month = first.publish_at.date().isoformat()
    calendar = calendar_service.build_calendar(db, 'food', published_month)
    assert any(x.get('post_id') == first.id and x['status'] == 'PUBLISHED' for x in calendar['items'])

    second = post(db)
    service.schedule(db, second)
    month = second.publish_at.date().isoformat()
    assert any(x.get('post_id') == second.id for x in calendar_service.build_calendar(db, 'food', month)['items'])
    service.operate(db, second, 'CANCEL')
    assert second.review_state == 'APPROVED'
    assert second.status == 'APPROVED'
    assert second.publish_at is None
    assert not any(x.get('post_id') == second.id for x in calendar_service.build_calendar(db, 'food', month)['items'])


def test_background_reconcile_rechecks_published_and_downgrades_missing_remote(db, remote):
    obj = post(db)
    service.schedule(db, obj)
    remote[0]['page_post']['is_published'] = True
    service.reconcile(db, obj)
    row = service.get(db, obj)
    assert row.state == 'PUBLISHED'
    assert obj.status == 'PUBLISHED'

    # Simulate the Page object disappearing or access to it being lost.
    remote[0].clear()
    result = service.reconcile_profile(db, 'food')

    db.refresh(obj)
    db.refresh(row)
    assert result['checked'] >= 1
    assert row.state == 'UNKNOWN'
    assert obj.status == 'PUBLISH_UNKNOWN'


def test_calendar_flags_future_date_on_published_record_as_conflict(db, remote):
    from app.services import calendar_service
    obj = post(db)
    service.schedule(db, obj)
    remote[0]['page_post']['is_published'] = True
    service.reconcile(db, obj)
    assert obj.status == 'PUBLISHED'

    # Corrupt/stale local state from an old UI path: publication is historical
    # but publish_at was moved into the future.
    obj.publish_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=3)
    db.commit()

    calendar = calendar_service.build_calendar(db, 'food', obj.publish_at.date().isoformat())
    item = next(x for x in calendar['items'] if x.get('post_id') == obj.id)
    assert item['status'] == 'PUBLISH_UNKNOWN'
    assert item['published_confirmed'] is False
    assert item['publication_conflict'] is True
