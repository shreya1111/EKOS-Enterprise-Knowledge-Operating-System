"""Real SQL with synthetic tenants and no external services."""
from datetime import datetime, timedelta, timezone
import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from api.dependencies import get_current_user, require_organization
from utils import settings


def test_membership_boundary(monkeypatch):
    import secrets
    key = secrets.token_hex(32)
    monkeypatch.setattr(settings, "secret_key", key)
    token = jwt.encode({"userId": "u", "exp": datetime.now(timezone.utc) + timedelta(minutes=1)}, key)
    with Session(create_engine("sqlite://")) as db:
        for table, ident in (("users", "u"), ("organizations", "a")):
            db.execute(text(f'CREATE TABLE {table} (id TEXT, "isActive" BOOLEAN, "deletedAt" TEXT)'))
            db.execute(text(f"INSERT INTO {table} VALUES (:id, true, NULL)"), {"id": ident})
        db.execute(text('CREATE TABLE user_organizations ("userId" TEXT, "organizationId" TEXT, "isActive" BOOLEAN, "deletedAt" TEXT)'))
        db.execute(text("INSERT INTO user_organizations VALUES ('u','a',true,NULL)"))
        user = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
        assert require_organization("a", user, db) == "a"
        with pytest.raises(HTTPException) as denied:
            require_organization("b", user, db)
        assert denied.value.status_code == 403
        db.execute(text('UPDATE users SET "isActive" = false'))
        with pytest.raises(HTTPException) as inactive:
            require_organization("a", user, db)
        assert inactive.value.status_code == 403
