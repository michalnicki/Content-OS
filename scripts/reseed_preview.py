#!/usr/bin/env python3
"""Reset and deterministically reseed only the Render-safe preview fixture namespace."""
from app.database import Base, SessionLocal, engine
from app.preview_fixtures import reseed_preview_fixtures
from app.seed import seed
from app.services import db_migrations

Base.metadata.create_all(bind=engine)
db_migrations.apply(engine)
with SessionLocal() as db:
    seed(db)
    reseed_preview_fixtures(db)
print("Render-safe preview fixtures reset and reseeded.")
