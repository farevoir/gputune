# gputune

- Tests: `.\.venv\Scripts\python -m pytest` (must pass before any change to `afterburner.py` or `curve.py`).
- Executable: `.\packaging\build_exe.ps1` → `dist\gputune.exe`. A release needs the version bumped in both `pyproject.toml` and `src/gputune/__init__.py` (the release workflow checks they match the tag).
- `.cfg` format and its traps: `docs/afterburner-cfg.md`. Any new finding about the format goes there, with a test against a real fixture.
- `tests/fixtures/` holds real `.cfg` files: keep them untouched; add new fixtures for new cards.
- User-facing claims in `docs/fundamentals.md` carry a **[measured]** or **[source]** tag.
- The user skill lives in `skills/gpu-tuning/SKILL.md`; keep its commands in sync with `cli.py`.
- `gputune guide` decides with `rules.py` only (pure, tested); keep hardware and user I/O in `guide.py` behind `Console`/`Backend` so `tests/test_guide.py` can run whole sessions against a simulated GPU. A new rule needs a test and a pointer to `docs/fundamentals.md`.
