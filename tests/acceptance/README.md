# Acceptance tests

AI-assisted acceptance checks run on 28 Nov 2026 against the backend at tag `final-demo` (commit c5a30e4).
They were written with an AI assistant while preparing the report, not by the team.

| File | What it is |
|---|---|
| `scenarios.py` | 17 REST checks (Python 3, standard library only) run as the seeded users |
| `results.json` | Output of `scenarios.py`: 14 of 17 passed |
| `axe-results.json` | Accessibility scan (Playwright + axe-core) of 31 web pages, light and dark theme: no violations |

The script that produced `axe-results.json` (`axe-run.js`) belongs to the web frontend and is not included here.

## Running the REST scenarios

Use a fresh database each time, because the script creates orders:

```bash
docker compose down -v && docker compose up --build
python3 tests/acceptance/scenarios.py tests/acceptance/results.json
```

## Known defects (the 3 failing checks)

All three only appear when requests arrive at the same moment; sequential requests behave correctly.

- **C1** 10 parallel orders for a ticket type with quantity 1 issue 4 tickets. `createOrder` reads `sold` and writes it later without a lock.
- **C2** one ticket scanned at 5 gates at once is admitted twice. Check-in reads the status, then writes it without a lock.
- **C3** a promo limited to 1 redemption is accepted by 10 parallel orders.

Fix: the same approach as `SeatRepository`, `@Lock(PESSIMISTIC_WRITE)` on the ticket type, ticket and campaign lookups,
or an atomic `UPDATE ... SET sold = sold + 1 WHERE sold < quantity`.
