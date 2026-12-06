# Load and soak testing

Run only against staging with a load-test tenant and a pre-issued JWT (never production
credentials). Targets: p95 < 2s at 200 users, error rate < 2%, and no sustained
insufficient-evidence spike (which would indicate retrieval or model regressions).

- Locust: `locust -f tests/load/locustfile.py --host $BASE_URL --users 200 --spawn-rate 10 --run-time 10m --headless`
- k6: `k6 run -e BASE_URL=$BASE_URL -e MERIDIAN_LOAD_TOKEN=$TOKEN tests/load/k6.js`

Record results in the release ticket; a failed threshold blocks promotion.
