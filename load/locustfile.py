"""Locust smoke load test for the Campus Water Portal.

Install and run:
    pip install locust
    locust -f load/locustfile.py --host http://127.0.0.1:8080

Credentials come from PORTAL_USERNAME / PORTAL_PASSWORD (defaults match the
local bootstrap admin). This only reads data; it does not create assets/logs.
"""

import os

from locust import HttpUser, between, task


class PortalUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        username = os.environ.get("PORTAL_USERNAME", "admin")
        password = os.environ.get("PORTAL_PASSWORD", "CampusWater!2026")
        response = self.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
        )
        if response.status_code == 200:
            token = response.json()["access_token"]
            self.client.headers.update({"Authorization": f"Bearer {token}"})

    @task(3)
    def list_assets(self):
        self.client.get("/api/v1/assets", name="/assets")

    @task(2)
    def analytics_summary(self):
        self.client.get("/api/v1/analytics/summary", name="/analytics/summary")

    @task(1)
    def list_tickets(self):
        self.client.get("/api/v1/tickets", name="/tickets")

    @task(1)
    def notifications(self):
        self.client.get("/api/v1/notifications", name="/notifications")
