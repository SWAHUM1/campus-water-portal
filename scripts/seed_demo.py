"""Populate a local instance with clearly-labelled DEMO data.

This exercises the real API (auth, assets, photo uploads, confirmations, tickets,
notifications, risk scoring, duplicate scanning) so every screen has data. It is
not a dataset and its outputs must never be reported as model results.

Usage:
    backend/.venv/bin/python scripts/seed_demo.py
    backend/.venv/bin/python scripts/seed_demo.py --base-url http://127.0.0.1:8001/api/v1
"""

from __future__ import annotations

import argparse
import io
import sys
from datetime import UTC, datetime, timedelta

import httpx
from PIL import Image, ImageDraw

ADMIN = ("admin", "CampusWater!2026")
FIELD = ("field", "FieldUser!2026")
VIEWER = ("viewer", "ViewerUser!2026")

CAMPUS = {
    "code": "DEMO",
    "name": "Demo Campus (synthetic)",
    "description": "Synthetic demo campus for UI walkthroughs; not real data.",
    "center": {"latitude": 28.5449, "longitude": 77.1926},
    "default_zoom": 17,
    "total_known_assets": 12,
    "boundary": {
        "type": "Polygon",
        "coordinates": [
            [
                [77.1880, 28.5400],
                [77.1975, 28.5400],
                [77.1975, 28.5500],
                [77.1880, 28.5500],
                [77.1880, 28.5400],
            ]
        ],
    },
}

NORTH_CAMPUS = {
    "code": "DEMO-NORTH",
    "name": "Demo North Campus (synthetic)",
    "description": "Second synthetic campus for filter demonstrations.",
    "center": {"latitude": 28.5600, "longitude": 77.2100},
    "default_zoom": 16,
    "total_known_assets": 2,
    "boundary": None,
}

# (code, name, type, dlat, dlon, status, reporter, note, image_key)
MAIN_ASSETS = [
    ("DEMO-01", "Library North Drain", "stormwater_drain", 0.00050, 0.0005, "clear", "field", "Path clear after sweep.", "dup"),
    ("DEMO-02", "Library East Drain", "stormwater_drain", 0.00054, 0.0005, "clear", "admin", "Same photo submitted twice to demo duplicate review.", "dup"),
    ("DEMO-03", "Hostel A Inlet", "inlet", 0.0012, -0.0006, "clear", "field", "Grate open, minor leaves.", "a"),
    ("DEMO-04", "Hostel B Drain", "stormwater_drain", 0.0015, -0.0009, "partial", "field", "Half covered by silt.", "b"),
    ("DEMO-05", "Academic Block Culvert", "culvert", 0.0009, -0.0014, "partial", "admin", "Slow flow, debris at mouth.", "c"),
    ("DEMO-06", "Sports Field Inlet", "inlet", -0.0008, 0.0011, "partial", "field", "Rejected demo: photo too dark to confirm.", "d"),
    ("DEMO-07", "Canteen Drain", "stormwater_drain", -0.0011, 0.0004, "clear", "admin", "Cleared this morning.", "e"),
    ("DEMO-08", "Main Gate Drain", "stormwater_drain", 0.0000, 0.0000, "blocked", "field", "Plastic waste blocking the grate.", "f"),
    ("DEMO-09", "Main Gate Culvert", "culvert", 0.00005, 0.0000, "blocked", "admin", "Water backing up, needs crew.", "g"),
    ("DEMO-10", "Main Gate Inlet", "inlet", 0.00010, 0.0000, "blocked", "field", "Fully obstructed by silt.", "h"),
    ("DEMO-11", "Pond Outlet", "pond", -0.0020, -0.0018, "overflow", "admin", "Pond spilling over the bank.", "i"),
    ("DEMO-12", "Pond Inlet", "pond", -0.0022, -0.0016, "overflow", "field", "Pending demo report awaiting review.", "j"),
]

NORTH_ASSETS = [
    ("DEMO-N-01", "North Lake Edge", "lake", 0.0002, 0.0002, "clear", "field", "Water below bank.", "k"),
    ("DEMO-N-02", "North Tank Overflow", "tank", -0.0003, 0.0005, "partial", "admin", "Minor seepage at tank base.", "l"),
]

COLORS = {
    "clear": (46, 125, 50),
    "partial": (245, 124, 0),
    "blocked": (198, 40, 40),
    "overflow": (21, 101, 192),
}


class ApiError(RuntimeError):
    pass


def make_photo(label: str, key: str) -> bytes:
    color = COLORS[label]
    image = Image.new("RGB", (900, 640), (232, 238, 232))
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 20, 880, 620], outline=color, width=8)
    draw.rectangle([60, 80, 840, 360], fill=color)
    draw.text((70, 400), f"DEMO PHOTO {key.upper()} — {label.upper()}", fill=(20, 20, 20))
    draw.text((70, 440), "Synthetic image for local UI testing only.", fill=(60, 60, 60))
    draw.text((70, 480), "Not a real campus asset and not training data.", fill=(60, 60, 60))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


def api(client: httpx.Client, method: str, path: str, token: str, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.request(method, path, headers=headers, **kwargs)
    if response.status_code >= 400:
        raise ApiError(f"{method} {path} -> {response.status_code}: {response.text[:500]}")
    return response.json() if response.content else None


def login(client: httpx.Client, username: str, password: str) -> tuple[str, dict]:
    data = api(client, "POST", "/auth/login", "", json={"username": username, "password": password})
    return data["access_token"], data["user"]


def ensure_user(client: httpx.Client, admin_token: str, username: str, password: str, role: str):
    users = api(client, "GET", "/users", admin_token, params={"q": username, "page_size": 100})["items"]
    for user in users:
        if user["username"].lower() == username.lower():
            return user
    created = api(
        client,
        "POST",
        "/users",
        admin_token,
        json={"username": username, "password": password, "role": role},
    )
    print(f"  created user {username} ({role})")
    return created


def ensure_campus(client: httpx.Client, admin_token: str, spec: dict) -> dict:
    campuses = api(client, "GET", "/campuses", admin_token, params={"page_size": 100})["items"]
    for campus in campuses:
        if campus["code"] == spec["code"]:
            return campus
    payload = {k: v for k, v in spec.items() if v is not None}
    campus = api(client, "POST", "/campuses", admin_token, json=payload)
    print(f"  created campus {campus['code']} (id={campus['id']})")
    return campus


def existing_assets(client: httpx.Client, token: str) -> dict[str, dict]:
    items = api(client, "GET", "/assets", token, params={"page_size": 100})["items"]
    return {item["asset_code"]: item for item in items}


def ensure_assets(client, admin_token, campus, specs, type_ids, known):
    for code, name, type_code, dlat, dlon, *_ in specs:
        if code in known:
            continue
        asset = api(
            client,
            "POST",
            "/assets",
            admin_token,
            json={
                "asset_code": code,
                "name": name,
                "asset_type_id": type_ids[type_code],
                "campus_id": campus["id"],
                "description": "Synthetic demo asset; not real campus infrastructure.",
                "latitude": campus["center"]["latitude"] + dlat,
                "longitude": campus["center"]["longitude"] + dlon,
                "location_accuracy_m": 4.5,
                "notes": "DEMO data for UI walkthroughs.",
            },
        )
        known[code] = asset
        print(f"  created asset {code}")


def create_log(client, token, asset, status, note, photo, observed_at):
    response = client.post(
        "/health-logs",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "asset_id": str(asset["id"]),
            "observed_at": observed_at.isoformat(),
            "latitude": str(asset["location"]["latitude"]),
            "longitude": str(asset["location"]["longitude"]),
            "location_accuracy_m": "4.5",
            "notes": note,
        },
        files=[("photos", (f"{asset['asset_code']}.jpg", photo, "image/jpeg"))],
    )
    if response.status_code >= 400:
        raise ApiError(f"POST /health-logs -> {response.status_code}: {response.text[:500]}")
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001/api/v1")
    args = parser.parse_args()

    photos = {
        "a": "clear", "b": "partial", "c": "partial", "d": "partial", "e": "clear",
        "f": "blocked", "g": "blocked", "h": "blocked", "i": "overflow", "j": "overflow",
        "k": "clear", "l": "partial", "dup": "clear",
    }
    photos = {key: make_photo(label, key) for key, label in photos.items()}

    with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
        print("Logging in as admin...")
        admin_token, admin_user = login(client, *ADMIN)
        worker_field = ensure_user(client, admin_token, FIELD[0], FIELD[1], "field_user")
        ensure_user(client, admin_token, VIEWER[0], VIEWER[1], "viewer")
        field_token, field_user = login(client, *FIELD)

        print("Ensuring campuses and assets...")
        campus = ensure_campus(client, admin_token, CAMPUS)
        north = ensure_campus(client, admin_token, NORTH_CAMPUS)
        types = api(client, "GET", "/asset-types", admin_token, params={"page_size": 100})["items"]
        type_ids = {item["code"]: item["id"] for item in types}
        known = existing_assets(client, admin_token)
        ensure_assets(client, admin_token, campus, MAIN_ASSETS, type_ids, known)
        ensure_assets(client, admin_token, north, NORTH_ASSETS, type_ids, known)

        tokens = {"field": field_token, "admin": admin_token}
        logs: list[tuple[dict, str]] = []
        print("Creating demo reports...")
        for index, spec in enumerate(MAIN_ASSETS + NORTH_ASSETS):
            code, _name, _type, _dlat, _dlon, status, reporter, note, image_key = spec
            asset = known[code]
            existing = api(
                client, "GET", "/health-logs", admin_token,
                params={"asset_id": asset["id"], "page_size": 1},
            )["items"]
            if existing:
                logs.append((existing[0], status))
                continue
            observed = datetime.now(UTC) - timedelta(days=14 - index, hours=index)
            log = create_log(client, tokens[reporter], asset, status, note, photos[image_key], observed)
            logs.append((log, status))
            print(f"  report {log['id']} for {code} ({status}, {reporter})")

        print("Confirming reports and creating tickets...")
        ticket_ids: list[int] = []
        for log, status in logs:
            if log.get("review_status") != "pending":
                if log.get("ticket"):
                    ticket_ids.append(log["ticket"]["id"])
                continue
            if status == "overflow" and log["asset_id"] == known["DEMO-12"]["id"]:
                print("  leaving DEMO-12 report pending for the review demo")
                continue
            if status == "partial" and log["asset_id"] == known["DEMO-06"]["id"]:
                api(client, "PATCH", f"/health-logs/{log['id']}/reject", admin_token,
                    json={"notes": "Rejected demo report: photo too dark."})
                print("  rejected DEMO-06 report")
                continue
            confirmed = api(
                client, "PATCH", f"/health-logs/{log['id']}/confirm", admin_token,
                json={"final_status": status, "notes": "DEMO confirmation."},
            )
            if confirmed.get("ticket"):
                ticket_ids.append(confirmed["ticket"]["id"])
        print(f"  tickets: {ticket_ids}")

        if ticket_ids:
            print("Driving ticket lifecycle...")

            def status_of(ticket_id: int) -> str:
                return api(client, "GET", f"/tickets/{ticket_id}", admin_token)["status"]

            t0 = ticket_ids[0]
            if status_of(t0) == "open":
                api(client, "POST", f"/tickets/{t0}/assign", admin_token, json={"assigned_to": field_user["id"]})
                api(client, "POST", f"/tickets/{t0}/acknowledge", field_token)
                api(client, "POST", f"/tickets/{t0}/comments", field_token,
                    json={"note": "Crew dispatched; clearing plastic waste."})
                api(client, "POST", f"/tickets/{t0}/resolve", field_token,
                    json={"resolution_notes": "Grate cleared and flow restored."})
                api(client, "POST", f"/tickets/{t0}/close", admin_token)

            if len(ticket_ids) > 1:
                t1 = ticket_ids[1]
                if status_of(t1) == "open":
                    api(client, "PATCH", f"/tickets/{t1}", admin_token,
                        json={"priority": "high", "due_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()})
                    api(client, "POST", f"/tickets/{t1}/assign", admin_token, json={"assigned_to": field_user["id"]})
                    api(client, "POST", f"/tickets/{t1}/acknowledge", field_token)
                    api(client, "PATCH", f"/tickets/{t1}", admin_token, json={"status": "in_progress"})
                    api(client, "POST", f"/tickets/{t1}/comments", field_token,
                        json={"note": "Silt removal underway; pump requested."})

            if len(ticket_ids) > 2:
                t2 = ticket_ids[2]
                if status_of(t2) == "open":
                    api(client, "PATCH", f"/tickets/{t2}", admin_token,
                        json={"priority": "critical", "description": "Escalated demo ticket for blocked inlet."})
                    api(client, "POST", f"/tickets/{t2}/comments", admin_token,
                        json={"note": "Site supervisor notified."})

            if len(ticket_ids) > 3:
                t3 = ticket_ids[3]
                if status_of(t3) == "open":
                    api(client, "PATCH", f"/tickets/{t3}", admin_token,
                        json={"status": "cancelled", "resolution_notes": "Duplicate demo incident."})

            print("Creating maintenance records...")
            existing_ticket_maintenance = api(
                client, "GET", "/maintenance-records", admin_token,
                params={"ticket_id": t0, "page_size": 1},
            )["total"]
            if not existing_ticket_maintenance:
                api(client, "POST", "/maintenance-records", admin_token, json={
                    "asset_id": known["DEMO-08"]["id"], "ticket_id": t0,
                    "activity_type": "Debris removal",
                    "description": "Removed plastic waste and flushed the drain.",
                    "performed_at": (datetime.now(UTC) - timedelta(hours=5)).isoformat(),
                })
            existing_asset_maintenance = api(
                client, "GET", "/maintenance-records", admin_token,
                params={"asset_id": known["DEMO-04"]["id"], "page_size": 1},
            )["total"]
            if not existing_asset_maintenance:
                api(client, "POST", "/maintenance-records", admin_token, json={
                    "asset_id": known["DEMO-04"]["id"],
                    "activity_type": "Silt clearing",
                    "description": "Scheduled preventive silt removal.",
                    "performed_at": (datetime.now(UTC) - timedelta(days=2)).isoformat(),
                })

        print("Refreshing weather (best effort)...")
        for target in (campus, north):
            try:
                api(client, "POST", "/weather/refresh", admin_token,
                    json={"campus_id": target["id"]}, timeout=30.0)
                print(f"  weather refreshed for {target['code']}")
            except Exception as exc:  # noqa: BLE001 - external provider, non-fatal
                print(f"  weather refresh skipped for {target['code']}: {exc}")

        print("Running risk scoring...")
        result = api(client, "POST", "/risk/run", admin_token, json={"campus_id": campus["id"]})
        print(f"  scored {result['scored_assets']} assets with {result['model_version']}")

        print("Scanning for duplicates...")
        scan = api(client, "POST", "/duplicates/scan", admin_token,
                   json={"campus_id": campus["id"], "include_photos": True, "include_assets": True})
        print(f"  new photo candidates={scan['new_photo_candidates']} asset candidates={scan['new_asset_candidates']}")

        print("\nVerification:")
        summary = api(client, "GET", "/analytics/summary", admin_token)
        coverage = api(client, "GET", "/analytics/coverage", admin_token)
        tickets = api(client, "GET", "/tickets", admin_token, params={"page_size": 100})["total"]
        notifications = api(client, "GET", "/notifications", admin_token)["total"]
        audit = api(client, "GET", "/audit-logs", admin_token, params={"page_size": 1})["total"]
        duplicates = api(client, "GET", "/duplicates", admin_token)["total"]
        hotspots = api(client, "GET", "/analytics/hotspots", admin_token)["total"]
        risk = api(client, "GET", "/risk/ranking", admin_token)["total"]
        pending = api(client, "GET", "/health-logs", admin_token,
                      params={"review_status": "pending", "page_size": 1})["total"]
        print(f"  confirmed_logs={summary.get('confirmed_logs')} tickets={tickets} "
              f"notifications={notifications} audit_events={audit}")
        print(f"  coverage={coverage.get('coverage')} duplicates={duplicates} "
              f"hotspots={hotspots} risk_scores={risk} pending_reviews={pending}")
        print(f"\nAccounts: admin/{ADMIN[1]}  field/{FIELD[1]}  viewer/{VIEWER[1]}")
        print("Open http://127.0.0.1:8080 and sign in.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
