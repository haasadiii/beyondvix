# Release checklist

Status legend: [x] done and verified locally · [ ] open · (owner) needs an owner decision.

## Content and rights
- [x] Repository contains only original code, synthetic data and real synthetic-mode screenshots.
- [x] No research archive, archived forecasts, research-derived tables, manuscripts, PDFs, logs or personal data
      are tracked (`.gitignore` excludes `.local/`, `*.zip`, `*.pdf`, `*.docx`, `*.xlsx`, `.env*`).
- [x] Pre-commit scan of staged files: sizes, extensions and keyword grep (see the commit procedure below). This is
      not a guarantee of perfect secret detection.
- [x] (owner) Licence: MIT for original software code only (`LICENSE`); exclusions in `NOTICE.md`.
- [ ] (owner) Credit wording for the underlying study in README.
- [ ] (owner) Confirm that the research adapter may name archive member paths (`providers/research.py`) and that
      tests may cite the two theoretical illustration values (0.18931, 0.21722). These are exact values of a
      hypothetical example, not data.
- [x] (owner) Private GitHub repository approved and pushed; repository-local noreply commit identity.

## Quality gates
- [x] `ruff check src tests` passes.
- [x] `mypy src` passes.
- [x] `pytest -q` passes (78 passed; research tests skip).
- [x] Independent read-only reviews (scientific/numerical; product/security) completed and findings fixed.
- [x] Research parity (local): aggregate scores, coverage p-values and primary means within tolerance.
- [x] Browser smoke: all six tabs rendered in headless Chrome, in synthetic and research modes.
- [x] CI green on GitHub: run 49671919730 on f273866 (tests 3.11/3.12/3.13 + wheel job).
- [ ] Docker build: NOT RUN (Docker not installed; no Dockerfile shipped).
- [x] Clean-clone install + tests (fresh clone, fresh venv, same machine): 78 passed, 3 skipped.
- [ ] Clean-clone test on a second machine.

## Commit procedure
1. `git status --porcelain`, then stage an explicit allowlist only.
2. `git diff --cached --stat`. Check that no file exceeds 1 MB except the screenshots.
3. `git diff --cached | grep -iE "password|secret|token|api[_-]?key|@gmail|BEGIN .*PRIVATE"` must be empty.
4. Commit with the attribution line.
