# Cards and their tags

Who can see and change cards, and what each change does. [MODELS.md](../../../MODELS.md#card)
explains why card content never changes. [Deck management](decks.md) covers how
cards behave inside decks. [Coverage](../README.md#reading-coverage) refers to
`study_content/tests/test_cards.py`, except the Tags table. Test references omit
the `test_` prefix.

## Access

Your Cards lists the user's own private cards. Published Cards is a staff page.
Owner and Other are non-staff, and Staff don't own the card. Other includes a
card's creator when they don't own it. Published cards have no owner. Check each
write by direct POST.

| Action | Staff | Owner | Other | Anonymous |
| --- | --- | --- | --- | --- |
| Open Your Cards or add a private card | Allow ✓ Y C | Allow ✓ Y C | Allow ✓ Y | Login ✓ BA CA |
| See a private card in Your Cards, active or deprecated | Hidden ✓ Y | Show ✓ Y | Hidden ✓ Y | — |
| See a published card in Your Cards | Hidden ✓ Y | — | Hidden ✓ Y | — |
| Open Published Cards | Allow ✓ B | — | 403 ✓ BN | Login ✓ BA |
| Add a published card | Allow ✓ P | — | 403 ✓ PN | Login ✓ CA |
| See a tag used only on a private card | Hidden ✓ T | Show ✓ T | Hidden ✓ T | — |
| See creators' emails on the card pages | Hidden ✓ E | Hidden ✓ E | — | — |
| See the Deprecate link on an active published card | Show ✓ S | — | — | — |
| See the Deprecate link on an active private card | — | Show ✓ L | — | — |
| Open the deprecation page or deprecate, published card | Allow ✓ S | — | 403 ✓ R | Login ✓ DA |
| Open the deprecation page or deprecate, private card | 404 ✓ N | Allow ✓ G D | 404 ✓ N | Login ✓ DA |
| Open the deprecation page, deprecated published card | Allow ✓ X | — | 404 ✓ X | Login ✓ DA |

**Login** redirects to the login page with a return URL and changes nothing.

- **Y** `CardBrowserTests.your_cards_shows_only_the_users_own_private_cards`
- **B** `CardBrowserTests.published_cards_shows_staff_every_published_card`
- **BN** `CardBrowserTests.non_staff_users_cannot_open_published_cards`
- **BA** `CardBrowserTests.anonymous_visitor_is_redirected_to_login`
- **T** `CardBrowserTests.requesting_a_tag_from_another_page_does_not_reveal_it`
- **E** `CardBrowserTests.creator_emails_are_not_shown`
- **C** `CardCreationTests.signed_in_user_can_save_a_card`
- **P** `CardCreationTests.staff_can_add_a_published_card`
- **PN** `CardCreationTests.non_staff_users_cannot_add_a_published_card`
- **CA** `CardCreationTests.anonymous_visitor_is_redirected_to_login`
- **S** `CardDeprecationTests.staff_can_deprecate_another_users_published_card`
- **L** `CardDeprecationTests.link_is_shown_to_the_owner`
- **G** `CardDeprecationTests.get_asks_for_confirmation_without_deprecating`
- **R** `CardDeprecationTests.non_staff_users_cannot_deprecate_a_published_card`
- **N** `CardDeprecationTests.another_users_private_card_is_not_found`
- **X** `CardDeprecationTests.deprecated_published_card_is_not_found_by_other_users`
- **D** `CardDeprecationTests.owner_can_deprecate_and_card_is_kept`
- **DA** `CardDeprecationTests.anonymous_visitor_is_redirected_to_login`

## Creation

References are in `CardCreationTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Anonymous GET or POST | Redirect to login and save nothing | ✓ | `anonymous_visitor_is_redirected_to_login` |
| Staff or non-staff user submits a valid card on Add Card | Say the card is private, save it active and private, make the user its creator and owner, and confirm | ✓ | `signed_in_user_can_save_a_card` |
| Staff submits a valid card on Add Published Card | Say the card will be published, save it with its tags, the user as creator and no owner, and confirm | ✓ | `staff_can_add_a_published_card` |
| Staff sends a different visibility to either page | Ignore it and use the page's own | ✓ | `submitted_visibility_is_ignored` |
| Surrounding whitespace in text fields | Save the trimmed text | ✓ | `all_fields_are_saved_without_surrounding_whitespace` |
| Omit criteria, LLM guidance and tags | Save empty strings and no tags | ✓ | `optional_fields_can_be_left_out` |
| Omitted, blank or whitespace-only question or answer | Report error and save nothing | ✓ | `missing_or_invalid_fields_are_rejected` |
| Omitted, blank or unrecognised length or grading type | Report error and save nothing | ✓ | `missing_or_invalid_fields_are_rejected` |
| Form is rejected | Refill every valid field, including tags | ✓ | `rejected_card_keeps_what_was_typed` |
| Request also sends a creator, owner, deprecated flag, parent card or previous revision | Ignore them | ✓ | `undisplayed_fields_cannot_be_set_by_the_request` |

## Browsing

References are in `CardBrowserTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Signed-in navigation | Link to Your Cards, and to Published Cards for staff only | ✓ | `navigation_and_pages_link_to_card_pages` |
| Open either card page | Link to its own page for adding a card | ✓ | `navigation_and_pages_link_to_card_pages` |
| Card details in the page source | Include its content, length, grading fields, tags, visibility and ID | ✓ | `page_includes_each_cards_details` |
| Select one tag | Show only cards with that tag | ✓ | `selected_tags_must_all_match` |
| Select several tags | Show only cards with all of them | ✓ | `selected_tags_must_all_match` |
| Request a tag with different case or spacing | Match it as tag entry does and show the tag's own spelling | ✓ | `tag_filter_ignores_case_and_spacing` |
| Request the same tag in two cases | Select it once | ✓ | `tag_requested_in_two_cases_is_selected_once` |
| Request an unknown tag, alone or with a known one | Show no cards and say so | ✓ | `unknown_tag_matches_no_cards` |
| Tag choices | List each tag once, sorted by name | ✓ | `tag_choices_are_sorted_by_name` |
| Tag used only on cards the page doesn't list, or on none | Don't offer it | ✓ | `tag_choices_come_only_from_the_cards_on_the_page` |
| Tag used only on deprecated cards | Offer it only while deprecated cards are shown | ✓ | `tag_choices_come_only_from_the_cards_on_the_page` |
| Request a tag used only on cards the page doesn't list | Treat it as unknown and don't show its real spelling | ✓ | T |
| Default view | Hide deprecated cards | ✓ | `CardDeprecationTests.browse_hides_deprecated_cards_unless_asked` |
| Show deprecated cards | Include and label them | ✓ | `CardDeprecationTests.browse_hides_deprecated_cards_unless_asked` |
| Show deprecated cards with a tag selected | Apply both filters | ✓ | `CardDeprecationTests.deprecated_filter_combines_with_tags` |
| Markup in card text or tag name | Display it literally in the browser | ✓ | `CardHtmlEscapingTests.html_like_card_text_is_escaped` |
| Click a question | Copy its details into the side panel | ? | Browser script, no automated test |
| Type an unknown or already selected tag | Explain and do not submit | ? | Browser script, no automated test |
| Type an existing tag with different case or spacing | Accept it | ? | Browser script, no automated test |
| Remove a selected tag | Keep the other filters | ? | Browser script, no automated test |

## Deprecation

References are in `CardDeprecationTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Open the deprecation page | Show the question, a warning and a button, and leave the card active | ✓ | G |
| Confirm | Keep the card, hide it from the default view and confirm | ✓ | D |
| Staff confirms for a published card | Return to Published Cards | ✓ | S |
| Confirm | Keep the card's tags | ✓ | `CardDataIntegrityTests.deprecation_keeps_tags` |
| GET for a card that is already deprecated | Say so, offer no button and leave the card, its tags and its decks unchanged | ✓ | `get_for_a_deprecated_card_offers_no_button` |
| POST for a card that is already deprecated | Redirect to Your Cards and leave the card, its updated time, tags and decks unchanged | ✓ | `post_for_a_deprecated_card_changes_nothing` |
| Owner or staff browses a deprecated card | Hide its Deprecate link | ✓ | `link_is_hidden_on_deprecated_cards` |
| GET or POST for an unknown card | 404 | ✓ | `unknown_card_is_not_found` |
| Markup in the question | Display it literally on the deprecation page | ✓ | `CardHtmlEscapingTests.html_like_card_text_is_escaped` |

## Admin

References are in `CardAdminTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Add a private card | Make the signed-in admin its creator, ignoring a submitted one, and save the owner, visibility, tags and every content and grading field | ✓ | `new_card_can_still_be_added` |
| Change question, answer, grading type or criteria on an existing card | Offer no field and ignore submitted values | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Change LLM guidance, tags or deprecated flag | Save | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Change length on an existing card | Save | ✓ | `length_of_an_existing_card_can_be_changed` |
| Change the creator of an existing card | Show it read-only and ignore the submitted value | ✓ | `creator_of_an_existing_card_cannot_be_changed` |
| Add a published card without an owner | Save it | ✓ | `published_card_is_added_without_an_owner` |
| Add a published card with an owner, or a private card without one | Report error and save nothing | ✓ | `published_card_is_added_without_an_owner` |
| Change the owner of an existing card, private or published | Show it read-only and ignore the submitted value | ✓ | `owner_of_an_existing_card_cannot_be_changed` |
| Filter the card list by owner, visibility or deprecated flag | List only matching cards | ✓ | `cards_can_be_filtered_by_owner_visibility_and_deprecation` |
| Admin lists or opens another user's private card | Show it | ✓ | `admin_shows_other_users_private_cards` |
| Open a card and submit co-authors | Show them read-only and ignore submitted values | ✓ | `co_authors_are_shown_but_cannot_be_changed` |
| Open a card and submit a visibility, parent card or previous revision | Show all three read-only and ignore submitted values | ✓ | `visibility_and_origin_are_shown_but_cannot_be_changed` |
| Restore a deprecated card | Clear the flag | ✓ | `existing_card_content_is_locked_but_other_fields_save` |
| Delete one card or a selection | Delete only those cards and keep their decks and tags | ✓ | `cards_can_be_deleted_keeping_their_decks_and_tags` |
| Delete a published card that has private copies, or a card that has been replaced | Refuse, naming what needs it, and delete nothing | ✓ | `deletion_is_blocked_while_other_cards_need_the_card` |
| Select every revision of a card and delete them together | Refuse and delete nothing | ✓ | `deletion_is_blocked_while_other_cards_need_the_card` |
| Delete as non-staff | Redirect to admin login and keep the card | ✓ | `deleting_a_card_requires_admin_permission` |
| Delete as staff without the delete permission | 403 and keep the card | ✓ | `deleting_a_card_requires_admin_permission` |
| Delete as staff with only the delete permission | Delete the card | ✓ | `deleting_a_card_requires_admin_permission` |

## Tags

References are in `study_content/tests/test_tags.py`, class `TagNormalizationTests`,
unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Enter new tags | Collapse spaces and capitalise each word's first letter | ✓ | `new_tags_are_saved_normalized` |
| Enter new tags with other capitals or symbols, such as `postgreSQL` or `c++` | Change only the first letter | ✓ | `new_tags_are_saved_normalized`, `normalize_capitalizes_first_letters_and_keeps_the_rest` |
| Enter an existing tag with different case | Reuse the existing tag | ✓ | `existing_tag_is_reused_regardless_of_case` |
| Enter an existing tag with different spacing | Reuse the existing tag | ✓ | `existing_tag_is_reused_despite_different_spacing` |
| Enter case variants together | Save one tag | ✓ | `case_variants_in_one_entry_become_one_tag` |
| Enter `Straße` and `STRASSE`, together or on separate cards | Keep two tags, as the database's `LOWER()` does | ✓ | `unicode_matching_is_the_same_in_one_entry_and_across_entries` |
| Lookup misses a tag that exists by the time of the insert (simulated in one request) | Recover and return the existing tag | ✓ | `simulated_lost_race_returns_the_existing_tag` |
| Two requests really create the same tag at the same time | Both succeed and share one tag | ? | Not tested. The row above checks only the recovery step. |
| Blank entries between commas | Ignore them | ✓ | `blank_entries_are_ignored` |
| Quoted tag containing a comma, first or later in the list | Save it as one tag | ✓ | `quoted_tag_can_contain_a_comma` |
| Unclosed quote or tag over 100 characters | Report error and save no card or tag | ✓ | `invalid_tag_entry_saves_no_card_or_tag` |
| Saving tags fails unexpectedly (simulated) | Save no card | ✓ | `card_is_not_saved_if_tag_assignment_fails` |
| Enter `history` and `HISTORY` on separate cards | Save both cards and list one tag choice in the card browser | ✓ | `browse_lists_one_tag_after_mixed_case_entries` |
| Tag model form given a case or spacing variant | Report that the tag already exists | ✓ | `model_form_normalizes_before_checking_uniqueness` |
| Migrate existing duplicate tags | Merge into the oldest and keep card links | ✓ | `MergeDuplicateTagsMigrationTests.duplicates_merge_into_oldest_tag_with_normalized_names` |

## Data integrity

These cover the card and tag rules in [MODELS.md](../../../MODELS.md#study_content).
References are in `CardDataIntegrityTests` unless another class is given.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Delete a user who is a card's creator or owner | Block the deletion | ✓ | `card_creator_and_owner_cannot_be_deleted` |
| Record co-authors on a card | Keep the creator and list every co-author | ✓ | `card_can_credit_co_authors` |
| Delete a user who is a card's co-author | Block the deletion | ✓ | `co_author_cannot_be_deleted` |
| Delete a card with co-authors | Remove the credit and keep the users | ✓ | `deleting_a_card_keeps_its_co_authors` |
| Record the same co-author on a card twice | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Migrate cards created before owners were added | Make the author the creator, keep the card's decks, and leave the owner empty | ✓ | `CardOwnershipMigrationTests.existing_cards_keep_their_creator_and_have_no_owner` |
| Create a card without giving a visibility | Make it private | ✓ | `new_cards_are_private` |
| Save an existing card with a different visibility | Raise an error and keep the saved value | ✓ | `visibility_cannot_change_after_creation` |
| Create a card | Start with no parent card or previous revision | ✓ | `new_cards_have_no_origin_or_history` |
| Private copy with a parent card and a later revision | Reach both from the published card, and the later revision from the earlier one | ✓ | `private_copy_keeps_its_parent_and_revision_links` |
| Deprecate a published card | Leave its private copies unchanged | ✓ | `deprecating_a_published_card_leaves_its_copies_unchanged` |
| Delete a published card that has private copies | Block the deletion | ✓ | `published_card_with_copies_cannot_be_deleted` |
| Delete a card that has been replaced, alone or together with its replacement | Block the deletion until the replacement is gone | ✓ | `revisions_can_only_be_deleted_newest_first` |
| Save an existing card with a different creator, parent card or previous revision | Raise an error and keep the saved value | ✓ | `creator_and_origin_cannot_change_after_creation` |
| Save an existing linked card with a different owner or deprecated flag | Save | ✓ | `other_fields_of_a_linked_card_can_change` |
| Migrate cards created before visibility existed | Mark them published | ✓ | `CardOwnershipMigrationTests.existing_cards_are_published` |
| Delete a tag | Keep its cards | ✓ | `deleting_a_tag_keeps_its_cards` |
| Write an unrecognised length or grading type | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a published card with an owner, or a private card without one | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write an unrecognised visibility | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a published card with a parent card | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a card as its own previous revision | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a second replacement for one card | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Migrate cards and decks created before the links existed | Leave parent card, previous revision and source deck empty | ✓ | `CardOwnershipMigrationTests.existing_cards_and_decks_have_no_links` |
| Write the same card and tag link twice | Database rejects it | ✓ | `database_rejects_invalid_rows` |
| Write a case-insensitive duplicate tag | Database rejects it | ✓ | `test_tags.py`, `TagNormalizationTests.database_rejects_case_only_duplicates` |
