import pytest
from sqlalchemy import select

from app.cli.bootstrap_admin import create_admin
from app.core.security import verify_password
from app.models.auth import User
from app.models.reference import Role


def test_create_admin_hashes_password(db_session):
    user = create_admin(db_session, "FirstAdmin", "correct-horse-battery-staple")

    stored = db_session.scalar(select(User).where(User.id == user.id))
    assert stored is not None
    assert stored.username == "FirstAdmin"
    assert stored.is_active is True
    assert stored.password_hash != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", stored.password_hash)


def test_create_admin_rejects_case_insensitive_duplicate(db_session):
    create_admin(db_session, "DuplicateAdmin", "correct-horse-battery-staple")

    with pytest.raises(ValueError, match="already exists"):
        create_admin(db_session, "duplicateadmin", "another-secure-password")


def test_create_admin_rejects_short_password(db_session):
    with pytest.raises(ValueError, match="at least 10 characters"):
        create_admin(db_session, "ShortPasswordAdmin", "too-short")


def test_create_admin_requires_seeded_admin_role(db_session):
    admin_role = db_session.scalar(select(Role).where(Role.name == "admin"))
    assert admin_role is not None
    db_session.delete(admin_role)
    db_session.commit()

    with pytest.raises(RuntimeError, match="Admin role is missing"):
        create_admin(db_session, "NoRoleAdmin", "correct-horse-battery-staple")
