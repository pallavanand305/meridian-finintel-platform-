"""Load test: query + companies read paths through the gateway.

Run against staging only:
  locust -f tests/load/locustfile.py --host https://api.staging.meridian.example.com \
    --users 200 --spawn-rate 10 --run-time 10m --headless
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, task

TOKEN = os.environ.get("MERIDIAN_LOAD_TOKEN", "")
QUESTIONS = [
    "What are the principal supply chain risks?",
    "How did revenue and margins change year over year?",
    "What litigation and regulatory matters are disclosed?",
    "Which executives lead the company?",
    "What are the main competitive threats?",
]
CIKS = ["320193", "789019", "1018724"]


class ResearchUser(HttpUser):
    wait_time = between(0.5, 2.0)
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}

    @task(5)
    def query(self):
        self.client.post(
            "/v1/query",
            json={
                "question": random.choice(QUESTIONS),
                "top_k": 8,
                "filters": {"company_ciks": [random.choice(CIKS)]},
            },
            headers=self.headers,
            name="/v1/query",
        )

    @task(2)
    def companies(self):
        self.client.get("/v1/companies", headers=self.headers, name="/v1/companies")

    @task(1)
    def health(self):
        self.client.get("/healthz", name="/healthz")
