# gputune

- Tests: `.\.venv\Scripts\python -m pytest` (must pass before any change to `afterburner.py` or `curve.py`).
- `.cfg` format and its traps: `docs/afterburner-cfg.md`. Any new finding about the format goes there, with a test against a real fixture.
- `tests/fixtures/` holds real `.cfg` files: keep them untouched; add new fixtures for new cards.
- User-facing claims in `docs/fundamentals.md` carry a **[measured]** or **[source]** tag.
- The user skill lives in `skills/gpu-tuning/SKILL.md`; keep its commands in sync with `cli.py`.
