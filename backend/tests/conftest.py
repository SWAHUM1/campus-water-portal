import os
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic.config import Config
from psycopg import sql
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command

BACKEND_ROOT = Path(__file__).resolve().parents[1]
BASE_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://campus:campus_dev_password@localhost:5433/campus_water",
)
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or (
    make_url(BASE_DATABASE_URL)
    .set(database="campus_water_test")
    .render_as_string(hide_password=False)
)
TEST_DATABASE_NAME = make_url(TEST_DATABASE_URL).database

if TEST_DATABASE_NAME in {"campus_water", "postgres", "template0", "template1"}:
    raise RuntimeError("TEST_DATABASE_URL must point to a dedicated test database")

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
os.environ["RATE_LIMIT_BACKEND"] = "memory"
os.environ["WEB_CONCURRENCY"] = "1"
os.environ.pop("REDIS_URL", None)


def admin_database_url(database: str) -> str:
    return (
        make_url(TEST_DATABASE_URL)
        .set(drivername="postgresql", database=database)
        .render_as_string(hide_password=False)
    )


def create_database() -> None:
    with psycopg.connect(admin_database_url("postgres"), autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(TEST_DATABASE_NAME)
            )
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DATABASE_NAME)))


def drop_database() -> None:
    with psycopg.connect(admin_database_url("postgres"), autocommit=True) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(TEST_DATABASE_NAME)
            )
        )


def migrate_database() -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def test_database():
    create_database()
    migrate_database()

    from app.db.seed import seed_reference_data
    from app.db.session import SessionLocal

    with SessionLocal() as session:
        seed_reference_data(session)

    yield TEST_DATABASE_URL

    from app.db.session import engine

    engine.dispose()
    drop_database()


@pytest.fixture
def client(test_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session(test_database):
    from app.db.session import engine

    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(autouse=True)
def reset_rate_limits():
    from app.core.rate_limit import reset_rate_limiters

    reset_rate_limiters()
    yield
    reset_rate_limiters()


SEEDED_ASSET_TYPE_CODES = (
    "lake",
    "pond",
    "tank",
    "stormwater_drain",
    "culvert",
    "inlet",
)


@pytest.fixture(autouse=True)
def clean_business_data(test_database):
    yield

    from app.db.session import SessionLocal
    from app.models.assets import Asset
    from app.models.auth import RefreshToken, User
    from app.models.health import HealthLog, Photo
    from app.models.operations import AuditLog, DuplicateCandidate, Notification
    from app.models.reference import AssetType, Campus
    from app.models.risk import RiskScore, WeatherDaily
    from app.models.tickets import MaintenanceRecord, Ticket, TicketEvent

    with SessionLocal() as session:
        for model in (
            DuplicateCandidate,
            Notification,
            MaintenanceRecord,
            TicketEvent,
            Ticket,
            Photo,
            HealthLog,
            RiskScore,
            WeatherDaily,
            AuditLog,
            Asset,
            Campus,
            RefreshToken,
            User,
        ):
            session.execute(delete(model))
        session.execute(delete(AssetType).where(AssetType.code.notin_(SEEDED_ASSET_TYPE_CODES)))
        session.commit()


@pytest.fixture
def user_factory(test_database):
    from app.core.security import hash_password
    from app.db.session import SessionLocal
    from app.models.auth import User
    from app.models.reference import Role

    def create_user(
        username: str,
        password: str = "correct-horse-battery-staple",
        role_name: str = "viewer",
        is_active: bool = True,
    ):
        with SessionLocal() as session:
            role = session.scalar(select(Role).where(Role.name == role_name))
            assert role is not None
            user = User(
                username=username,
                password_hash=hash_password(password),
                role_id=role.id,
                is_active=is_active,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            session.expunge(user)
        return user

    return create_user


@pytest.fixture
def login_headers(client):
    def login(username: str, password: str = "correct-horse-battery-staple"):
        response = client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return login


class FakeStorage:
    bucket = "campus-water-photos"

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    def get_bytes(self, key: str) -> bytes:
        return self.objects[key]

    def delete_object(self, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)

    def signed_url(self, key: str, expires_in: int | None = None) -> str:
        return f"https://storage.test/{key}?expires={expires_in or 300}"


@pytest.fixture
def fake_storage(test_database):
    from app.main import app
    from app.services.storage import get_storage

    storage = FakeStorage()
    app.dependency_overrides[get_storage] = lambda: storage
    try:
        yield storage
    finally:
        app.dependency_overrides.pop(get_storage, None)


@pytest.fixture
def image_bytes():
    from PIL import Image

    def make_image(color=(20, 110, 40), size=(320, 240), image_format="JPEG") -> bytes:
        buffer = BytesIO()
        Image.new("RGB", size, color).save(buffer, format=image_format)
        return buffer.getvalue()

    return make_image


@pytest.fixture
def campus_factory(test_database):
    from app.db.session import SessionLocal
    from app.models.reference import Campus
    from app.services.reference import point_wkt, polygon_wkt

    def create_campus(
        code: str | None = None,
        name: str = "Test Campus",
        latitude: float = 12.9716,
        longitude: float = 77.5946,
        with_boundary: bool = True,
    ):
        with SessionLocal() as session:
            campus = Campus(
                code=code or f"CMP-{uuid4().hex[:8].upper()}",
                name=name,
                boundary=(
                    polygon_wkt(
                        {
                            "type": "Polygon",
                            "coordinates": [
                                [
                                    [longitude - 0.01, latitude - 0.01],
                                    [longitude + 0.01, latitude - 0.01],
                                    [longitude + 0.01, latitude + 0.01],
                                    [longitude - 0.01, latitude + 0.01],
                                    [longitude - 0.01, latitude - 0.01],
                                ]
                            ],
                        }
                    )
                    if with_boundary
                    else None
                ),
                center=point_wkt(latitude, longitude),
                default_zoom=16,
                is_active=True,
            )
            session.add(campus)
            session.commit()
            session.refresh(campus)
            session.expunge(campus)
        return campus

    return create_campus


@pytest.fixture
def asset_factory(test_database):
    from geoalchemy2.shape import from_shape
    from shapely.geometry import Point

    from app.db.session import SessionLocal
    from app.models.assets import Asset
    from app.models.reference import AssetType, Campus

    def create_asset(
        created_by: int,
        campus_id: int | None = None,
        asset_code: str | None = None,
        name: str = "Test drain",
        latitude: float = 12.9716,
        longitude: float = 77.5946,
        is_active: bool = True,
    ):
        with SessionLocal() as session:
            if campus_id is None:
                campus = Campus(
                    code=f"CMP-{uuid4().hex[:8].upper()}",
                    name="Asset Test Campus",
                    is_active=True,
                )
                session.add(campus)
                session.flush()
                campus_id = campus.id
            asset_type = session.scalar(
                select(AssetType).where(AssetType.code == "stormwater_drain")
            )
            assert asset_type is not None
            asset = Asset(
                asset_code=asset_code or f"AST-{uuid4().hex[:8].upper()}",
                name=name,
                asset_type_id=asset_type.id,
                campus_id=campus_id,
                description="Test asset",
                location=from_shape(Point(longitude, latitude), srid=4326),
                location_accuracy_m=3.5,
                is_active=is_active,
                created_by=created_by,
            )
            session.add(asset)
            session.commit()
            session.refresh(asset)
            session.expunge(asset)
        return asset

    return create_asset
