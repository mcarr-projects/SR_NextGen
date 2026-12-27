# Deck management

Expected behaviour includes the owner's PR #22 revisions. [Coverage](../README.md#reading-coverage)
refers only to the 24 Dec 2026 PR #22 diff (`srng_web/study_content/tests.py`,
`DeckTests`, Git blob `f46a31d`). Current branch coverage is unverified.

## Access

Owner and Other are non-staff. Staff can manage any deck. Check each write
by direct POST. Denied writes must leave the name and membership unchanged.

| Action | Staff | Owner | Other |
| --- | --- | --- | --- |
| See published deck in list | Allow ? | Allow ✓ L | Allow ✓ L |
| Open published deck | Allow ✓ S | Allow ✓ H | Allow ✓ R |
| Rename published deck | Allow ✓ S | Deny ? | 403 ✓ R |
| Add to published deck | Allow ✓ S | Deny ? | 403 ✓ R |
| Remove from published deck | Allow ? | Deny ? | 403 ✓ R |
| See private deck in list | Allow ✓ P | Allow ✓ P | Hidden ✓ P |
| Open private deck | Allow ✓ P | Allow ✓ P | 404 ✓ P |
| Rename private deck | Allow ? | Allow ? | 404 ? |
| Add to private deck | Allow ? | Allow ? | 404 ✓ P |
| Remove from private deck | Allow ? | Allow ? | 404 ? |

All references omit `DeckTests.test_`. Shared keys apply throughout.

- **L** `list_shows_everyones_published_decks_sorted_by_name` (list order and visibility only)
- **S** `staff_can_edit_another_users_deck`
- **H** `html_like_text_is_escaped` (successful page response)
- **R** `other_non_staff_user_can_view_but_not_edit`
- **P** `private_deck_is_visible_only_to_owner_and_staff`
- **D** `deprecated_cards_are_hidden_and_cannot_be_added`

## Creation, display and rejected requests

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Anonymous GET or POST to list or detail | Redirect to login with return URL | ✓ | `anonymous_visitor_is_redirected_to_login` |
| Signed-in home page | Links to Manage Decks | ✓ | `navigation_links_to_manage_decks` |
| Staff creates a deck | Trim name and assign creator | ? | Adapt `user_can_create_a_deck` |
| Staff creates without specifying visibility | Publish by default | ? | Adapt `new_decks_are_published` |
| Non-staff visits Manage Decks | Hide creation form | ? | |
| Non-staff posts a valid name | Reject creation and save no deck | ? | `user_can_create_a_deck` expects success |
| Published decks from different owners | Sort by name ignoring case | ✓ | L |
| Deck list | Omit owner email | ? | L expects the email |
| Deck detail | Omit owner email | ? | |
| Other views published deck | Show only member cards | ✓ | R |
| Other views published deck | Hide edit forms | ✓ | R |
| Published deck viewed by a non-staff owner | Hide edit forms | ? | |
| Other attempts all three published edits | Name and membership unchanged | ✓ | R |
| Non-staff owner attempts published edits | Name and membership unchanged | ? | |
| Authorised editor posts unknown action with a valid card | Return an error | ? | |
| Same unknown action | Do not add the card or otherwise change the deck | ? | |
| Markup in deck name | No raw markup on list or detail | ✓ | H |
| Admin opens deck and submits duplicate name for same owner | Show deck, then report case-insensitive duplicate | ✓ | `admin_can_view_a_deck_and_reports_duplicate_names` |

## Names and membership

For rows marked `?` below, the referenced tests use a non-staff creator or
a non-staff owner editing a published deck. Repeat them as staff or,
for edits, as a private deck owner.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Staff creates with whitespace only | Reject and create nothing | ? | `blank_name_is_rejected` |
| Staff creates a case-insensitive duplicate for the same owner | Reject and create nothing | ? | `duplicate_name_is_rejected_regardless_of_case` |
| Different owners use the same name | Allow both | ? | `two_users_can_use_the_same_name` |
| Rename with surrounding spaces | Save the trimmed name | ? | `owner_can_rename_a_deck` |
| Change only the case of a name | Preserve the new spelling | ? | `deck_name_can_change_only_in_case` |
| Rename to blank or another name held by this owner | Report error and preserve original name | ? | `renaming_to_a_blank_or_taken_name_is_rejected` |
| Add multiple active cards by another author | Move selected cards from available to used | ? | `cards_can_be_added_and_removed` |
| Remove one member | Keep other members and the underlying card | ? | `cards_can_be_added_and_removed` |
| Add with no selection | Show a selection error | ? | `adding_nothing_shows_an_error` |
| Add a member again | Report stale selection and keep one membership | ? | `adding_a_card_twice_keeps_one_copy` |
| Deprecated non-member | Hide from an editor’s picker | ? | D |
| Direct add of deprecated card | Reject and leave deck unchanged | ? | D |
| Existing member becomes deprecated | Hide from deck detail | ✓ | D |
| Existing member becomes deprecated | Exclude from active count | ✓ | D |
