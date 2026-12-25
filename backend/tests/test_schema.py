import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.db.base import Base
from app.models.auth import User
from app.models.reference import Role


def test_all_model_tables_exist(db_session):
    actual = set(
        db_session.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'spatial_ref_sys'"
            )
        ).scalars()
    )

    assert set(Base.metadata.tables) <= actual


def test_postgis_is_installed(db_session):
    version = db_session.execute(
        text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
    ).scalar_one()

    assert version


def test_seeded_reference_data(db_session):
    roles = set(db_session.execute(select(Role.name)).scalars())
    assert roles == {"admin", "field_user", "viewer"}

    from app.models.reference import AssetType

    asset_types = set(db_session.execute(select(AssetType.code)).scalars())
    assert asset_types == {
        "lake",
        "pond",
        "tank",
        "stormwater_drain",
        "culvert",
        "inlet",
    }


def test_username_uniqueness_is_case_insensitive(db_session):
    admin_role = db_session.scalar(select(Role).where(Role.name == "admin"))
    assert admin_role is not None

    db_session.add(
        User(
            username="CaseUser",
            password_hash=hash_password("correct-horse-battery-staple"),
            role_id=admin_role.id,
        )
    )
    db_session.commit()

    db_session.add(
        User(
            username="caseuser",
            password_hash=hash_password("another-secure-password"),
            role_id=admin_role.id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
