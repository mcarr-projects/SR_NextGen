# Accounts

Who can create, use and manage an account. [MODELS.md](../../../MODELS.md#accounts)
explains why activation and AI approval are separate. [Coverage](../README.md#reading-coverage)
refers to `accounts/tests/test_accounts.py`. Test references omit the `test_` prefix.

## Sign-up

References are in `SignUpTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Signed-out visitor opens the home page | Link to sign-up, login and password reset | ✓ | `signed_out_home_page_links_to_the_account_pages` |
| Open the sign-up page | Ask only for email, password and confirmation | ✓ | `page_asks_only_for_email_and_password` |
| Submit valid details | Create an active, AI-unapproved account with that password | ✓ | `valid_sign_up_creates_an_account_without_signing_in`, `CustomUserCreationFormTests` |
| Submit valid details | Say the user can log in and that AI features need separate approval, without signing in | ✓ | `valid_sign_up_creates_an_account_without_signing_in` |
| Post staff, superuser or AI approval values too | Ignore them | ✓ | `posted_privileges_are_ignored` |
| Use a registered email, in the same or different capitals | Show one error beside the email field, create nothing and keep the existing password | ✓ | `registered_email_is_rejected` |
| Use an email with capitals | Keep them before the @, lowercase the domain, and accept the email as typed at login | ✓ | `email_keeps_its_capitals_and_works_as_typed` |
| Leave the email blank or malformed | Report error and create nothing | ✓ | `missing_or_malformed_email_is_rejected` |
| Mismatched, short, common, all-numeric or email-like password | Report that specific error and create nothing | ✓ | `unacceptable_password_is_rejected` |

## Sign-in and sign-out

References are in `SignInTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Correct email and password | Sign in and open the home page, which shows the email | ✓ | `email_and_password_sign_in_and_open_home` |
| Correct password, email capitalised differently | Sign in to the same account | ✓ | `email_case_does_not_matter` |
| Authenticate through Django's async interface, email capitalised differently | Find the same account | ✓ | `async_authentication_ignores_email_case` |
| Any AI approval status | Sign in normally | ✓ | `ai_approval_does_not_affect_sign_in` |
| Wrong password, unknown email or inactive account | Refuse with the same message | ✓ | `failed_sign_ins_look_the_same` |
| Account deactivated while signed in | Next request to a protected page redirects to login | ✓ | `deactivating_a_user_ends_their_access` |
| Return URL within the site | Open that page | ✓ | `return_url_is_followed_only_within_the_site` |
| Return URL on another site | Open the home page instead | ✓ | `return_url_is_followed_only_within_the_site` |
| Signed-in home page | Show a form with a Log Out button | ✓ | `log_out_button_signs_out_and_opens_home` |
| Submit logout | Sign out using the form's CSRF token and open the home page | ✓ | `log_out_button_signs_out_and_opens_home` |
| Open the logout URL directly (GET) | Return 405 and stay signed in | ✓ | `opening_the_logout_url_does_not_sign_out` |

## Passwords

The home page links to password reset for signed-out visitors. No page links to
password change. References are in `PasswordTests`. Tests capture email in
memory, so real delivery is not covered.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Request a reset for an active account | Email only that address and keep the current password | ✓ | `reset_emails_only_the_account_holder` |
| Request a reset with the email capitalised differently | Email the stored address | ✓ | `reset_ignores_email_case` |
| Request a reset over HTTPS or HTTP | Link to the same domain and protocol as the request | ✓ | `reset_link_uses_the_requested_domain_and_protocol` |
| Request a reset for an unknown or inactive account | Show the same confirmation page and send nothing | ✓ | `reset_does_not_reveal_unknown_or_inactive_accounts` |
| Set a new password from the emailed link | Change only that user's password | ✓ | `reset_link_replaces_the_password_once` |
| Open a used reset link | Report it as invalid | ✓ | `reset_link_replaces_the_password_once` |
| Choose a common password from the link | Report error and keep the old password | ✓ | `reset_rejects_a_weak_password` |
| Request a reset in production | Deliver the email. Not working yet: production has no email settings, so sending should fail silently while the page still says an email was sent | ? | |
| Request a reset through Cloudflare and Nginx | Link to the public domain over HTTPS. Depends on the proxy passing the original host and protocol, which these tests cannot check | ? | |
| Signed-out visitor opens or posts to password change | Redirect to login with return URL and change nothing | ✓ | `signed_out_visitor_cannot_change_a_password` |
| Change password with the wrong current password | Report error and keep the old password | ✓ | `password_change_requires_the_current_password` |
| Change password with the right current password | Change only that user's password and stay signed in | ✓ | `password_change_requires_the_current_password` |

## User administration

**Admin** is a superuser. **Staff** has no user permissions unless stated.
Check each write by direct POST. Refused requests must change no user.

| Action | Admin | Staff | Non-staff | Anonymous |
| --- | --- | --- | --- | --- |
| List users | Allow ✓ L | 403 ✓ S | Login ✓ N | Login ✓ N |
| Open a user | Allow ✓ C | 403 ✓ S | Login ✓ N | Login ✓ N |
| Add a user | Allow ✓ A | 403 ✓ S | Login ✓ N | Login ✓ N |
| Change a user | Allow ✓ C | 403 ✓ S | Login ✓ N | Login ✓ N |
| Set a user's password | Allow ✓ P | 403 ✓ S | Login ✓ N | Login ✓ N |
| Delete a user | Allow ✓ D | 403 ✓ S | Login ✓ N | Login ✓ N |

**Login** redirects to the admin login page. Keys refer to `UserAdminTests`.

- **L** `list_is_sorted_searched_and_filtered`
- **C** `admin_can_set_each_ai_approval_status`
- **A** `admin_can_add_a_user_who_can_sign_in`
- **P** `admin_can_set_a_users_password`
- **D** `admin_can_delete_a_user_who_owns_nothing`
- **S** `staff_without_user_permissions_are_refused`
- **N** `non_staff_and_signed_out_users_are_sent_to_the_admin_login`

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| Staff with only the view permission | Can open a user, but changing one returns 403 | ✓ | `staff_with_only_view_permission_cannot_change_users` |
| Admin opens, searches or filters the list | Sort by email, search by email, filter by AI status | ✓ | L |
| Admin adds a user | Save the chosen AI status without staff rights, and the user can sign in | ✓ | A |
| Admin adds or renames a user to a registered email, in the same or different capitals | Show one error beside the email field and change nothing | ✓ | `registered_email_is_reported_when_adding_or_changing` |
| Admin changes only the capitals in a user's email | Save the new spelling | ✓ | `admin_can_change_the_case_of_an_email` |
| Admin sets any of the four AI statuses | Save it and leave the user's name, email, password and staff, superuser and active flags unchanged | ✓ | C |
| Admin submits an unknown AI status | Report error and keep the old status | ✓ | `unknown_ai_approval_status_is_rejected` |
| Admin deactivates a user | The user can no longer sign in | ✓ | `admin_can_deactivate_a_user` |
| Password text posted to the user change form | Ignore it and keep the password | ✓ | `change_form_cannot_overwrite_the_password` |
| Admin deletes a deck owner, singly or in bulk | Block the deletion and keep the users and the deck | ✓ | `admin_cannot_delete_a_deck_owner` |

[Decks](../study_content/decks.md#data-integrity) and
[cards](../study_content/cards.md) cover the same block outside the admin.

## Creating users in code

References are in `UserManagerTests`.

| Scenario | Expected outcome | Coverage | Test reference |
| --- | --- | --- | --- |
| `create_user` | Save an active, AI-unapproved user without staff or superuser rights | ✓ | `create_user_returns_saved_user` |
| `create_user` | Store the password hashed | ✓ | `create_user_returns_saved_user` |
| `create_user` with no email | Raise an error and save nothing | ✓ | `email_is_required` |
| `create_superuser` | Save an active user with staff and superuser rights | ✓ | `create_superuser_returns_saved_user` |
| `create_superuser` with either right turned off | Raise an error and save nothing | ✓ | `create_superuser_rejects_reduced_privileges` |
| Write an identical email twice, bypassing forms | Database rejects it | ✓ | `database_rejects_a_repeated_email` |
| Write the same email in different capitals, bypassing forms | Database rejects it | ✓ | `database_rejects_the_same_email_in_different_case` |
