# Race Conditions in E-commerce: Why HTTP 200 Is Not an Oracle


**A self-contained, local TOCTOU security lab with a vulnerable implementation, an atomic fix, and independent verification of persisted state.**

> **Disclosure:** This is an original educational lab with fictional accounts and data. It does not disclose an issue in a real retailer or call external APIs. The original SQLite-only script prints simulated `200` and `409` statuses; the optional FastAPI v2 lab produces real local HTTP responses.

## Read the case study

- 🇬🇧 [English writeup](docs/README-EN.md)
- 🇪🇸 [Artículo en español](docs/README-ES.md)

## Quick start

**Requires:** Python 3.9+ for the original lab (standard library only). Optional HTTP extension requires FastAPI, Uvicorn, and HTTPX.

```bash
python3 lab/race_lab.py
python3 -m unittest discover -s tests -v
```

Expected final states with a per-line limit of 100 and starting quantity 90:

| Implementation | Requests | Independent database oracle | Invariant |
| --- | --- | ---: | --- |
| Vulnerable (separate check + write) | `+10`, `+10` | **110** | **VIOLATED** |
| Safe (atomic conditional SQL update) | `+10`, `+10` | **100** | **RESPECTED** |

The laboratory uses a `threading.Barrier` to reliably reproduce two stale reads. The result is checked by a separate SQLite query **after** both workers finish. The test is intentionally local and deterministic, and is not a measurement of real network concurrency.

## Real HTTP extension (v2)

The optional FastAPI lab exposes **actual HTTP** responses for two concurrent POSTs and a separate GET Oracle, using only localhost. See [HTTP Lab v2](docs/HTTP-LAB.md). Install `requirements-http.txt` to run the server and integration tests.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-http.txt
python3 -m unittest discover -s tests -v
uvicorn http_api:app --app-dir lab --host 127.0.0.1 --port 8000
```

## What this demonstrates

- A check-then-act (**TOCTOU**) race in basket quantity limits.
- Why accepted requests alone do not prove a business-logic violation.
- How an **independent oracle** confirms persisted state.
- How a single conditional `UPDATE` can enforce an invariant atomically in SQLite.
- How to describe both a vulnerable and a protected outcome without overstating impact.

## Project structure

```text
.
├── README.md
├── docs/
│   ├── README-EN.md
│   └── README-ES.md
├── requirements-http.txt
├── docs/HTTP-LAB.md
├── lab/
│   ├── http_api.py
│   ├── race_lab.py
│   └── README.md
├── tests/
│   ├── test_race_lab.py
│   └── test_http_api.py
└── .github/workflows/tests.yml
```

## Security and scope

Do not run concurrency testing against third-party services without authorization. The scripts supplied in this repository only access local temporary SQLite databases. No account IDs, production identifiers, authentication credentials, or unpublished bug bounty findings are included.

## About

Educational Application Security project demonstrating business-logic invariants, race conditions, and secure database updates.
