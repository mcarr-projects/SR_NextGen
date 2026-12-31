# SR NextGen test matrices

Each matrix shows **what should happen** and **which tests verify it**.
List meaningful scenarios from the requirements before checking the test suite.
This makes omissions easier to spot.

## Matrix index

- **Study content** · [Deck management](study_content/decks.md) — worked example
  covering access, creation, validation and card membership.
- **Study content** · [Cards and their tags](study_content/cards.md) — creation,
  browsing, deprecation, admin rules and tagging. Tag tests are in `test_tags.py`.
- **Accounts** · [Accounts](accounts/accounts.md) — sign-up, sign-in, passwords
  and user administration.

## Where to put a matrix

Paths below are relative to `srng_web/test_matrices/`.

- Use `<app>/<feature>.md` for a feature owned by one Django app, such as
  `study_content/decks.md`. Keep related model, form, view and
  template checks together.
- Use `workflows/<workflow>.md` for outcomes that depend on multiple apps,
  such as importing a deck and initializing review state. Include failure
  and rollback scenarios where relevant.
- Give each rule one home and link to it elsewhere. Use lowercase names
  with underscores. Split files only when features warrant separate review.

## Keep the table easy to find

A title and one table are enough for a simple feature. If the purpose or
rationale would otherwise be unclear, add one to three sentences above the
table. Express business rules in the expected outcomes. Keep gaps and open
questions in the relevant cells. Use headings only to distinguish tables.

Choose the format that makes the cases easiest to compare.

- **Scenario table** — Use `Scenario | Expected outcome | Coverage | Test reference`.
  Include the relevant starting state, action and observable effects.
- **Decision table** — Use rows for actions or states and columns for
  alternatives such as roles. Pair each outcome with its coverage marker
  (e.g. `Denied ✓`). Define any shorthand and key references below the table
  by row and column.

Consider permissions, boundaries, invalid inputs, state changes and past bugs
where relevant. Separate outcomes that can fail independently. Hiding an edit
button, rejecting a direct POST and leaving the database unchanged are three
distinct claims.

## Reading coverage

| Marker | Meaning |
| --- | --- |
| ✓ | A referenced automated test explicitly checks this outcome. |
| ? | The relevant tests were reviewed and no matching assertion was found. |
| UNV | Coverage has yet to be verified. |
| — | This combination does not apply. |

Use `TBD` for an **undecided outcome**. Include the question in the cell and
ask the owner before implementing that behaviour.

For each ✓, cite the test module and `ClassName.test_method` or a clearly
identified test group. Specify the subtest when needed. Shared references
can appear once below the table. A ✓ records the assertion. Report test
results in the PR.

If you reviewed only a diff, identify the revision above the tables. Scope
✓ and ? to that revision until you check the current tests.

When behaviour or tests change, update affected rows, references and index
links in the same PR. Follow the [repository instructions](../../AGENTS.md)
if requirements, acceptance tests and matrix entries disagree.
