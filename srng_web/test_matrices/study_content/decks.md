# Deck management

Who can see and change decks, and what each change does. [MODELS.md](../../../MODELS.md#deck)
explains the reasons behind the data rules. [Coverage](../README.md#reading-coverage)
refers to `study_content/tests/test_decks.py`. Test references omit the `test_` prefix.

## Access

Your Decks lists the user's own private decks. Published Decks is a staff page.
Owner, Author and Other are non-staff. Staff don't own the deck. Published decks
have an author and no owner. Other has no connection to the deck or its cards.
Check each write by direct POST. Denied writes must leave the name and
membership unchanged.

| Action | Staff | Owner | Author | Other |
| --- | --- | --- | --- | --- |
| Open Published Decks or create a published deck | Allow ✓ L K | — | 403 ✓ LN | 403 ✓ LN |
| Open published deck | Allow ✓ M | — | Allow ✓ O | Allow ✓ R |
| Rename published deck | Allow ✓ S | — | 403 ✓ O | 403 ✓ R |
| Add to or remove from published deck | Allow ✓ M | — | 403 ✓ O | 403 ✓ R |
| Open Your Decks or create a private deck | Allow ✓ Y K | Allow ✓ Y | Allow ✓ Y | Allow ✓ Y K |
| See private deck in Your Decks | Hidden ✓ Y | Show ✓ Y | Hidden ✓ Y | Hidden ✓ Y |
| Open private deck | 404 ✓ P | Allow ✓ P | 404 ✓ P | 404 ✓ P |
| Rename, add to or remove from private deck | 404 ✓ RP | Allow ✓ OP | 404 ✓ RP | 404 ✓ RP |

Keys refer to `DeckAccessTests`, except **K** and **M**.

- **L** `published_decks_shows_staff_every_published_deck_sorted_by_name`
- **LN** `non_staff_users_cannot_use_published_decks`
- **Y** `your_decks_shows_only_the_users_own_private_decks`
- **P** `private_deck_can_be_opened_only_by_its_owner`
- **S** `staff_can_rename_a_published_deck`
- **O** `non_staff_author_can_view_but_not_edit_a_published_deck`
- **OP** `non_staff_owner_can_edit_a_private_deck`
- **R** `other_non_staff_user_can_view_but_not_edit`
- **RP** `users_cannot_edit_another_users_private_deck`
- **K** `DeckCreationDisplayAndRejectedRequestTests.each_page_creates_its_own_kind_of_deck`
- **M** `DeckNameAndMembershipTests.cards_can_be_added_and_removed`

## Creation, display and rejected requests

References are in `DeckCreationDisplayAndRejectedRequestTests` unless a key
from the Access table is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Anonymous GET or POST to either list or a deck | Redirect to login with return URL | ✓ | `anonymous_visitor_is_redirected_to_login` |
| Signed-in navigation | Link to Your Decks, and to Published Decks for staff only | ✓ | `navigation_links_to_deck_pages` |
| Open a deck | Link back to the page that lists it, or to Your Decks if the user can't open that page | ✓ | `deck_links_back_to_the_page_that_lists_it` |
| Create on Your Decks | Say the deck is private, trim the name, and make the creator its author and owner | ✓ | K |
| Create on Published Decks | Say the deck will be published, trim the name, make the creator its author and leave the owner empty | ✓ | K |
| Send a different visibility to either page | Ignore it and use the page's own | ✓ | K |
| Code creates a deck without a visibility | Make it private | ✓ | `new_decks_are_private_by_default` |
| Either list | Sort by name ignoring case | ✓ | L Y |
| Staff opens Published Decks, or Staff or Other opens a published deck | Omit its author's email | ✓ | `deck_pages_do_not_show_owner_emails` |
| Other views published deck | Show only member cards | ✓ | R |
| Other views published deck | Hide edit forms | ✓ | R |
| Non-staff author views own published deck | Hide edit forms | ✓ | O |
| Staff opens Published Cards | Still shows published cards from a private deck | ✓ | `DeckAccessTests.private_deck_does_not_hide_its_cards_from_published_cards` |
| Authorised editor posts missing or unknown action with a valid card and name | Return 400 | ✓ | `missing_or_unknown_action_is_rejected` |
| Same missing or unknown action | Leave name and membership unchanged | ✓ | `missing_or_unknown_action_is_rejected` |
| Markup in deck name | Display it literally on list and detail | ✓ | `html_like_text_is_escaped` |
| Markup in card question | Display it literally in both editor lists and the read-only list | ✓ | `html_like_text_is_escaped` |
| Admin adds a published deck with an owner, or a private deck without one | Report error and save nothing | ✓ | `admin_requires_an_owner_only_for_a_private_deck` |
| Admin adds a published deck without an owner | Save it | ✓ | `admin_requires_an_owner_only_for_a_private_deck` |
| Admin adds a private deck | Save the chosen author and owner | ✓ | `admin_can_set_and_change_a_decks_author` |
| Admin changes the author of an existing deck | Save the new author and keep the owner | ✓ | `admin_can_set_and_change_a_decks_author` |
| Admin changes the visibility or owner of an existing deck | Show both read-only and ignore submitted values | ✓ | `DeckCardAdminTests.admin_cannot_change_a_decks_visibility_or_owner` |
| Admin filters the deck list by owner | List only that owner's decks | ✓ | `admin_can_filter_decks_by_owner` |
| Admin opens deck, then adds a duplicate published name or a duplicate private name for the same owner | Show deck, then report case-insensitive duplicate | ✓ | `admin_can_view_a_deck_and_reports_duplicate_names` |

## Names and membership

References are in `DeckNameAndMembershipTests` unless a key from the Access
table is given. Staff make these edits, except on private decks.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Create with whitespace only | Reject and create nothing | ✓ | `blank_name_is_rejected` |
| Create or rename with more than 100 characters | Report error and save nothing | ✓ | `name_longer_than_100_characters_is_rejected` |
| Create a case-insensitive duplicate of a published deck's name | Reject and create nothing | ✓ | `duplicate_published_name_is_rejected_regardless_of_case` |
| Create a case-insensitive duplicate of one of the user's own private decks | Reject and create nothing | ✓ | `duplicate_private_name_is_rejected_regardless_of_case` |
| Two private decks with different owners and a published deck use the same name | Keep all three | ✓ | `published_and_private_decks_can_share_a_name` |
| Rename with surrounding spaces | Save the trimmed name, keep the author and leave the owner empty | ✓ | S |
| Change only the case of a name | Preserve the new spelling | ✓ | `deck_name_can_change_only_in_case` |
| Rename to blank, a published deck to another published name, or a private deck to another name held by its owner | Report error and preserve original name | ✓ | `renaming_to_a_blank_or_taken_name_is_rejected` |
| Add multiple active cards by another author | Move selected cards from available to used | ✓ | M |
| Remove one member | Keep other members and the underlying card | ✓ | M |
| Add with no selection | Show a selection error | ✓ | `adding_nothing_shows_an_error` |
| Add a member again | Report stale selection and keep one membership | ✓ | `adding_a_card_twice_keeps_one_copy` |
| Remove a card that is not a member | Report stale selection and keep existing members | ✓ | `removing_a_card_that_is_not_in_the_deck_shows_an_error` |
| Deprecated non-member | Hide from an editor’s picker | ✓ | `deprecated_cards_are_hidden_and_cannot_be_added` |
| Direct add of deprecated card | Reject and leave deck unchanged | ✓ | `deprecated_cards_are_hidden_and_cannot_be_added` |
| Card is deprecated after the form checks it (simulated in one request) | Report stale selection | ✓ | `card_deprecated_while_being_added_shows_an_error` |
| Existing member becomes deprecated | Hide from deck detail | ✓ | `deprecated_cards_are_hidden_and_cannot_be_added` |
| Existing member becomes deprecated | Exclude from active count | ✓ | `deprecated_cards_are_hidden_and_cannot_be_added` |

## Card privacy

Card visibility applies whatever the deck's own visibility is. References are in
`DeckCardPrivacyTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Private deck contains its owner's card | Count it in Your Decks | ✓ | OP |
| Published deck wrongly contains a private card, and the card's owner opens the deck | Show it | ✓ | `private_cards_in_a_published_deck_are_shown_only_to_their_owner` |
| Same deck, opened by staff or another user | Leave it out of the deck, and out of the count in Published Decks | ✓ | `private_cards_in_a_published_deck_are_shown_only_to_their_owner` |
| Edit a published deck | Offer and accept only published cards | ✓ | `published_deck_accepts_only_published_cards` |
| Owner edits a private deck | Offer and accept only their own private cards | ✓ | `private_deck_accepts_only_its_owners_private_cards` |
| Admin adds a card the deck can't hold, to a new or existing deck | Report error beside the card and don't add it | ✓ | `DeckCardAdminTests.admin_can_add_only_cards_the_deck_can_hold` |
| Admin adds a card the deck can hold | Save it | ✓ | `DeckCardAdminTests.admin_can_add_only_cards_the_deck_can_hold` |
| Admin saves a deck that holds a card deprecated since | Keep the card and save other changes | ✓ | `DeckCardAdminTests.admin_can_save_a_deck_that_holds_a_deprecated_card` |
| Code adds several cards with `Deck.add_cards()` and the deck can't hold one | Raise an error and add none | ✓ | `DeckDataIntegrityTests.add_cards_adds_nothing_if_the_deck_cannot_hold_one` |
| A card is deprecated while another request adds it | Either the add fails or it finishes first | ? | The code locks the card row. No test runs two requests at once. |

## Data integrity

These cover the deck constraints and relationships in
[MODELS.md](../../../MODELS.md#study_content). References are in
`DeckDataIntegrityTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Remove a shared card from one deck | Keep it in the other deck | ✓ | `removing_a_card_from_one_deck_leaves_it_in_another` |
| Deprecate a shared card | Hide it from both decks and keep both memberships | ✓ | `deprecating_and_restoring_a_card_affects_every_deck` |
| Clear the deprecated flag | Show it in both decks again | ✓ | `deprecating_and_restoring_a_card_affects_every_deck` |
| Delete a deck | Remove its memberships and keep the cards | ✓ | `deleting_a_deck_keeps_its_cards` |
| Delete a card | Remove its memberships and keep the decks | ✓ | `deleting_a_card_keeps_its_decks` |
| Delete a deck that another deck was imported from | Keep the imported deck and its cards, and clear its source | ✓ | `deleting_a_source_deck_keeps_the_imported_deck` |
| Delete a user who made or owns a deck | Block the deletion | ✓ | `deck_author_and_owner_cannot_be_deleted` |
| Save an existing deck with a different author, visibility or owner outside the admin | Raise an error and keep the saved value | ✓ | `author_visibility_and_owner_cannot_change_outside_the_admin` |
| Migrate decks created before authors were added | Make the owner the author | ✓ | `test_cards.py`, `CardOwnershipMigrationTests.existing_decks_are_authored_by_their_owner_and_have_no_owner` |
| Migrate published and private decks that have owners | Clear the owner of published decks only | ✓ | `PublishedDeckOwnerMigrationTests.only_published_decks_lose_their_owner` |
| Migrate when two published decks share a name | Stop, name the duplicates and change nothing | ✓ | `PublishedDeckOwnerMigrationTests.published_decks_sharing_a_name_stop_the_migration` |
| Write a case-insensitive duplicate name for one owner, bypassing forms | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a case-insensitive duplicate name for two published decks, bypassing forms | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a published deck with an owner, or a private deck without one | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write an unrecognised visibility | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a published deck with a source deck | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write the same membership twice | Database rejects it | ✓ | `database_rejects_invalid_rows` |
