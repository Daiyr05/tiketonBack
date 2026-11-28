# Acceptance tests

AI-assisted acceptance checks run on 28 Nov 2026 against the backend at tag `final-demo` (commit c5a30e4).
They were written with an AI assistant while preparing the report, not by the team.

| File | What it is |
|---|---|
| `scenarios.py` | 17 REST checks (Python 3, standard library only) run as the seeded users |
| `results.json` | Output of `scenarios.py` at `final-demo`: 14 of 17 passed |
| `results-after-fix.json` | Output after the concurrency fix: 17 of 17 passed |
| `axe-results.json` | Accessibility scan (Playwright + axe-core) of 31 web pages, light and dark theme: no violations |

The script that produced `axe-results.json` (`axe-run.js`) belongs to the web frontend and is not included here.

## Running the REST scenarios

Use a fresh database each time, because the script creates orders:

```bash
docker compose down -v && docker compose up --build
python3 tests/acceptance/scenarios.py tests/acceptance/results.json
```

## Concurrency defects found at `final-demo`, now fixed

The 3 checks that failed at `final-demo` only failed when requests arrived at the same moment;
sequential requests were always correct.

- **C1** 10 parallel orders for a ticket type with quantity 1 issued 4 tickets: `createOrder` read `sold` and wrote it later without a lock.
- **C2** one ticket scanned at 5 gates at once was admitted twice: check-in read the status, then wrote it without a lock.
- **C3** a promo limited to 1 redemption was accepted by 10 parallel orders.

Fix: the same approach as `SeatRepository`. Each flow now locks the row it decides on with `SELECT ... FOR UPDATE`
before reading it: ticket types in `createOrder` (in id order, so parallel orders can't deadlock), the promo campaign
(locked and reloaded), the ticket in scan / manual check-in / undo, and the order in pay / cancel / refund.
After the fix the script passed 17 of 17 on three separate fresh-database runs, and a one-use promo raced by
12 parallel orders across 4 different ticket types was accepted exactly once.
