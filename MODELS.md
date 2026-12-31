# SR NextGen data models

Each application lists its tables, the constraints that connect them, and the
reasons behind the design. See the [test matrices](srng_web/test_matrices/README.md)
for permissions and workflow behavior.

```mermaid
erDiagram
    User ||--o{ Card : creates
    User |o--o{ Card : owns
    User }o--o{ Card : co-authors
    User ||--o{ Deck : authors
    User |o--o{ Deck : owns
    Deck ||--o{ DeckCard : contains
    Card ||--o{ DeckCard : "appears in"
    Card }o--o{ Tag : "tagged with"
    Card |o--o{ Card : "parent_card of"
    Card |o--o| Card : "previous_revision of"
    Deck |o--o{ Deck : "source_deck of"
```

## Reading the schema

- Each line represents one table in PostgreSQL shorthand. Column order is for readability.
- `PK` marks a primary key and `FK` a foreign key. Columns are `NOT NULL` unless marked `NULL`.
- Each app lists its own join tables. Django's built-in tables appear only as foreign key targets.
- `PROTECT`, `CASCADE` and `SET_NULL` describe Django's behavior when deleting through the ORM.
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
study_content_card      (id BIGINT PK, created_by_id BIGINT FK, owner_id BIGINT FK NULL, visibility VARCHAR(9), parent_card_id BIGINT FK NULL, previous_revision_id BIGINT FK UNIQUE NULL, question TEXT, answer TEXT, length VARCHAR(6), grading_type VARCHAR(6), grading_criteria TEXT, llm_grading_info TEXT, is_deprecated BOOLEAN, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)
study_content_cardcoauthor (id BIGINT PK, card_id BIGINT FK, user_id BIGINT FK)
study_content_tag       (id BIGINT PK, name VARCHAR(100) UNIQUE)
study_content_card_tags (id BIGINT PK, card_id BIGINT FK, tag_id BIGINT FK)
study_content_deck      (id BIGINT PK, author_id BIGINT FK, owner_id BIGINT FK NULL, name VARCHAR(100), visibility VARCHAR(9), source_deck_id BIGINT FK NULL, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)
study_content_deckcard  (id BIGINT PK, deck_id BIGINT FK, card_id BIGINT FK)
```

### Relationships and constraints

| Foreign key | References | Django deletion behavior |
| --- | --- | --- |
| `Card.created_by_id` | `accounts.User.id` | `PROTECT` |
| `Card.owner_id` | `accounts.User.id` | `PROTECT` |
| `Card.parent_card_id` | `Card.id` | `PROTECT` |
| `Card.previous_revision_id` | `Card.id` | `PROTECT` |
| `CardCoAuthor.card_id` | `Card.id` | `CASCADE` |
| `CardCoAuthor.user_id` | `accounts.User.id` | `PROTECT` |
| `Deck.author_id` | `accounts.User.id` | `PROTECT` |
| `Deck.owner_id` | `accounts.User.id` | `PROTECT` |
| `Deck.source_deck_id` | `Deck.id` | `SET_NULL` |
| `card_tags.card_id` | `Card.id` | `CASCADE` |
| `card_tags.tag_id` | `Tag.id` | `CASCADE` |
| `DeckCard.deck_id` | `Deck.id` | `CASCADE` |
| `DeckCard.card_id` | `Card.id` | `CASCADE` |

Django blocks deletion of a user who owns or authored a deck, owns or created a
card, or co-authored a card (see [Deck](#deck) for the reason decks are
protected). It
also blocks deletion of a published card that has private copies, and of a card
that has been replaced. A chain of revisions can be deleted one card at a time,
newest first. Deleting either end of a membership removes the join row and
leaves the other end intact.

| Table | Database constraint | Effect |
| --- | --- | --- |
| `Card` | `CHECK (length IN ('short', 'medium', 'long'))` | Every card has a recognized length. |
| `Card` | `CHECK (grading_type IN ('binary', 'scaled'))` | Every card has a grading method. |
| `Card` | `CHECK (visibility IN ('published', 'private'))` | Every card has a recognized visibility. |
| `Card` | `CHECK (visibility = 'published' AND owner_id IS NULL OR visibility = 'private' AND owner_id IS NOT NULL)` | A private card has an owner. A published card has none. |
| `Card` | `CHECK (visibility = 'private' OR parent_card_id IS NULL)` | Only a private card can have a parent card. |
| `Card` | `CHECK (previous_revision_id IS NULL OR previous_revision_id <> id)` | A card cannot replace itself. |
| `Card` | `UNIQUE (previous_revision_id)` | A card has at most one replacement. |
| `CardCoAuthor` | `UNIQUE (card_id, user_id)` | A person is credited once per card. |
| `Tag` | Unique index on `LOWER(name)` | Case variants refer to one global tag. |
| `card_tags` | `UNIQUE (card_id, tag_id)` | A tag can appear once per card. |
| `Deck` | `CHECK (visibility IN ('published', 'private'))` | Every deck has a recognized visibility. |
| `Deck` | `CHECK (visibility = 'published' AND owner_id IS NULL OR visibility = 'private' AND owner_id IS NOT NULL)` | A private deck has an owner. A published deck has none. |
| `Deck` | `CHECK (visibility = 'private' OR source_deck_id IS NULL)` | Only a private deck can have a source deck. |
| `Deck` | Unique index on `(owner_id, LOWER(name))` | An owner can use a name once. Different owners can reuse it. |
| `Deck` | Unique index on `LOWER(name)` where `visibility = 'published'` | Published decks can't share a name. The index above ignores them, because PostgreSQL treats empty owners as different. |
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

**Where a card came from and what it replaced are separate facts.**
`parent_card` names the published card a private card was imported from. It is
meant to stay the same through later edits. `previous_revision` names the card
that an edit replaced. Keeping the old card leaves past reviews attached to the
exact content reviewed. An imported copy is meant to keep the published card's
credits, with the importing user as creator and owner. For example, a user imports card 100
as card 200, then edits it once:

| Card | Visibility | `parent_card` | `previous_revision` | Deprecated |
| --- | --- | --- | --- | --- |
| 100 | published | | | No |
| 200 | private | 100 | | Yes |
| 201 | private | 100 | 200 | No |

No page creates copies or revisions yet. These fields establish the data model
for the planned import and edit features.

**A card's history is a single line.** `previous_revision` is unique, so two
edits cannot both replace the same card. Restoring old content is meant to add
a new revision at the end of the line. There is no separate version table.
Independent variations are copies, linked through `parent_card`.

**Visibility, origin and history are fixed at creation.** `Card.save()` raises
an error if an existing card's creator, visibility, `parent_card` or
`previous_revision` has changed, so history cannot be rearranged.
`QuerySet.update()` and `bulk_update()` skip this check, so do not use them on
those fields.

**Superseded and retired cards are told apart by their links.** Both have
`is_deprecated` set. A superseded card has a `next_revision`. A retired card
does not.

**Some rules span rows and are left to application code.** A check constraint
sees only one row. The database therefore accepts a parent card that is not
published, a replacement whose owner, visibility or parent differs from
its predecessor's, and an active card that has already been replaced. Code that
sets these fields must prevent all three.

**Grading criteria and LLM guidance serve different purposes.** The criteria
define what earns credit. `llm_grading_info` can clarify how the grader should
apply those criteria without changing the standard. It stays editable, as do
tags. Optional grading text uses an empty string for an omitted value.

**Deprecation preserves the card and its relationships.** Setting
`is_deprecated` hides the card from decks and from the default card lists. A
private card's owner can still find it by showing deprecated cards, and so can
staff for a published card. Existing tag and deck links remain. Clearing the
flag makes the card visible again in every deck that still links to it. Admin
deletion remains possible and removes those links, so use deprecation for
routine retirement.

**Every card has a creator, and a private card has an owner.** `created_by` is
the user whose action created that row, including a later revision or an imported
copy. It is set at creation and never changes, even in the admin, so it is a
record of origin and not a credit for the content. Cards from before the field
was renamed keep the user recorded as their author. The owner is the user whose
private card it is. Through ordinary card creation, the creator is also the
owner. In the admin, the signed-in administrator becomes the creator and chooses
the owner, who can be someone else. The owner is read-only on existing cards,
because a new owner would leave the card in the previous owner's decks.

**Co-authors share credit on published cards.** If someone edits a card and it
is republished, both that person and the original writer should be credited. The
creator never changes, so `CardCoAuthor` records everyone else who contributed to the
published content. Nothing adds co-authors yet. Staff edits to a published
card, and republishing an edited card, are meant to add them. Editing a private
card is meant to leave its owner and co-authors unchanged, because its
revision history already records the edit. Copies and later revisions are meant
to keep the existing list. The database accepts a card's own creator as a
co-author, so the code that adds them must skip the creator.

**Card visibility is enforced separately from deck visibility.**
`Card.objects.visible_to(user)` returns published cards plus the user's own.
Use it, or a narrower filter, for every query behind a normal page. Your Cards
lists only the user's own private cards, and Published Cards, for staff, lists
only published ones. Staff get no exception for other users' private cards,
which they can reach only through the admin.

**Cards are private unless staff publish them.** Users are meant to study only
their own private cards. Published cards are source material to import. New
cards default to `private`. Only staff can create published cards, on a
separate page. Visibility never changes afterwards, because making a published
card private would break the copies that name it as their parent. Content moves
between the two only by being copied. Cards that existed before the field was
added are published because everyone could already see them.

**A published card has no owner.** After publishing, a user's only connection
to a card is the recorded authorship. Staff manage published cards through
their permissions. Deprecating one hides it from everyone but staff, which
withdraws problematic content without deleting it. Being an author or co-author
gives no access to a card. An empty owner was chosen over a system account,
which every query and admin list would have to treat as special, and over an
administrator's own account.

#### Tag

**Tags share one vocabulary across users.** A tag has no owner. PostgreSQL's
`LOWER()` determines whether two names match. Use `Tag.objects.matching()` for
lookups so application queries and the unique index agree even when Python and
PostgreSQL handle Unicode case differently. Each card page offers and
recognizes only tags on the cards it lists, so every choice is relevant and a
tag's name can't reveal something about another user's private card. One small
leak remains: entering a tag that someone else already created shows that
person's capitalization.

**Display formatting is separate from uniqueness.** `normalize_tag_name()`
collapses whitespace and uppercases the first letter of each word, leaving the
rest intact. This preserves acronyms such as `SQL`. The model calls it in
`clean()` and `save()`. Imports using `bulk_create()` or `QuerySet.update()`
must normalize names themselves. The unique index applies to every write.

#### Deck

**Only private decks have an owner.** As with [cards](#card), a published deck
keeps its author and has no owner, and staff manage it through their
permissions. New decks default to `private`, and only staff can create
published ones, on a separate page. Staff reach other users' private decks only
through the admin, as with cards. Card visibility is still checked on its own,
so a deck page leaves out any private card the user doesn't own.

**A deck's author is fixed outside the admin.** The author made the deck.
`Deck.save()` refuses to change it after creation, so credit survives
publication. The admin is the exception: it can reassign the author, for
example to remove credit from a user with an offensive name. It does this with
`save(allow_changes_to=('author_id',))`. No other code should.

**Deleting a user must not delete their decks.** Other people may be using
them. `PROTECT` blocks the deletion, whereas `CASCADE` would remove the
decks along with their owner.

**A deck's visibility and owner are fixed at creation.** Changing either would
leave cards in the deck that it can't hold. `Deck.save()` refuses the change,
and the admin shows both as read-only on existing decks.

**An imported deck outlives its source.** `source_deck` records which published
deck a private deck was imported from. Deleting the source clears the field and
leaves the private deck and its cards in place. Importing is not available yet.

See the [deck management matrix](srng_web/test_matrices/study_content/decks.md)
for who can create, view or change each kind of deck.

#### DeckCard

**A deck holds only its own kind of card.** A published deck accepts active
published cards, and a private deck accepts its owner's active private cards.
`Deck.allowed_cards()` defines this for the deck page and the admin. A check
constraint sees only one row, so the database accepts any card. Code must use
`Deck.add_cards()`, which checks the cards and locks them until they are added.
`deck.cards.add()` skips the check. A card deprecated later keeps its place.

**Decks can share a card.** Two decks that include the same card share its ID,
so deprecating that card affects both decks. Removing it from one deck leaves
it in the other.

Django generates the card–tag join table automatically. Deck membership has an
explicit model so a property specific to one pairing, such as a card's position
within a deck, could live on `DeckCard`. There is no position column today.

[Study content model definitions](srng_web/study_content/models.py)

## Open design questions

The following proposals are still under discussion.

- **Editing.** An edit will create a replacement card and deprecate the old one.
  The proposed behavior also moves the old card's deck memberships to the
  replacement.
- **Deck imports.** The proposed workflow gives the importing user a private
  deck with private copies of its cards. How to treat cards the user already
  has a copy of, and a deck name already in use, remains open.
