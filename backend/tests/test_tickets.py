PASSWORD = "correct-horse-battery-staple"


def _confirmed_ticket(client, headers, asset_id, image_bytes):
    draft = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset_id), "notes": "Blocked drain"},
        files=[("photos", ("blocked.jpg", image_bytes(), "image/jpeg"))],
    )
    assert draft.status_code == 201, draft.text
    confirmed = client.patch(
        f"/api/v1/health-logs/{draft.json()['id']}/confirm",
        headers=headers,
        json={"final_status": "blocked"},
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["ticket"]


def test_ticket_lifecycle_and_timeline(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    reporter = user_factory("TicketReporter", password=PASSWORD, role_name="field_user")
    assignee = user_factory("TicketAssignee", password=PASSWORD, role_name="field_user")
    user_factory("TicketAdmin", password=PASSWORD, role_name="admin")
    user_factory("TicketViewer", password=PASSWORD)
    reporter_headers = login_headers("TicketReporter", PASSWORD)
    assignee_headers = login_headers("TicketAssignee", PASSWORD)
    admin_headers = login_headers("TicketAdmin", PASSWORD)
    viewer_headers = login_headers("TicketViewer", PASSWORD)
    asset = asset_factory(created_by=reporter.id)

    ticket = _confirmed_ticket(client, reporter_headers, asset.id, image_bytes)
    ticket_id = ticket["id"]
    assert ticket["status"] == "open"
    assert ticket["priority"] == "high"

    unassigned_ack = client.post(
        f"/api/v1/tickets/{ticket_id}/acknowledge",
        headers=reporter_headers,
    )
    assert unassigned_ack.status_code == 403

    viewer_ack = client.post(
        f"/api/v1/tickets/{ticket_id}/acknowledge",
        headers=viewer_headers,
    )
    assert viewer_ack.status_code == 403

    assigned = client.post(
        f"/api/v1/tickets/{ticket_id}/assign",
        headers=admin_headers,
        json={"assigned_to": assignee.id},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["assigned_to"] == assignee.id

    acknowledged = client.post(
        f"/api/v1/tickets/{ticket_id}/acknowledge",
        headers=assignee_headers,
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "acknowledged"
    assert acknowledged.json()["acknowledged_at"] is not None

    commented = client.post(
        f"/api/v1/tickets/{ticket_id}/comments",
        headers=assignee_headers,
        json={"note": "Cleaning crew dispatched."},
    )
    assert commented.status_code == 201, commented.text
    assert commented.json()["event_type"] == "comment"

    resolved = client.post(
        f"/api/v1/tickets/{ticket_id}/resolve",
        headers=assignee_headers,
        json={"resolution_notes": "Debris removed."},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"] is not None
    assert resolved.json()["resolution_notes"] == "Debris removed."

    field_close = client.post(
        f"/api/v1/tickets/{ticket_id}/close",
        headers=assignee_headers,
    )
    assert field_close.status_code == 403

    closed = client.post(f"/api/v1/tickets/{ticket_id}/close", headers=admin_headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    assert closed.json()["closed_at"] is not None

    close_again = client.post(f"/api/v1/tickets/{ticket_id}/close", headers=admin_headers)
    assert close_again.status_code == 409
    assert close_again.json()["error"]["code"] == "TICKET_STATE_CONFLICT"

    timeline = client.get(f"/api/v1/tickets/{ticket_id}/timeline", headers=viewer_headers)
    assert timeline.status_code == 200
    event_types = [event["event_type"] for event in timeline.json()["items"]]
    assert event_types == [
        "created",
        "assigned",
        "acknowledged",
        "comment",
        "resolved",
        "closed",
    ]

    listed = client.get(
        "/api/v1/tickets",
        headers=viewer_headers,
        params={"asset_id": asset.id, "status": "closed"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    asset_tickets = client.get(f"/api/v1/assets/{asset.id}/tickets", headers=viewer_headers)
    assert asset_tickets.status_code == 200
    assert asset_tickets.json()["total"] == 1

    notifications = client.get("/api/v1/notifications", headers=assignee_headers)
    assert notifications.status_code == 200
    assert any(item["ticket_id"] == ticket_id for item in notifications.json()["items"])


def test_ticket_update_permissions_and_validation(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    image_bytes,
):
    reporter = user_factory("TicketUpdateReporter", password=PASSWORD, role_name="field_user")
    user_factory("TicketUpdateAdmin", password=PASSWORD, role_name="admin")
    reporter_headers = login_headers("TicketUpdateReporter", PASSWORD)
    admin_headers = login_headers("TicketUpdateAdmin", PASSWORD)
    asset = asset_factory(created_by=reporter.id)
    ticket = _confirmed_ticket(client, reporter_headers, asset.id, image_bytes)

    forbidden_priority = client.patch(
        f"/api/v1/tickets/{ticket['id']}",
        headers=reporter_headers,
        json={"priority": "critical"},
    )
    assert forbidden_priority.status_code == 403

    updated = client.patch(
        f"/api/v1/tickets/{ticket['id']}",
        headers=admin_headers,
        json={"priority": "critical", "description": "Escalated"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["priority"] == "critical"
    assert updated.json()["description"] == "Escalated"

    invalid_assignee = client.post(
        f"/api/v1/tickets/{ticket['id']}/assign",
        headers=admin_headers,
        json={"assigned_to": 999999},
    )
    assert invalid_assignee.status_code == 422
