# Cards and their tags

Who can see and change cards, and what each change does. [MODELS.md](../../../MODELS.md#card)
explains why card content never changes. [Deck management](decks.md) covers how
cards behave inside decks. [Coverage](../README.md#reading-coverage) refers to
`study_content/tests/test_cards.py`, except the Tags table. Test references omit
the `test_` prefix.

## Access

Author and Other are non-staff. Check each write by direct POST.

| Action | Staff | Author | Other | Anonymous |
| --- | --- | --- | --- | --- |
| Browse every author's cards | Allow ✓ B | Allow ✓ B | Allow ✓ B | Login ✓ BA |
| See authors' emails in the browser | Hidden ✓ E | Hidden ✓ E | Hidden ✓ E | — |
| See the Deprecate link on an active card | Show ✓ S | Show ✓ L | Hidden ✓ L | — |
| Open the deprecation page | Allow ✓ S | Allow ✓ G | 403 ✓ R | Login ✓ DA |
| Deprecate a card | Allow ✓ S | Allow ✓ D | 403 ✓ R | Login ✓ DA |

**Login** redirects to the login page with a return URL and changes nothing.

- **B** `CardBrowserTests.everyone_sees_every_authors_cards_oldest_first`
- **BA** `CardBrowserTests.anonymous_visitor_is_redirected_to_login`
- **E** `CardBrowserTests.author_emails_are_not_shown`
- **S** `CardDeprecationTests.staff_can_deprecate_another_users_card`
- **L** `CardDeprecationTests.link_is_hidden_from_other_users_and_on_deprecated_cards`
- **G** `CardDeprecationTests.get_asks_for_confirmation_without_deprecating`
- **R** `CardDeprecationTests.other_non_staff_user_is_refused`
- **D** `CardDeprecationTests.author_can_deprecate_and_card_is_kept`
- **DA** `CardDeprecationTests.anonymous_visitor_is_redirected_to_login`

## Creation

References are in `CardCreationTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Anonymous GET or POST | Redirect to login and save nothing | ✓ | `anonymous_visitor_is_redirected_to_login` |
| Any signed-in user submits a valid card | Save an active card, assign the creator and confirm | ✓ | `signed_in_user_can_save_a_card` |
| Surrounding whitespace in text fields | Save the trimmed text | ✓ | `all_fields_are_saved_without_surrounding_whitespace` |
| Omit criteria, LLM guidance and tags | Save empty strings and no tags | ✓ | `optional_fields_can_be_left_out` |
| Blank or whitespace-only question or answer | Report error and save nothing | ✓ | `missing_or_invalid_fields_are_rejected` |
| Missing or unrecognised length or grading type | Report error and save nothing | ✓ | `missing_or_invalid_fields_are_rejected` |
| Form is rejected | Keep what was typed | ✓ | `rejected_card_keeps_what_was_typed` |
| Request also sends an author or deprecated flag | Ignore both | ✓ | `author_and_deprecation_cannot_be_set_by_the_request` |

## Browsing

References are in `CardBrowserTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Signed-in home page | Links to View Cards and Add Card | ✓ | `navigation_links_to_card_pages` |
| Open a card's details | Include its content, grading fields and ID | ✓ | `card_details_are_shown` |
| Select one tag | Show only cards with that tag | ✓ | `selected_tags_must_all_match` |
| Select several tags | Show only cards with all of them | ✓ | `selected_tags_must_all_match` |
| Request an unknown tag | Show no cards and say so | ✓ | `unknown_tag_matches_no_cards` |
| Tag choices | Sort by name | ✓ | `tag_choices_are_sorted_by_name` |
| Default view | Hide deprecated cards | ✓ | `CardDeprecationTests.browse_hides_deprecated_cards_unless_asked` |
| Show deprecated cards | Include and label them | ✓ | `CardDeprecationTests.browse_hides_deprecated_cards_unless_asked` |
| Show deprecated cards with a tag selected | Apply both filters | ✓ | `CardDeprecationTests.deprecated_filter_combines_with_tags` |
| Markup in card text or tag name | Display it literally in the browser | ✓ | `CardHtmlEscapingTests.html_like_card_text_is_escaped` |
| Click a question | Show its details in the side panel | ? | Browser script, no automated test |
| Type an unknown or already selected tag | Explain and do not submit | ? | Browser script, no automated test |
| Remove a selected tag | Keep the other filters | ? | Browser script, no automated test |

## Deprecation

References are in `CardDeprecationTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Open the deprecation page | Ask for confirmation and change nothing | ✓ | G |
| Confirm | Keep the card, hide it from the default view and confirm | ✓ | D |
| Confirm | Keep the card's tags | ✓ | `CardDataIntegrityTests.deprecation_keeps_tags` |
| Open or confirm for a deprecated card | Say so, offer no button and leave the card untouched | ✓ | `deprecating_again_changes_nothing` |
| Browse a deprecated card | Hide its Deprecate link | ✓ | L |
| Unknown card | 404 | ✓ | `unknown_card_is_not_found` |
| Markup in the question | Display it literally on the deprecation page | ✓ | `CardHtmlEscapingTests.html_like_card_text_is_escaped` |

## Admin

References are in `CardAdminTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Add a card | Accept all content fields | ✓ | `new_card_can_still_be_added` |
| Change question, answer, grading type or criteria on an existing card | Offer no field and ignore submitted values | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Change LLM guidance, tags or deprecated flag | Save | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Restore a deprecated card | Clear the flag | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Delete one card or a selection | Delete the cards and keep their decks and tags | ✓ | `cards_can_be_deleted_keeping_their_decks_and_tags` |
| Delete as non-staff | Redirect to admin login and keep the card | ✓ | `deleting_a_card_requires_admin_permission` |
| Delete as staff without the delete permission | 403 and keep the card | ✓ | `deleting_a_card_requires_admin_permission` |

## Tags

References are in `study_content/tests/test_tags.py`, class `TagNormalizationTests`,
unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Enter new tags | Collapse spaces and capitalise each word's first letter | ✓ | `new_tags_are_saved_normalized` |
| Tag contains other capitals or symbols | Leave them as typed | ✓ | `normalize_capitalizes_first_letters_and_keeps_the_rest` |
| Enter an existing tag with different case | Reuse the existing tag | ✓ | `existing_tag_is_reused_regardless_of_case` |
| Enter an existing tag with different spacing | Reuse the existing tag | ✓ | `existing_tag_is_reused_despite_different_spacing` |
| Enter case variants together | Save one tag | ✓ | `case_variants_in_one_entry_become_one_tag` |
| Non-ASCII case variants | Follow the database's `LOWER()` in every path | ✓ | `unicode_matching_is_the_same_in_one_entry_and_across_entries` |
| Two requests create the same tag at once | Both use one tag | ✓ | `concurrent_creation_returns_the_other_requests_tag` |
| Blank entries between commas | Ignore them | ✓ | `blank_entries_are_ignored` |
| Quoted tag containing a comma, first in the list | Save it as one tag | ✓ | `quoted_tag_can_contain_a_comma` |
| Quoted tag containing a comma, after a comma and space | TBD: should `history, "Paris, France"` keep Paris, France together? It is currently split into two tags. | ? | |
| Unclosed quote or tag over 100 characters | Report error and save no card or tag | ✓ | `invalid_tag_entry_saves_no_card_or_tag` |
| Saving tags fails unexpectedly | Save no card | ✓ | `card_is_not_saved_if_tag_assignment_fails` |
| Mixed-case entries across cards | Offer one tag in the browser | ✓ | `browse_lists_one_tag_after_mixed_case_entries` |
| Tag model form given a case or spacing variant | Report a duplicate | ✓ | `model_form_normalizes_before_checking_uniqueness` |
| Migrate existing duplicate tags | Merge into the oldest and keep card links | ✓ | `MergeDuplicateTagsMigrationTests.duplicates_merge_into_oldest_tag_with_normalized_names` |

## Data integrity

These cover the card and tag rules in [MODELS.md](../../../MODELS.md#study_content).
References are in `CardDataIntegrityTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Delete a user who authored a card | Block the deletion | ✓ | `card_author_cannot_be_deleted` |
| Delete a tag | Keep its cards | ✓ | `deleting_a_tag_keeps_its_cards` |
| Write an unrecognised length or grading type | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write the same card and tag link twice | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a case-insensitive duplicate tag | Database rejects it | ✓ | `test_tags.py`, `TagNormalizationTests.database_rejects_case_only_duplicates` |
