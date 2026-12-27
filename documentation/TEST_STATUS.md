# Test status (AmataShield 1.7.0, 27 December 2026)

Version 1.7.0: **181 passed, 0 failed** (`python -m pytest`), with 16 new tests in `tests/test_v17_from_ingazi.py`: devices,
copied login after logout, protection and its 24-hour lock, phone alerts (sealed for one phone, expiry, refused addresses),
handover code (hidden from others, guessing stopped), milk alerts, saved, For you, comments, blocking, two signatures,
independent appeals, data download. A 1.6.0 database with deals was upgraded and opened. Headless Chrome (390 px): these
screens in light, night and Kinyarwanda, no script errors, no sideways scrolling.
**Not tested:** a real alert arriving on a real phone (the test server had no internet), and iPhones.

## Earlier versions

Version 1.6.0: **161 passed, 0 failed** (`python -m pytest`), with 9 new tests in `tests/test_v16_community.py`: public
post shows first name only and no profile link; photo cleaned of GPS and camera data and resized; posting rules
(photo required for "My cow", text required otherwise, unknown kind, non-image refused, visitors and staff cannot post);
ten posts a day; likes, delete own only, paging and filter; report (URGENT staff alert) and staff hide (only roles with
moderate.warn); homepage deals without names, phones or places; one tip a day, switch off, Kinyarwanda text, none for
staff; tip list rotation. Headless Chrome (400 px): homepage deals and posts, public feed, join pop-up only after
scrolling past the 2nd post, in-app feed with photo, composer, tip notification. No script errors.


Version 1.5.2: **152 passed, 0 failed** (`python -m pytest`), with 5 new tests in `tests/test_v152_android.py`: manifest
served and complete (icons exist), every user page links it (staff page does not), offline page and service worker,
assetlinks empty until configured, assetlinks filled when configured. Headless Chrome: manifest errors none,
installability errors none, service worker controls the page, offline navigation shows "No internet - AmataShield".


Version 1.5.1: **146 passed, 0 failed** (`python -m pytest`), including 6 new tests in `tests/test_v151_legal.py`:
site details empty at first; owner saves and the public page API shows them (spaces tidied, empty clears, audit entries);
only the owner and only known fields; owner permission listed; a staff member opening a chat is logged once per opening;
legal page has Policy 1.1 and the authorities' numbers. Two 1.2 tests now expect policy version 1.1.
Browser check (headless Chrome, 420x900): policy page with empty details, owner filling the form, policy page showing the
saved details, authorities list stacked as cards on a phone. No script errors.

Version 1.5.0 command: `python -m unittest discover -s tests -t .` (or `python -m pytest`). Result on 2 Dec 2026: **140 passed, 0 failed** (131 from 1.4.1 and 9 new 1.5 tests in `tests/test_v15_features.py`; the 1.1 hold test now checks that a booking still waits at 2 minutes and expires after 3 minutes). `node tests/frontend_unit.mjs`: all passed.

A browser walkthrough was also run with headless Chrome on a 390x844 phone screen: landing page (EN and RW), help chat, login, buyer dashboard, deal page, PDF and PNG export, listing, public profile, follow, settings (night theme, Kinyarwanda), help, verification, staff sign-in with authenticator enrolment, staff console, users, user detail, staff accounts. Version 1.3 walkthrough: registration with an ID photo, "Finish your account" checklist, posting refused until a payment method is added, alerts banner and settings, a buyer booking that raised the farmer's bell through polling with the service worker registered, staff training an answer in English and Kinyarwanda and the help chat using it, automatic email page. No script errors were logged (only the expected 401/409 answers).

Version 1.5 browser walkthrough (headless Chrome, 390x844): deal chat between buyer, seller and hired driver (sending,
day separators, sender names and roles, read-only notice), 3-minute countdown on a waiting booking, unread badges on the
deals list, dashboard analytics card, farmer and driver analytics in English and Kinyarwanda. No script errors.

## test_v15_features.py (9)
- test_hold_is_three_minutes_and_shown_everywhere
- test_hold_text
- test_everyone_in_the_deal_can_chat_and_outsiders_cannot
- test_chat_works_while_waiting_for_confirmation_and_closes_when_deal_ends
- test_message_rules
- test_staff_can_read_but_not_write_and_coop_cannot_read
- test_seller_and_buyer_analytics
- test_period_filter_and_csv
- test_driver_analytics_and_access

## What is NOT tested
- Real email delivery through Brevo/SMTP (the Brevo request format and the retry logic are tested with a fake server; tests capture emails in memory).
- Real Google sign-in (token checks are tested with fake Google answers) and the alert sound on real phones.
- Gunicorn on Render (not installable in the test environment; the same `run:app` object was tested).
- Gemini and Google Maps with real keys (fallback paths are tested).
- Kinyarwanda wording quality (needs a fluent reviewer).
- Field use with real farmers, buyers and drivers.

## test_accounts.py (9)
- test_admin_only_endpoints
- test_csrf_header_required
- test_login_throttle
- test_password_is_hashed_in_database
- test_payment_methods
- test_phone_formats_normalised
- test_profile_and_password_change
- test_register_login_logout_me
- test_registration_validation

## test_contract.py (4)
- test_deal_actions_have_handlers_for_every_server_action
- test_every_api_path_used_by_the_frontend_exists
- test_every_data_act_has_a_handler
- test_frontend_files_have_no_inline_styles_or_scripts

## test_deal_flow.py (17)
- test_booking_hold_expires_and_litres_return
- test_booking_requires_other_party_confirmation_and_records_both_timestamps
- test_buy_request_answered_by_farmer
- test_cannot_overbook_or_book_own_or_wrong_role
- test_decline_and_cancel_release_litres
- test_listing_roles_and_filters
- test_listing_validation
- test_outsider_cannot_see_deal_or_evidence
- test_buyer_rejection_opens_dispute
- test_complete_happy_path_with_driver
- test_no_agreed_range_still_releases_but_says_so
- test_self_transport_and_out_of_range_needs_buyer_waiver
- test_unclear_photo_requires_redo_and_does_not_release
- test_audit_chain_detects_tampering
- test_evidence_is_immutable_in_database
- test_rejects_fake_and_oversized_files
- test_upload_metadata_hash_and_original_preserved

## test_disputes_payments_ai.py (16)
- test_amount_mismatch_warning_and_rules
- test_rejected_payment_flags_both_and_opens_dispute_then_recovers
- test_third_party_cannot_touch_payment
- test_coop_admin_can_observe_and_comment_only
- test_open_comment_evidence_withdraw
- test_outsider_blocked_and_events_immutable
- test_extraction_is_a_suggestion_until_a_person_confirms
- test_gemini_errors_are_handled
- test_outsider_cannot_analyse
- test_reading_mismatch_between_ai_and_tester_is_flagged
- test_summary_sends_no_names_or_phones
- test_unconfigured_returns_503_not_crash
- test_dashboard_for_each_role
- test_duplicate_file_flagged
- test_path_traversal_blocked
- test_security_headers_and_static_pages

## test_routing.py (14)
- test_bicycle_has_no_traffic_preference
- test_buyer_sets_dropoff_seller_cannot
- test_cache_saves_repeat_calls_for_five_minutes
- test_google_request_shape_and_motorcycle_mode
- test_no_key_uses_clearly_labelled_estimate
- test_places_copied_from_listing_and_buyer_profile
- test_two_wheeler_falls_back_to_drive_then_to_rough_estimate
- test_validation_and_access
- test_arrival_records_actual_time_and_flags_overrun
- test_deadline_passed_while_in_transit
- test_no_personal_adjustment_before_three_trips_and_factor_is_clamped
- test_personal_pace_is_learned_after_three_trips
- test_release_warns_when_expected_trip_is_longer_than_agreed
- test_within_limit_is_reported_as_fine

## test_sample_data.py (2)
- test_sample_sql_loads_and_demo_users_can_log_in
- test_schema_can_be_applied_twice

## test_v12_features.py (31)
- test_email_code_for_staff
- test_enrolment_then_totp_code_then_wrong_code
- test_least_privilege
- test_owner_bootstrap_from_environment
- test_staff_password_rule
- test_users_cannot_use_staff_accounts_on_the_user_login
- test_reset_by_email
- test_reset_by_whatsapp_with_support_staff
- test_unknown_phone_gets_the_same_answer
- test_wrong_codes_lock_the_code
- test_deactivate_then_login_reactivates
- test_delete_needs_no_open_deals
- test_email_verification_and_email_notifications
- test_language_and_theme
- test_profile_photos_hidden_until_enabled
- test_registration_records_account_kind_and_policy_version
- test_personal_and_company_documents
- test_buy_request_partial_offer_leaves_the_rest_open
- test_feedback_between_deal_participants
- test_follow_and_get_notified_of_new_posts
- test_website_feedback_and_staff_reply
- test_moderation_history_cannot_be_edited
- test_report_uphold_with_strike_suspends_and_user_can_appeal
- test_suspension_ends_by_itself
- test_three_strikes_ban
- test_delete_only_one_sided_deals
- test_export_pdf
- test_manual_proof_of_payment
- test_faq_answers_in_both_languages
- test_public_config_and_legal_pages
- test_dry_run_changes_nothing_and_apply_anonymises

## test_v13_features.py (19)
- Provider choice (Brevo, Resend, SMTP, forced); readiness needs MAIL_FROM.
- Background sender: sends, erases the text, retries 5 times, keeps non-code text for staff retry; Brevo request shape.
- No email when the request fails; notification emails with links; staff email page, test email, permissions.
- HTML email escapes user text.
- Staff train answers in English and Kinyarwanda; unanswered questions listed and marked answered; edit, hide, delete, audit.
- Trained answers beat the built-in FAQ; one-language answers fall back to the other language.
- Validation, staff permissions, masking of phone numbers and emails in unanswered questions.
- Notification polling (first poll sets the starting point); service worker and alert sound are served.
- Registration needs an ID (personal/farmer) or legal documents (cooperative/company), by account type.
- Payment method (MoMo Pay, MoMo wallet or bank; "other" does not count) and document needed before posting or booking.
- A refused document blocks trading again.
- Login with a confirmed email only; a confirmed email belongs to one account.
- Google: new user finishes registration (no password needed), existing account linked by email, bad tokens
  (wrong app, expired, unconfirmed email, wrong issuer) refused, switched off without a client ID, CSP allows Google.

## test_v14_identity.py (7)
- The same ID number (written with spaces or dashes too) cannot open a second account.
- A banned person cannot return with a new phone and the same ID (ID_BLOCKED), but can still appeal.
- An account deleted by its owner frees its document number.
- RDB numbers are checked and required; later uploads are checked too; the same document file cannot be reused.
- Phone change: password checked, number in use refused, code to the new number by WhatsApp, same account id and
  deals after the change, old number no longer logs in, staff permission.
- "Contact the team" without login: linked to the banned account, robot field dropped, 3 per hour limit.
