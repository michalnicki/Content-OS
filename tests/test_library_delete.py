from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Asset, Post, PostAsset, Profile, User, Workspace, WorkspaceRole
from app.services import library_service
from app.services.tenancy import TenantContext


def _db(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "library-delete.db"))
    Base.metadata.create_all(engine)
    return engine


def _seed(db):
    db.add(User(id="u1", email="u1@example.invalid", display_name="User"))
    db.add(Workspace(id="w1", name="Workspace", slug="workspace", kind="customer"))
    db.flush()
    db.add(Profile(id="p1", workspace_id="w1", name="Profile"))
    db.commit()
    return TenantContext(user_id="u1", workspace_id="w1", role=WorkspaceRole.OWNER.value)


def test_delete_unused_asset_removes_library_record_but_not_source_file(tmp_path):
    engine = _db(tmp_path)
    source = tmp_path / "original.jpg"
    source.write_bytes(b"source")
    try:
        with Session(engine) as db:
            context = _seed(db)
            asset = Asset(
                profile_id="p1",
                source="local_folder",
                path=str(source),
                filename="original.jpg",
                media_type="image",
                content_hash="hash-unused",
            )
            db.add(asset)
            db.commit()
            asset_id = asset.id

            result = library_service.delete_from_library(db, context, asset_id)

            assert result["deleted"] == asset_id
            assert result["source_file_deleted"] is False
            assert db.get(Asset, asset_id) is None
            assert source.exists()
    finally:
        engine.dispose()


def test_delete_asset_used_by_post_is_blocked(tmp_path):
    engine = _db(tmp_path)
    try:
        with Session(engine) as db:
            context = _seed(db)
            asset = Asset(
                profile_id="p1",
                source="generated",
                path=str(tmp_path / "generated.jpg"),
                filename="generated.jpg",
                media_type="image",
                content_hash="hash-used",
            )
            post = Post(profile_id="p1", title="Used asset", format="photo")
            db.add_all([asset, post])
            db.flush()
            db.add(PostAsset(post_id=post.id, asset_id=asset.id, position=0))
            db.commit()
            asset_id = asset.id

            try:
                library_service.delete_from_library(db, context, asset_id)
                raise AssertionError("expected AssetDeleteBlocked")
            except library_service.AssetDeleteBlocked as exc:
                assert exc.blockers["posts"] == 1

            assert db.get(Asset, asset_id) is not None
    finally:
        engine.dispose()
