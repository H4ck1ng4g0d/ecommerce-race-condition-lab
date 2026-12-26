# Race Conditions in E-commerce: Why HTTP 200 Is Not an Oracle


**A self-contained, local TOCTOU security lab with a vulnerable implementation, an atomic fix, and independent verification of persisted state.**

> **Disclosure:** This is an original educational lab with fictional accounts and data. It does not disclose an issue in a real retailer or call external APIs. The `200` and `409` strings are simulated results, not network responses.

## Read the case study

- 🇬🇧 [English writeup](docs/README-EN.md)
- 🇪🇸 [Artículo en español](docs/README-ES.md)

## Quick start

**Requires:** Python 3.9+ (standard library only).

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
├── lab/
│   ├── race_lab.py
│   └── README.md
├── tests/
│   └── test_race_lab.py
└── .github/workflows/tests.yml
```

## Security and scope

Do not run concurrency testing against third-party services without authorization. The scripts supplied in this repository only access local temporary SQLite databases. No account IDs, production identifiers, authentication credentials, or unpublished bug bounty findings are included.

## About

Educational Application Security project demonstrating business-logic invariants, race conditions, and secure database updates.
