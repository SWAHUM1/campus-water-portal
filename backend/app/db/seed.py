from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.reference import AssetType, Role

ROLES = (
    ("admin", "Full administrative access"),
    ("field_user", "Can register assets, log health, and work assigned tickets"),
    ("viewer", "Read-only access to operational data"),
)

ASSET_TYPES = (
    ("lake", "Lake", "Natural or constructed lake"),
    ("pond", "Pond", "Small standing water body"),
    ("tank", "Tank", "Storage tank or sump"),
    ("stormwater_drain", "Stormwater drain", "Open or covered stormwater drain"),
    ("culvert", "Culvert", "Drain crossing under a road or embankment"),
    ("inlet", "Inlet", "Drain inlet or grate"),
)


def seed_reference_data(db: Session) -> dict[str, int]:
    created = {"roles": 0, "asset_types": 0}

    for name, description in ROLES:
        if db.scalar(select(Role).where(Role.name == name)) is None:
            db.add(Role(name=name, description=description))
            created["roles"] += 1

    for code, name, description in ASSET_TYPES:
        if db.scalar(select(AssetType).where(AssetType.code == code)) is None:
            db.add(AssetType(code=code, name=name, description=description))
            created["asset_types"] += 1

    db.commit()
    return created


def main() -> None:
    with SessionLocal() as db:
        created = seed_reference_data(db)
    print(
        f"Seed complete: roles +{created['roles']}, asset_types +{created['asset_types']}",
    )


if __name__ == "__main__":
    main()
