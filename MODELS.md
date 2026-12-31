# SR NextGen data models

Each application lists its tables, the constraints that connect them, and the
reasons behind the design. See the [test matrices](srng_web/test_matrices/README.md)
for permissions and workflow behavior.

```mermaid
erDiagram
    User ||--o{ Card : authors
    User ||--o{ Card : owns
    User ||--o{ Deck : owns
    Deck ||--o{ DeckCard : contains
    Card ||--o{ DeckCard : "appears in"
    Card }o--o{ Tag : "tagged with"
```

## Reading the schema

- Each line represents one table in PostgreSQL shorthand. Column order is for readability.
- `PK` marks a primary key and `FK` a foreign key. Columns are `NOT NULL` unless marked `NULL`.
- Each app lists its own join tables. Django's built-in tables appear only as foreign key targets.
- `PROTECT` and `CASCADE` describe Django's behavior when deleting through the ORM.
  Defaults below are model defaults. Database constraints are listed separately.

## accounts

### Schema

```sql
accounts_user                  (id BIGINT PK, email VARCHAR(254) UNIQUE, password VARCHAR(128), first_name VARCHAR(150), last_name VARCHAR(150), is_active BOOLEAN, is_staff BOOLEAN, is_superuser BOOLEAN, ai_approval_status VARCHAR(10), date_joined TIMESTAMPTZ, last_login TIMESTAMPTZ NULL)
accounts_user_groups           (id BIGINT PK, user_id BIGINT FK, group_id INTEGER FK)
accounts_user_user_permissions (id BIGINT PK, user_id BIGINT FK, permission_id INTEGER FK)
```

### Relationships and constraints

- `accounts_user_groups` links `accounts_user.id` to `auth_group.id`.
  Each `(user_id, group_id)` pair is unique.
- `accounts_user_user_permissions` links `accounts_user.id` to `auth_permission.id`.
  Each `(user_id, permission_id)` pair is unique.
- `accounts_user` has a unique index on `LOWER(email)`, so addresses that differ
  only in case cannot belong to two users.

### Design decisions

#### User

**Email identifies the account.** `User` inherits Django's `AbstractUser` and
removes `username`. The unique email address serves as the login identifier.

**Email case is ignored but preserved.** The stored address keeps the capitals
typed before the `@`. Login finds the user with `User.objects.matching()`, which
compares with the same `LOWER()` expression as the unique index. Use it for
other email lookups too. `email` also stays `unique=True` because Django's system
checks require it for the login field.

**Account activation and AI approval answer different questions.** Access to
sign-up is already restricted. A new account can therefore be active while AI
access remains unapproved. The former `approval_status` field became
`ai_approval_status` to make that distinction explicit.

Django defines four choices for `ai_approval_status` — `unapproved` (default),
`pending`, `approved` and `rejected`. No Django AI feature checks this field yet.

See the [accounts matrix](srng_web/test_matrices/accounts/accounts.md) for
sign-up, sign-in and user administration rules.

[Account model definitions](srng_web/accounts/models.py)

## study_content

### Schema

```sql
study_content_card      (id BIGINT PK, author_id BIGINT FK, owner_id BIGINT FK, visibility VARCHAR(9), question TEXT, answer TEXT, length VARCHAR(6), grading_type VARCHAR(6), grading_criteria TEXT, llm_grading_info TEXT, is_deprecated BOOLEAN, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)
study_content_tag       (id BIGINT PK, name VARCHAR(100) UNIQUE)
study_content_card_tags (id BIGINT PK, card_id BIGINT FK, tag_id BIGINT FK)
study_content_deck      (id BIGINT PK, owner_id BIGINT FK, name VARCHAR(100), visibility VARCHAR(9), created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)
study_content_deckcard  (id BIGINT PK, deck_id BIGINT FK, card_id BIGINT FK)
```

### Relationships and constraints

| Foreign key | References | Django deletion behavior |
| --- | --- | --- |
| `Card.author_id` | `accounts.User.id` | `PROTECT` |
| `Card.owner_id` | `accounts.User.id` | `PROTECT` |
| `Deck.owner_id` | `accounts.User.id` | `PROTECT` |
| `card_tags.card_id` | `Card.id` | `CASCADE` |
| `card_tags.tag_id` | `Tag.id` | `CASCADE` |
| `DeckCard.deck_id` | `Deck.id` | `CASCADE` |
| `DeckCard.card_id` | `Card.id` | `CASCADE` |

Django blocks deletion of a user who still owns a deck or a card, or who authored a card
(see [Deck](#deck) for the reason decks are protected).
Deleting either end of a membership removes the join row and leaves the other
end intact.

| Table | Database constraint | Effect |
| --- | --- | --- |
| `Card` | `CHECK (length IN ('short', 'medium', 'long'))` | Every card has a recognized length. |
| `Card` | `CHECK (grading_type IN ('binary', 'scaled'))` | Every card has a grading method. |
| `Card` | `CHECK (visibility IN ('published', 'private'))` | Every card has a recognized visibility. |
| `Tag` | Unique index on `LOWER(name)` | Case variants refer to one global tag. |
| `card_tags` | `UNIQUE (card_id, tag_id)` | A tag can appear once per card. |
| `Deck` | `CHECK (visibility IN ('published', 'private'))` | Every deck has a recognized visibility. |
| `Deck` | Unique index on `(owner_id, LOWER(name))` | Different owners can reuse a name. |
| `DeckCard` | `UNIQUE (deck_id, card_id)` | A card can appear once per deck. |

### Design decisions

#### Card

**A card ID identifies a particular question and grading standard.** Changing
either in place would make past results and future review intervals refer to
different tasks. Preserve `question`, `answer`, `grading_type` and
`grading_criteria` after creation. If any must change, create a new card and
deprecate the old one.

The admin makes those four fields read-only on existing cards. There is no
application edit page. The database still accepts updates, so imports, scripts
and future edit paths must preserve this rule themselves.

**Grading criteria and LLM guidance serve different purposes.** The criteria
define what earns credit. `llm_grading_info` can clarify how the grader should
apply those criteria without changing the standard. It stays editable, as do
tags. Optional grading text uses an empty string for an omitted value.

**Deprecation preserves the card and its relationships.** Setting
`is_deprecated` hides the card from decks and from the default browser view.
Existing tag and deck links remain. Clearing the flag makes the card visible
again in every deck that still links to it. Admin deletion remains possible
and removes those links, so use deprecation for routine retirement.

**A card has an author and an owner.** The author wrote the card. It is set at
creation and never changes, so credit can be given if users publish decks
later, and content sent to an LLM can be traced to the person who wrote it. The
owner controls the card. Through ordinary card creation, the creator starts as
both author and owner. Administrators adding a card in the admin choose each
explicitly, and can choose different users. The admin makes the author
read-only on existing cards. The database still accepts updates to it.

**Visibility is recorded but not enforced yet.** Every signed-in user still
sees every card, including one marked `private`. The admin shows visibility
read-only until that changes. New cards default to `published`, and cards that
existed before the field was added are published because everyone could already
see them.

**Admins can reassign a card's owner.** This is kept for security and testing,
such as making a card with problematic content private instead of deleting it,
to test or train automated detection. Private cards are not hidden yet (see
[Card privacy](#open-design-questions)). The new owner gains the right to
deprecate the card, and the author stays the same.

#### Tag

**Tags share one vocabulary across users.** A tag has no owner. PostgreSQL's
`LOWER()` determines whether two names match. Use `Tag.objects.matching()`
for lookups so application queries and the unique index agree even when Python
and PostgreSQL handle Unicode case differently.

**Display formatting is separate from uniqueness.** `normalize_tag_name()`
collapses whitespace and uppercases the first letter of each word, leaving the
rest intact. This preserves acronyms such as `SQL`. The model calls it in
`clean()` and `save()`. Imports using `bulk_create()` or `QuerySet.update()`
must normalize names themselves. The unique index applies to every write.

#### Deck

**Ownership and publication are independent.** The owner identifies whose
collection it is. Visibility determines whether the deck is offered to other
users. New decks default to `published`. A private deck limits access to the
collection. Its cards retain their own authors and owners, and remain visible in the
card browser under the usual filters.

**Deleting a user must not delete their decks.** Other people may be using
them. `PROTECT` blocks the deletion, whereas `CASCADE` would remove the
decks along with their owner.

See the [deck management matrix](srng_web/test_matrices/study_content/decks.md)
for who can create, view or change each kind of deck.

#### DeckCard

**Adding a card creates a membership.** A deck can contain cards by any author.
Two decks that include the same card share its ID, so deprecating that card
affects both decks. Removing it from one deck leaves it in the other.

Django generates the card–tag join table automatically. Deck membership has an
explicit model so a property specific to one pairing, such as a card's position
within a deck, could live on `DeckCard`. There is no position column today.

[Study content model definitions](srng_web/study_content/models.py)

## Open design questions

The following proposals are still under discussion.

- **Replacement.** How should a new card link to its predecessor? Which deck
  memberships, if any, should move to the replacement?
- **Deck imports.** The proposed workflow gives the importing user a private
  deck. The preferred direction is to copy its cards too, so the user can
  customize them independently of the published originals. Whether to copy
  every card and how to handle edits after reviews begin remain open. Per-owner
  name uniqueness permits reuse of the published name if the importer has no
  deck with that name.
- **Card privacy.** Hiding private cards from other users is planned. Staff and
  admins will need a way to view every card and deck. How that works is
  undecided. A private deck alone still leaves its cards visible in the card
  browser.
