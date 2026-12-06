import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "2m", target: 50 },
    { duration: "5m", target: 200 },
    { duration: "2m", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.02"],
    http_req_duration: ["p(95)<2000"],
  },
};

const BASE = __ENV.BASE_URL || "https://api.staging.meridian.example.com";
const TOKEN = __ENV.MERIDIAN_LOAD_TOKEN || "";

const questions = [
  "What are the principal supply chain risks?",
  "How did revenue and margins change year over year?",
  "What litigation matters are disclosed?",
];

export default function () {
  const payload = JSON.stringify({
    question: questions[Math.floor(Math.random() * questions.length)],
    top_k: 8,
  });
  const response = http.post(`${BASE}/v1/query`, payload, {
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${TOKEN}` },
    tags: { name: "/v1/query" },
  });
  check(response, {
    "status 200": (r) => r.status === 200,
    "has citations": (r) => {
      try {
        return Array.isArray(r.json("citations"));
      } catch (_) {
        return false;
      }
    },
  });
  sleep(1);
}
