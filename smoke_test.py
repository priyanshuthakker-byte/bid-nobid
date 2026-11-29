import requests

BASE = "http://127.0.0.1:10000"

TESTS = [
    ("GET", "/healthz", None),
    ("GET", "/health", None),
    ("GET", "/dashboard", None),
    ("GET", "/analytics", None),
    ("GET", "/profile", None),
    ("GET", "/diagnose", None),
    ("GET", "/tender/DOES-NOT-EXIST", None),   # must be 404, never 500
    # read-only on purpose — the old version wrote a fake tender "SMOKE1" into the live DB
]


def main():
    failed = 0
    for method, path, body in TESTS:
        try:
            resp = requests.request(method, BASE + path, json=body, timeout=15)
            ok = resp.status_code < 500
            print(f"{method:4} {path:40} {resp.status_code} {'OK' if ok else 'FAIL'}")
            if not ok:
                failed += 1
        except Exception as exc:
            failed += 1
            print(f"{method:4} {path:40} ERROR {exc}")

    if failed:
        raise SystemExit(1)
    print("Smoke test passed.")


if __name__ == "__main__":
    main()
