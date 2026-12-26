# Race Conditions in E-commerce: Why HTTP 200 Is Not an Oracle

**A business-logic investigation using Hunter’s Loop 11.0, a reproducible lab, and an atomic fix.**

> **Scope and disclosure.** This article uses a completely fictional application and dataset. The included lab runs locally, makes no requests to external retailers, and is not a disclosure of a confirmed vulnerability in any company. The results below were verified by running the supplied code.

## The problem: two valid requests, one invalid outcome

Imagine a shopping cart that permits **at most 100 units of a single SKU**. The cart currently holds 90. Adding 10 is valid: `90 + 10 = 100`. A subsequent request to add another 10 should be rejected.

But what if both requests arrive at almost the same time? A backend might check the limit, accept both operations, and persist **110 units**. No account impersonation or malformed parameters are needed: the failure is in the time gap between checking a rule and changing state.

This is a **race condition**, specifically a **TOCTOU** (*Time of Check to Time of Use*) issue.

## 1. Define the operation and security boundary

A useful test begins with a falsifiable model, not an arbitrary burst of traffic:

| Component | Fictional lab definition |
|---|---|
| Actor | Shopper `lab-account-a` |
| Resource | Basket line `cart_items.id = 1` |
| Operation | Increment quantity by 10 |
| Initial state | `quantity = 90` |
| Business rule | Maximum 100 units per basket line |
| Security boundary | **State and time**, plus ownership |
| Invariant | `0 ≤ persisted_quantity ≤ 100` |
| Oracle | Independent SQLite query after both operations finish |

**Hypothesis:** if `quantity + delta ≤ 100` is validated separately from a later increment, two requests may approve the same stale quantity and violate the invariant.

## 2. Establish the baseline

First confirm what one legitimate operation does. Starting from 90, one `+10` should persist 100. A subsequent, sequential `+10` should not persist 110. This helps distinguish a broken quantity limit in general from one that breaks specifically under concurrency.

Every scenario in the accompanying lab starts with a **fresh quantity of 90**, ensuring that earlier runs cannot contaminate the test.

## 3. How the race happens

```mermaid
sequenceDiagram
    participant A as Request A (+10)
    participant B as Request B (+10)
    participant DB as Database
    A->>DB: Read quantity
    DB-->>A: 90
    B->>DB: Read quantity
    DB-->>B: 90
    Note over A,B: Both validate 90 + 10 ≤ 100
    A->>DB: Increment quantity +10
    B->>DB: Increment quantity +10
    Note over DB: Persisted quantity = 110
```

Each read and check can be correct in isolation. The defect is that the condition no longer describes the state **when the increment occurs**. To reproduce this deterministically, the local lab synchronizes the two workers *after* reading the value. That synchronization is local test instrumentation, not a bypass of an external security control.

A minimal vulnerable implementation looks like this:

```python
current = db.read_quantity(cart_item_id)
if current + delta <= 100:
    db.increment_quantity(cart_item_id, delta)  # Check and write are not atomic
    return 200
return 409
```

An important distinction: the second operation **increments** the stored value. If both workers simply overwrote the row with `100`, the result could instead be a lost update, not necessarily an exceeded limit. These are related but different concurrency defects.

## 4. Reproducible Python and SQLite lab

The included [`lab/race_lab.py`](lab/race_lab.py) only requires Python 3 and the standard library. It installs no packages and opens no network connections.

```bash
python3 lab/race_lab.py
```

**Output from the verified run:**

```text
mode=vulnerable; baseline=90; limit=100; requests=+10,+10
request_1: 200 accepted (validated stale quantity=90)
request_2: 200 accepted (validated stale quantity=90)
independent_oracle=110; invariant=VIOLATED
---
mode=safe; baseline=90; limit=100; requests=+10,+10
request_1: 200 accepted
request_2: 409 denied
independent_oracle=100; invariant=RESPECTED
```

Here, `200` and `409` are **status-like outcomes produced by local functions**, not responses from a live HTTP endpoint. The actual proof is the database state observed independently after the concurrent operations complete.

## 5. The Oracle is the source of truth

**HTTP 200 does not prove that the invariant was broken.** A real API may acknowledge an asynchronous request, return data generated before transaction commit, retry operations internally, or reject a change at persistence time. The response is a signal; it is not an authoritative postcondition.

| Final persisted value | Interpretation |
|---|---|
| `110` | **CONFIRMED in the vulnerable lab:** the limit was exceeded. |
| `100` | **PASSED in the safe run:** the limit held and one increment was denied. |
| `90` | Neither increment persisted; inspect validation, rollback, or setup. |
| Unavailable | **INCONCLUSIVE:** no independent Oracle. |

One PASSED run does not prove that every possible concurrent schedule is safe. Report only what the observed evidence supports.

## 6. Fix the rule at the write boundary

In this lab, a safe fix enforces **ownership and the quantity constraint in one atomic conditional update**:

```sql
UPDATE cart_items
SET quantity = quantity + :delta
WHERE id = :item_id
  AND owner_id = :authenticated_user
  AND quantity + :delta BETWEEN 0 AND 100;
```

The handler accepts the operation only when `rowcount == 1`. Otherwise, the write did not happen and the operation is rejected. SQLite executes the individual statement atomically and coordinates concurrent writes, so the second update evaluates its condition against the committed quantity.

A production system must also consider **shared inventory, reservations, distributed carts, expiry, idempotency, retries, and transaction isolation**. A per-line cart limit is not the same as a global inventory guarantee. A database `CHECK (quantity <= 100)` can provide defense in depth, but cannot replace ownership checks or enforce every business invariant.

## 7. Mapping the investigation to Hunter’s Loop 11.0

1. **Operation / family:** quantity increment / Race Condition.
2. **Flow:** shopper → basket → quantity mutation.
3. **Boundary:** persisted state, time, and object ownership.
4. **Request and Oracle:** `+10`, independent database read.
5. **Hypothesis:** the check and increment are not atomic.
6. **Baseline:** 90 → 100 with one legitimate operation.
7. **Minimal test:** two concurrent increments against the same starting state.
8. **Interpretation:** count neither `200` responses nor accepted operations as evidence of a bypass; query the final state.
9. **Decision:** CONFIRMED for the vulnerable implementation, PASSED for the safe one, **strictly within this lab**.

## 8. Lessons for an AppSec engineer

A meaningful concurrency test starts by **declaring the invariant**, controlling the initial state, inducing a specific race, and independently verifying the outcome. Offensive research identifies the temporal trust boundary; secure engineering moves the guarantee into an atomic operation at the persistence layer.

**Takeaway:** do not hunt for `200 OK` responses. Hunt for states that should be impossible. That mindset turns a burst of requests into a reproducible, defensible security investigation.

---

**Tags:** `Application Security` · `Race Conditions` · `TOCTOU` · `Business Logic` · `Python` · `SQLite` · `E-commerce`

**Editorial note:** original educational material; no real bug bounty finding or target implementation is disclosed.
