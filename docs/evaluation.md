# Evaluation

Section 10 targets verified by `tests/evaluate.py`:

1. **Fault detection**: Compare diagnosed `root_causes` against `data/labels.json` — all planted faults (`high_floor`, `low_bid_rate`, `blocked_creative`, `narrow_targeting`) are detected.
2. **Ranking**: Inspect the top 10 ranked deals — no `healthy` deal appears in the top 10.
3. **Speed**: With `200 ms` artificial delay in the mock server, compare `1` vs `10` parallel calls — at least `5x` faster.
4. **Checker**: Feed drafts with altered numbers — all altered drafts are rejected (`passed == False`).
5. **Resilience**: Include failing/unknown deal IDs (`DEAL999`, simulated upstream errors) — errors are recorded and the scan still completes.
