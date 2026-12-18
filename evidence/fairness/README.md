# History gaps that never get a full page budget

[Run instructions](../README.md) · [Driver](probe.py) · [Base trace](base.jsonl) · [Patched trace](head.jsonl) · [Test changes](base-vs-head.json) · [Regression IDs](red-vs-head.json)

Run `bash evidence/replay.sh fairness` to compare `8dbfe3b` with `0ccd5cd`. The suite covers `tests/test_worker_matrix_*.py`.

Each room starts with one active gap. The real async scheduler gets a 10 s round and an 8 s maximum page timeout. The simulated fetch sleeps for the specified delay. A completed fetch returns one event and a new token. The fixture commits the page in memory. The driver verifies the token against the count of committed pages after every round. Each configuration runs once for as many rounds as there are rooms, concurrently with the other configurations.

| Rooms | Page delay | Rounds | Base pages per room | Patched pages per room |
|---:|---:|---:|---|---|
| 2 | 6 s | 2 | 1, 1 | 1, 1 |
| 3 | 6 s | 3 | 1, 1, 1 | 1, 1, 1 |
| 4 | 6 s | 4 | 2, 0, 2, 0 | 1, 1, 1, 1 |
| 6 | 6 s | 6 | 2, 0, 2, 0, 2, 0 | 1, 1, 1, 1, 1, 1 |
| 4 | 1 s | 4 | 4, 4, 4, 4 | 4, 4, 4, 4 |

In the four-room trace the base starts successive rounds in rooms 0, 2, 0, 2. Rooms 1 and 3 always get about four seconds. The patch starts in 0, 1, 2, 3. Both versions commit four pages and time out four times. Across the 15 slow rounds per revision, elapsed times ranged from 10.003 to 10.008 s on base and 10.002 to 10.016 s on the patch. These are observations of scheduling fairness, with no claim of faster live delivery.

The fixed-clock tests fail on the original implementation for four and six rooms. A third failure comes from the revised three-room retry order assertion. Two- and three-room progress controls pass on both. The experiment does not simulate room churn, network faults or a real Controller.
