# HTTP Lab v2 — Real requests, independent Oracle

This **fictional local-only** HTTP lab adds a real FastAPI/SQLite application to the standard-library simulation. It introduces no real retailer endpoints or authentication credentials.

## Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-http.txt
uvicorn http_api:app --app-dir lab --host 127.0.0.1 --port 8000
```

In another terminal, **baseline**:

```bash
curl -s http://127.0.0.1:8000/basket
```

## Vulnerable scenario

Reset and send exactly **two requests concurrently**. The intentionally vulnerable endpoint uses a 2-party barrier for a deterministic stale-read demonstration; sending only one request produces `503` after its timeout.

```bash
curl -s -X POST http://127.0.0.1:8000/lab/reset
curl -s -o /tmp/lab-a.txt -w 'A: %{http_code}\n' -X POST http://127.0.0.1:8000/basket/increment/vulnerable -H 'Content-Type: application/json' -d '{"delta":10}' &
curl -s -o /tmp/lab-b.txt -w 'B: %{http_code}\n' -X POST http://127.0.0.1:8000/basket/increment/vulnerable -H 'Content-Type: application/json' -d '{"delta":10}' &
wait
curl -s http://127.0.0.1:8000/basket
```

**Expected independent Oracle:** `quantity=110`, `invariant=VIOLATED`. Both POSTs return actual HTTP 200.

## Protected scenario

```bash
curl -s -X POST http://127.0.0.1:8000/lab/reset
curl -s -o /tmp/lab-a.txt -w 'A: %{http_code}\n' -X POST http://127.0.0.1:8000/basket/increment/safe -H 'Content-Type: application/json' -d '{"delta":10}' &
curl -s -o /tmp/lab-b.txt -w 'B: %{http_code}\n' -X POST http://127.0.0.1:8000/basket/increment/safe -H 'Content-Type: application/json' -d '{"delta":10}' &
wait
curl -s http://127.0.0.1:8000/basket
```

**Expected:** one actual HTTP 200, one 409; GET Oracle `quantity=100`, `invariant=RESPECTED`.

## Automated tests

```bash
python3 -m unittest discover -s tests -v
```

## Architectural explanation

```mermaid
sequenceDiagram
  participant A as Request A
  participant B as Request B
  participant DB as SQLite
  A->>DB: SELECT quantity (90)
  B->>DB: SELECT quantity (90)
  Note over A,B: Both validate +10 against 100
  A->>DB: UPDATE quantity = quantity + 10
  B->>DB: UPDATE quantity = quantity + 10
  Note over DB: GET /basket confirms 110
```

In the protected variant, the check is part of the same SQL `UPDATE` as the write, so only one +10 operation can succeed from 90.

### Limitations

- Barrier synchronization is a controlled teaching aid, not a realistic traffic model or evidence that arbitrary network scheduling will trigger the bug.
- This server has no authentication and must **only** be bound to `127.0.0.1`. It is not production-ready.
- `/lab/reset` is an intentionally unrestricted testing endpoint. Never deploy publicly.
- The tests use FastAPI TestClient (real HTTP request/response semantics via an in-process ASGI transport), not an internet-hosted API. The curl commands talk to a live local HTTP server.
