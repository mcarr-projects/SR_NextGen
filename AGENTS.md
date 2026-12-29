# SR NextGen

A spaced repetition platform that uses tightly scoped, structured
LLM grading to evaluate open-ended answers, diagnose missing
subskills and schedule reviews.

This project is under active development with production deployment
in mind. Prioritize maintainability, data integrity, security and
backward compatibility when implementing changes.

## Layout

- `srng_web/` — active Django project
  - `config/` — `settings.py` for dev/CI and `settings_production.py` for production
  - `accounts/` — sign-up, sign-in and AI access approval
  - `study_content/` — cards, tags and decks
  - `acceptance_tests/` — owner-written behavioural specification, read-only
  - [test_matrices/](srng_web/test_matrices/README.md) — expected behaviour and test coverage
- `tkinter_prototype/` — original desktop prototype. Leave it unchanged
  unless the task explicitly includes it.

## Branches and PRs

- Start from `dev`. Work on your own branch and open the PR **into `dev`**.
- Never target, push to or merge into `main`. Only the owner merges `dev`
  into `main`. Every push to `main` deploys to production.
- Never merge a PR, including your own. Leave review and merging to the owner.
- Never force-push or rewrite pushed history.

## Feature planning

Before implementing a new user-facing feature, establish the intended user
and administrator workflows. Identify what the PR delivers, what is deferred
and the observable acceptance criteria. Ask about unresolved product decisions
before implementing the affected behaviour.

Discuss any proposal to substitute a framework-provided interface for custom
user-facing functionality with the owner first. Prefer small changes that
deliver usable functionality end to end unless the task specifies otherwise.

## Test matrices

Follow the [matrix conventions](srng_web/test_matrices/README.md) when changing
behaviour or tests.

- Review the relevant requirements, acceptance tests and matrix. Outline
  meaningful scenarios and missing cases before implementation.
- Create a matrix for the affected feature if needed. Keep it concise.
  A title and a single table can be sufficient.
- Verify coverage against actual assertions. Update affected rows, test
  references and index links in the same PR, including when tests move or
  are removed. Keep the review scoped to the change.
- Flag conflicts with owner requirements or acceptance tests. Ask the owner
  to resolve unclear behaviour. Never redefine a requirement to fit the code.

## Test organization

- Organize application tests under `<app>/tests/`, using
  `test_<feature>.py` filenames corresponding to the feature
  matrices under `test_matrices/<app>/<feature>.md`.
- Group related tests into descriptive test classes that correspond
  to matrix sections where practical.
- Keep test names descriptive of the behaviour being verified.
- Maintain a predictable relationship between test files and
  matrices so either can be located from the other.
- Cross-application workflow matrices may reference tests across
  multiple applications.
- Do not duplicate tests solely to mirror matrix organization.
- These conventions do not override restrictions on modifying
  owner-written acceptance tests.

## Model documentation

- Consult the repository-root `MODELS.md` before making model changes.
- Update `MODELS.md` in the same PR as changes to models, fields,
  relationships, constraints or documented design decisions.
- Organize documentation by Django application, with schema,
  relationships and constraints, and design decisions grouped
  within each application.
- Maintain a compact SQL-style schema listing, preferably one line
  per table, including column names, PostgreSQL types, primary keys,
  foreign keys, uniqueness and nullability.
- Document non-obvious design decisions and the reasons behind them.
  Avoid unnecessary explanations of routine implementation details.
- Give each design decision one authoritative location.
  Document cross-application relationships under the application
  containing the foreign key.
- Never invent design rationale. Mark unconfirmed reasoning as such
  and ask the owner for clarification.
- Distinguish established design decisions from proposed changes.

## Tests and migrations

New behaviour gets tests. Mock LLM APIs and other network services.
Never call live services from tests.

`srng_web/acceptance_tests/` is the owner's specification. Never edit, delete,
skip or work around these tests, including by special-casing inputs or changing
what the tests import. CI rejects agent PRs that touch this folder. If a test
appears wrong or impossible to satisfy, stop and explain the conflict to the
owner and in the PR if one exists.

Tests require PostgreSQL and `SRNG_DB_PASSWORD`. The cloud setup script
provides both. In a cloud session, run these commands from the repository root.

```bash
service postgresql start
pip install -r srng_web/requirements-ci.txt
```

For model changes, run `python manage.py makemigrations` from `srng_web/`.
Review the generated operations for unintended changes and commit any required
migrations with the model changes. Use Django to generate schema migrations
where possible. Explain manual migration code or edits in the PR. Get owner
approval before modifying previously committed migrations.

Before opening every PR, run both checks from the repository root as shown.

```bash
cd srng_web
python manage.py makemigrations --check --dry-run
python manage.py test
```

Investigate failures and fix issues introduced by the change. Report unrelated
failures or blocked checks to the owner. Never bypass a check.

## Off limits

- Leave `.github/`, `srng_web/config/settings_production.py`, deployment
  configuration and AWS resources unchanged.
- Leave `.claude/` and this file unchanged. Raise concerns in the PR.
- Never read `.env` files, hardcode keys or passwords, or print environment
  variables.
- Add or upgrade dependencies only when requested. Update the relevant
  `requirements-*.txt` files and explain why in the PR.

## CI failure handling

1. Inspect the failed GitHub Actions job logs.
2. For application or test failures, investigate and correct the underlying
   issue within the task scope. Respect the acceptance-test restrictions.
3. For transient infrastructure failures (HTTP 429, registry outage, network
   timeout or runner initialization failure), wait at least 60 seconds before
   each retry. Rerun only failed jobs. Allow at most two retries.
4. If the infrastructure failure persists, stop and report the error, workflow
   run ID and attempted remediation to the owner.
5. Never bypass required checks, modify protected workflows, weaken tests or
   create empty commits solely to retrigger CI. Required CI checks still apply
   after local tests pass.

## Scope and PR description

Keep changes scoped to the task. Mention unrelated problems in the PR.
Describe what changed and why, how it was tested, and what warrants close
review. Report the migration check and full test suite results separately.
Call out changed requirements, meaningful coverage gaps, unverified areas
and unresolved decisions where applicable.
