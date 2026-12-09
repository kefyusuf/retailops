"""Locust load profile (M5.3): health endpoints + authenticated run creation.

Run locally against the Compose stack::

    docker compose up -d --build
    uv run locust -f evaluations/load/locustfile.py --host http://127.0.0.1:8000 \\
        --headless -u 2 -r 1 --run-time 30s --csv evaluations/reports/load/locust

The seeded analyst password is read from LOCUST_PASSWORD (local demo default
matches .env.example). Each run creation uses a fresh idempotency key.
"""

import os
import uuid

from locust import HttpUser, between, task


class RetailOpsUser(HttpUser):
    wait_time = between(0.1, 0.5)

    def on_start(self) -> None:
        response = self.client.post(
            "/auth/token",
            json={
                "user_id": "analyst-ist",
                "password": os.getenv(
                    "LOCUST_PASSWORD", "change-me-local-seed-password"
                ),
            },
        )
        token = response.json().get("access_token", "")
        self.headers = {"Authorization": f"Bearer {token}"}

    @task(3)
    def health_live(self) -> None:
        self.client.get("/health/live", name="/health/live")

    @task(2)
    def health_ready(self) -> None:
        self.client.get("/health/ready", name="/health/ready")

    @task(1)
    def create_inventory_run(self) -> None:
        with self.client.post(
            "/runs",
            headers=self.headers,
            json={
                "request_text": "Inventory risk for SKU-1042 at IST-001",
                "client_idempotency_key": f"locust-{uuid.uuid4().hex}",
            },
            name="POST /runs",
            catch_response=True,
        ) as response:
            if response.status_code not in (202, 200):
                response.failure(f"unexpected status {response.status_code}")
