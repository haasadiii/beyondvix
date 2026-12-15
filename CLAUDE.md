# BeyondVIX — durable project rules

- Research/educational software. Never claim production, regulatory or trading validity.
- This repository contains ONLY original code and synthetic data. Never add research archives, archived
  forecasts, research-derived result tables, manuscripts, PDFs, logs or personal data. `.local/` is
  git-ignored and is where research parity output and research-mode screenshots go.
- Research mode must fail clearly without a configured local archive; never fall back to synthetic data.
- Never alter archived outcomes, sample definitions, score direction, units or labels. Lower FZ0 is better;
  paired differences are A − B, and a negative value favours A.
- Label every number by execution type: rescoring / new_execution / archived / exact_computation.
- G and E_j are not identifiable from observed paired losses; only the synthetic world (known DGP) may show them.
- The 2026 holdout is retrospective, not prospective. GJR-FHS is a post-holdout benchmark.
- Commit with an explicit allowlist of paths (never `git add .`). No pushes without owner confirmation.
- Checks before commit: `ruff check src tests`, `mypy src`, `pytest -q`.
