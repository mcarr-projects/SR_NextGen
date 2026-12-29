# Data models

How SR NextGen's data is structured, and why. Field definitions live in each
app's `models.py`. Who may do what lives in the
[test matrices](srng_web/test_matrices/README.md).

Everything here describes the current code unless it is under
[Not settled yet](#not-settled-yet).

```mermaid
erDiagram
    User ||--o{ Card : authors
    User ||--o{ Deck : owns
    Deck ||--o{ DeckCard : contains
    Card ||--o{ DeckCard : "appears in"
    Card }o--o{ Tag : "tagged with"
```

## Rules to preserve

- **A card's question, answer, grading type and grading criteria never change
  after creation.** Editing them would contaminate completed and scheduled
  reviews. A card that needs different content should be replaced by a new one.
- **Retire cards by deprecating them, not deleting them.**
- **Two tags are the same if the database's `LOWER()` says so.** Use
  `Tag.objects.matching()` instead of comparing names in Python.

## accounts

### User

A person who signs in with an email address. There is no username.

- **AI access is separate from account access.** `ai_approval_status` records
  only whether someone is approved for AI features. New accounts are active but
  unapproved. The field replaced a general account approval status, because
  access to the site is already restricted before sign-up. No AI feature exists
  in the Django app yet, so nothing checks this field.
- **Users with cards or decks can't be deleted.** `Card.author` and `Deck.owner`
  both use `PROTECT`.

## study_content

### Card

One question, its reference answer and the information used to grade a response.
A card has one author and any number of tags and decks.

- **Content is locked by the admin form, not the database.** The app has no edit
  page, and the admin makes the four fields above read-only on existing cards.
  Code and the Django shell can still change them, so new write paths must
  respect the rule themselves.
- **`llm_grading_info` is separate from `grading_criteria` and stays editable.**
  Extra guidance for the LLM can be refined after a card is created, while the
  criteria are locked. Tags also stay editable.
- **`is_deprecated` retires a card without deleting it.** Deprecated cards are
  hidden from decks and, by default, from the card browser. Their tags and deck
  memberships are kept, so restoring a card also restores it to its decks.
- **Deletion is still possible in the admin.** It also removes the card's deck
  memberships. Nothing at the model level prevents it.

### Tag

A label shared by every user and card. Tags have no owner.

- **Names are unique regardless of case, enforced by the database.** This stops
  "python" and "Python" becoming separate tags. The lookup, the form and the
  constraint share one definition because Python and PostgreSQL can disagree
  about case in non-English text.
- **Only the first letter of each word is capitalized.** Full title case would
  turn "SQL" into "Sql".
- **Name cleanup is enforced by the application only.** `bulk_create()` and
  `QuerySet.update()` skip it, so an import that uses them must call
  `normalize_tag_name()` first. Case-insensitive uniqueness always applies.

### Deck

A named collection of cards with one owner.

- **Ownership and visibility are independent.** Every new deck is published for
  now, but still has an owner. The same model covers shared decks that staff
  maintain and private decks that belong to one user.
- **The visibility values are "published" and "private", not "public" and
  "private".** Publishing means offering a deck for others to use.
- **A deck can hold cards by any author.** Adding a card links to it and does not
  copy it. Removing it from a deck, or deleting the deck, leaves the card intact.
- **Names are unique per owner, regardless of case.** Different owners can use
  the same name.

Access rules: [deck management matrix](srng_web/test_matrices/study_content/decks.md).

### DeckCard

A card's membership in a deck. A card can appear in a deck only once.

- **It is an explicit model rather than an automatic join table.** Data about a
  card within one deck, such as its position, can be added later without
  rebuilding the relationship.

## Not settled yet

Planned or undecided. Don't treat these as requirements.

- **Card replacement** is planned. How a new card links to the original is
  undecided.
- **Importing published decks** is planned, giving the user a private copy.
  Whether cards are copied too, and whether users could then edit their copies,
  is undecided. Editable copies would need reconciling with the rule that card
  content never changes.
- **Private cards** are deferred. Every signed-in user can see every card for now.

These choices are in the code, but the owner has not confirmed the reason:

- `PROTECT` on `Card.author` and `Deck.owner`.
- Unique deck names per owner. The pull request that added it said this lets a
  private copy keep the original deck's name.
