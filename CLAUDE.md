# SR NextGen

Spaced repetition prototype. Uses tightly scoped, structured LLM grading to evaluate
open-ended answers, diagnose missing subskills, and schedule reviews.

## Layout

- `srng_web/` — the Django app (the active codebase)
  - `config/` — settings (`settings.py` for dev/CI, `settings_production.py` for prod)
  - `accounts/` — sign-up and sign-in
  - `study_content/` — cards and tags
  - `acceptance_tests/` — owner-written tests that define required behaviour
    (read-only for you, see below)
- `tkinter_prototype/` — the original desktop prototype, kept for reference.
  Don't change it unless the task says to.

## Branches and PRs

- Start from `dev`. Work on your own branch and open the PR **into `dev`**.
- Never target, push to or merge into `main`. Only the owner merges `dev` into `main`,
  and every push to `main` deploys to production.
- Never merge a PR, including your own. Open it and stop; the owner reviews and merges.
- Never force-push or rewrite history that has been pushed.

## Running tests

Tests need PostgreSQL and `SRNG_DB_PASSWORD`; the cloud environment's setup script
provides both.

Before running tests in a cloud session, start Postgres and install dependencies:

```bash
service postgresql start
pip install -r srng_web/requirements-ci.txt
```

Then:

```bash
cd srng_web
python manage.py test
```

- Run the full test suite before opening a PR and say in the PR description whether
  it passed.
- New behaviour gets tests. Tests must not call real LLM APIs or other network
  services; mock them.
- `srng_web/acceptance_tests/` is the spec. Make the code pass these tests; never
  edit, delete, skip or work around them (for example by special-casing test inputs
  or changing what they import). If one looks wrong or impossible to satisfy, stop
  and explain why in the PR. A CI check rejects agent PRs that touch this folder.
- If you change a model, generate the migration (`python manage.py makemigrations`)
  and commit it in the same PR.

## Off limits

- `.github/` (CI and deploy), `srng_web/config/settings_production.py`, and anything
  else to do with deployment or AWS.
- `.claude/` and this file. If you think a rule here is wrong, say so in the PR
  instead of changing it.
- Secrets: never read `.env` files, never hardcode keys or passwords, never print
  environment variables.
- Dependencies: don't add or upgrade packages unless the task asks for it. If you
  must, update the `requirements-*.txt` files and explain why in the PR.

## Style

- Keep changes scoped to the task. Note unrelated problems in the PR description
  instead of fixing them.
- PR descriptions: what changed, why, how it was tested, and anything the reviewer
  should look at closely.
