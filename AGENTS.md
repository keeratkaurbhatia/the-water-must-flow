# Working agreement

## HARD RULES
1. Real data only. Never generate, simulate or hand-write data rows. Test fixtures are tiny real excerpts (under 1 MB) with a manifest entry. If a real fixture does not exist yet, write the test so it skips with a message naming the missing fixture, and list it under Questions in the PR description.
2. Assume the sandbox cannot reach the internet or hold large datasets. Do not download them. Write code for real files the human produces by running notebooks in Google Colab.
3. Scope: only what the PR lists, under 400 changed lines excluding notebooks and fixtures. Do not refactor other modules. Do not change a threshold, target or config value to make a check pass.
4. Honesty: if an acceptance target is missed, report the real number and likely reason. Never tune a metric to pass.
5. Every assumption lives in `config/*.yaml` with a comment and a source link. Nothing magic in code.
6. Every data file gets a manifest entry: SHA-256, source URL, licence, retrieval time (UTC). Loaders refuse a file whose hash does not match.
7. Python 3.11 with type hints, ruff and pytest. Web code is strict TypeScript with eslint and vitest. Seed all randomness.
8. No secrets in git. Keys come from `.env` locally and from `google.colab.userdata` in notebooks.
9. If an ambiguity could change correctness, pick the safest default, implement it, and list the question in the PR description.
10. **GIT WORKFLOW:** the human owns all git history. Work on the branch named in the task. Never run `git commit`, `git push`, `git merge`, `git rebase` or `git reset`, and never open or edit a PR. Leave changes uncommitted. When done, run `make lint` and `make test`, then report the branch, `git status --short`, and a draft PR description.

## NOTEBOOK CONTRACT
Applies when a PR lists a notebook; PR-01 has none.
- The human runs notebooks in Google Colab. Keep them thin: logic lives in `engine/arrakis` and is unit-tested.
- Cell 1: setup. Clone this PR branch, pip install -e . with pinned versions, mount Drive if needed, read keys from Colab secrets.
- Idempotent and resumable: checkpoints on Drive, skip finished steps on rerun.
- Large outputs go on Drive under `/content/drive/MyDrive/arrakis/`. Small outputs (reports, fixtures under 1 MB, manifest patch) go in `handoff/`, zipped.
- A top markdown cell states expected run time, downloads, and failure guidance.
- Last cell is a Verification cell. Run every acceptance check and print check, target, measured, PASS/FAIL. Write `reports/<pr>_summary.json` first, then raise on failure.
- Commit notebooks with outputs cleared except the Verification table.

## TESTS
`make lint` and `make test` pass in CI without network access or large data. `make test-strict` fails on any skipped test.

## Repo layout
`AGENTS.md`, `README.md`, `Makefile`, `pyproject.toml`, `.env.example`, `LICENSE`, `.pre-commit-config.yaml`; `config/`; `data/MANIFEST.json`, `data/raw/`, `data/processed/`; `engine/arrakis/{integrity,ingest,features,models,conformal,geo,harm,routing,dispatch,placement,mentat}/`; `api/`; `web/`; `notebooks/`; `reports/`; `video/`; `deck/`; `tools/`; `.github/workflows/ci.yml`.

One PR is one task from the plan, ideally under 400 changed lines. Use real data only; every dataset has a manifest entry; every assumption lives in `config/*.yaml` with a source note; seed all randomness; `make reproduce` regenerates every reported number; heavy downloads run in Colab notebooks and CI never downloads large data. If a target is missed, report the real number. The product is **The Water Must Flow** (short form **Water Must Flow**); the Python package and CLI stay `arrakis`.

## PR DESCRIPTION TEMPLATE
- Goal
- What changed
- How to run it
- Results with real numbers
- Acceptance checklist (tick only if verified)
- Assumptions touched
- Questions
