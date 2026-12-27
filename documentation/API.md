# AmataShield API reference

Generated from the running code by `scripts/make_api_docs.py`. All endpoints are under `/api`, return JSON, and (except health, register, login and the cooperative list) need a logged-in session cookie.
Every POST/PATCH/DELETE must send the header `X-Requested-With: AmataShield`. Errors look like `{"error": "message"}` with an HTTP status (401 not logged in, 403 not allowed, 404 not found or not yours, 409 wrong state, 422 invalid input, 503 AI unavailable).

## admin

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/admin/audit/verify` | `audit_verify` |  |
| GET | `/api/admin/users` | `users` |  |
| POST | `/api/admin/users/<pid>/activate` | `activate` |  |
| POST | `/api/admin/users/<pid>/deactivate` | `deactivate` | Suspension without an end date, recorded as a Code of Conduct matter. Use /api/staff/users/<id>/moderate |
| POST | `/api/admin/users/<pid>/verify` | `verify` | Verification needs an approved identity or legal document (owner's rule, 29 Nov 2026). |

## ai

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/ai/<aid>/confirm` | `confirm` |  |
| POST | `/api/ai/<aid>/reject` | `reject` |  |
| GET | `/api/ai/status` | `ai_status` |  |
| POST | `/api/evidence/<ev_pid>/analyze` | `analyze` |  |
| POST | `/api/transactions/<pid>/ai-summary` | `ai_summary` |  |
| GET | `/api/transactions/<pid>/checks` | `checks` | Rule-based consistency checks. Works without any AI service. |

## chat

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/analytics` | `analytics` |  |
| GET | `/api/analytics/export.csv` | `analytics_csv` |  |
| GET | `/api/transactions/<pid>/messages` | `list_messages` |  |
| POST | `/api/transactions/<pid>/messages` | `send_message` |  |

## community

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/appeals` | `appeal` |  |
| POST | `/api/feedback` | `site_feedback` |  |
| GET | `/api/feedback/mine` | `my_feedback` |  |
| POST | `/api/public/contact` | `public_contact` | 'Contact the team' for people who cannot log in: banned or suspended users, someone whose ID was used by |
| POST | `/api/reports` | `report` |  |
| GET | `/api/reports/mine` | `my_reports` |  |
| POST | `/api/transactions/<pid>/delete` | `delete_deal` | Only deals that never became an agreement of both sides (waiting, expired, declined or cancelled before |
| GET | `/api/transactions/<pid>/feedback` | `deal_feedback` |  |
| POST | `/api/transactions/<pid>/feedback` | `give_feedback` |  |
| POST | `/api/users/<pid>/follow` | `follow` |  |
| DELETE | `/api/users/<pid>/follow` | `unfollow` |  |
| GET | `/api/users/<pid>/profile` | `profile` |  |
| GET | `/api/users/me/following` | `following` |  |

## assistant

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/assistant` | `ask` |  |

## auth

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/auth/google` | `google_login` | 'Continue with Google'. The browser gets a signed ID token from Google; we check it with Google, then either |
| GET | `/api/auth/google/pending` | `google_pending` |  |
| POST | `/api/auth/login` | `login` | Log in with a phone number OR a confirmed email address, and the password. |
| POST | `/api/auth/logout` | `logout` |  |
| GET | `/api/auth/me` | `me` |  |
| POST | `/api/auth/register` | `register` | Create an account. Required: role, name, phone, password (not needed when signing up with Google), consent, |
| GET | `/api/cooperatives` | `cooperatives` |  |
| PATCH | `/api/users/me` | `update_me` |  |
| POST | `/api/users/me/password` | `change_password` |  |
| GET | `/api/users/me/payment-methods` | `list_methods` |  |
| POST | `/api/users/me/payment-methods` | `add_method` |  |
| DELETE | `/api/users/me/payment-methods/<int:mid>` | `delete_method` |  |

## account

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/auth/reset/confirm` | `reset_confirm` |  |
| POST | `/api/auth/reset/request` | `reset_request` |  |
| GET | `/api/users/<pid>/photo` | `get_photo` |  |
| POST | `/api/users/me/deactivate` | `deactivate_me` |  |
| POST | `/api/users/me/delete` | `delete_me` |  |
| GET | `/api/users/me/documents` | `my_docs` |  |
| POST | `/api/users/me/documents` | `upload_doc` |  |
| POST | `/api/users/me/email/send-code` | `email_send_code` |  |
| POST | `/api/users/me/email/verify` | `email_verify` |  |
| POST | `/api/users/me/phone/confirm` | `phone_change_confirm` |  |
| POST | `/api/users/me/phone/request` | `phone_change_request` |  |
| GET | `/api/users/me/phone/request` | `phone_change_status` |  |
| POST | `/api/users/me/photo` | `upload_photo` |  |
| PATCH | `/api/users/me/settings` | `settings` |  |

## posts

| Method | Path | Handler | Note |
|---|---|---|---|
| DELETE | `/api/comments/<cid>` | `delete_comment` | The writer deletes a comment; the author of the post can also remove comments under it. |
| POST | `/api/comments/<cid>/hide` | `hide_comment` |  |
| POST | `/api/comments/<cid>/report` | `report_comment` |  |
| GET | `/api/posts` | `feed` |  |
| POST | `/api/posts` | `create` |  |
| GET | `/api/posts/<pid>` | `one` | One post (shared link). Visitors get the public version. |
| DELETE | `/api/posts/<pid>` | `delete` |  |
| GET | `/api/posts/<pid>/comments` | `comments` | Comments, oldest first, each with its answers. Members only. |
| POST | `/api/posts/<pid>/comments` | `add_comment` | Comment on a post, or answer a comment (answer_to). The author of the post or comment gets an alert. |
| POST | `/api/posts/<pid>/hide` | `hide` |  |
| POST | `/api/posts/<pid>/like` | `like` |  |
| GET | `/api/posts/<pid>/photo` | `photo` | Public, like the posts: only photos of visible posts by active accounts. |
| POST | `/api/posts/<pid>/report` | `report` |  |
| GET | `/api/public/home` | `public_home` | Hot deals and community highlights for visitors. Deals show no names, phones or exact places: only the |
| GET | `/api/public/posts` | `public_feed` | The same feed for visitors without an account: no full names, no profile links. |

## dashboard

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/dashboard` | `dashboard` |  |
| GET | `/api/notifications` | `notifications` |  |
| GET | `/api/notifications/poll` | `notifications_poll` | Small request made every 20 seconds by open pages: unread count and notifications newer than ?after=<id>, |
| POST | `/api/notifications/read` | `mark_read` |  |

## disputes

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/disputes` | `list_disputes` |  |
| GET | `/api/disputes/<pid>` | `get_dispute` |  |
| POST | `/api/disputes/<pid>/events` | `add_event` |  |
| POST | `/api/disputes/<pid>/proposals/<int:event_id>/respond` | `respond` |  |
| POST | `/api/disputes/<pid>/resolve` | `resolve` |  |
| POST | `/api/disputes/<pid>/withdraw` | `withdraw` |  |

## transactions

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/evidence/<ev_pid>/file` | `evidence_file` |  |
| GET | `/api/jobs` | `open_jobs` |  |
| POST | `/api/jobs/<jpid>/accept` | `accept_job` |  |
| POST | `/api/jobs/<jpid>/apply` | `apply_job` |  |
| POST | `/api/jobs/<jpid>/cancel` | `cancel_job` |  |
| POST | `/api/jobs/<jpid>/decline` | `decline_job` |  |
| POST | `/api/jobs/<jpid>/select` | `select_driver` |  |
| GET | `/api/jobs/mine` | `my_jobs` |  |
| GET | `/api/routing/status` | `routing_status` |  |
| GET | `/api/transactions` | `list_transactions` |  |
| GET | `/api/transactions/<pid>` | `get_transaction` |  |
| POST | `/api/transactions/<pid>/arrived` | `arrived` | Milk arrived: with the buyer's four-number code, or with the reason why there is no code. |
| POST | `/api/transactions/<pid>/cancel` | `cancel` |  |
| POST | `/api/transactions/<pid>/confirm` | `confirm` |  |
| POST | `/api/transactions/<pid>/decision` | `decision` |  |
| POST | `/api/transactions/<pid>/decline` | `decline` |  |
| POST | `/api/transactions/<pid>/disputes` | `open_dispute` |  |
| POST | `/api/transactions/<pid>/driver-arrived` | `driver_arrived` |  |
| PUT | `/api/transactions/<pid>/dropoff` | `set_dropoff` |  |
| POST | `/api/transactions/<pid>/eta` | `trip_eta` | Arrival time for a leg: Google Maps baseline x the carrier's own learned pace. |
| POST | `/api/transactions/<pid>/evidence` | `upload_evidence` |  |
| GET | `/api/transactions/<pid>/evidence` | `list_evidence` |  |
| GET | `/api/transactions/<pid>/export.pdf` | `export_pdf` | Download the deal record as a PDF (people in the deal, their cooperative, and case staff). |
| POST | `/api/transactions/<pid>/job` | `post_job` |  |
| POST | `/api/transactions/<pid>/quality` | `quality` |  |
| POST | `/api/transactions/<pid>/quality/waive` | `waive` |  |
| POST | `/api/transactions/<pid>/transport/self` | `transport_self` |  |

## health

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/health` | `health` |  |

## listings

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/listings` | `create_listing` |  |
| GET | `/api/listings` | `search_listings` |  |
| GET | `/api/listings/<pid>` | `get_listing` |  |
| POST | `/api/listings/<pid>/book` | `book` |  |
| POST | `/api/listings/<pid>/cancel` | `cancel_listing` |  |
| POST | `/api/listings/<pid>/save` | `save_listing` | Save a listing, or remove it if it was saved. |
| GET | `/api/listings/for-you` | `for_you` | Up to three open listings that fit this person, each with the reasons. |
| GET | `/api/milk-alerts` | `my_alerts` |  |
| POST | `/api/milk-alerts` | `add_alert` | Tell me when a new listing fits: type, district, price and litres. |
| DELETE | `/api/milk-alerts/<int:aid>` | `remove_alert` |  |

## payments

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/payments/<pid>/confirm` | `confirm` |  |
| POST | `/api/payments/<pid>/reject` | `reject` |  |
| POST | `/api/payments/<pid>/report` | `report` |  |

## subscriptions

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/plans` | `plans` |  |
| GET | `/api/staff/plans` | `all_plans` |  |
| POST | `/api/staff/plans` | `create_plan` |  |
| POST | `/api/staff/plans/<pid>/toggle` | `toggle_plan` |  |
| GET | `/api/staff/subscriptions` | `pending` |  |
| POST | `/api/staff/subscriptions/<pid>/decide` | `decide` |  |
| GET | `/api/staff/subscriptions/<pid>/proof` | `proof` |  |
| POST | `/api/subscriptions` | `request_subscription` |  |
| GET | `/api/subscriptions/mine` | `mine` |  |

## public_config

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/public/config` | `public_config` |  |

## public_site_info

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/public/site-info` | `public_site_info` | Business and legal details for the Privacy Policy page; empty fields are sent as empty text. |

## safety

| Method | Path | Handler | Note |
|---|---|---|---|
| POST | `/api/push/key` | `push_key` | The server's public key, which the phone needs to accept its alerts (made at the first call). |
| POST | `/api/push/off` | `push_off` |  |
| POST | `/api/push/on` | `push_on` |  |
| POST | `/api/users/<pid>/block` | `block` |  |
| DELETE | `/api/users/<pid>/block` | `unblock` |  |
| GET | `/api/users/me/blocked` | `blocked` |  |
| GET | `/api/users/me/devices` | `my_devices` | Logins used in the last 8 days and not signed out (a login ends by itself after 7 days without use). |
| POST | `/api/users/me/devices/sign-out` | `sign_out_devices` | Sign out one device (id), or every device except this one. |
| GET | `/api/users/me/export.json` | `export_me` | Everything the person gave to AmataShield, in one file. Other people's names, phones and words are left out. |
| POST | `/api/users/me/protect` | `protect` | For an account that somebody else used. See services/devices.py for what it does. |

## staff

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/staff/appeals` | `appeals` |  |
| POST | `/api/staff/appeals/<pid>/decide` | `decide_appeal` |  |
| GET | `/api/staff/bans` | `bans` |  |
| POST | `/api/staff/bans/<pid>/sign` | `sign_ban` | The second person signs the permanent ban, or refuses it (then it becomes an ordinary suspension). |
| GET | `/api/staff/docs` | `docs` |  |
| GET | `/api/staff/docs/<pid>/file` | `doc_file` |  |
| POST | `/api/staff/docs/<pid>/review` | `review_doc` |  |
| GET | `/api/staff/feedback` | `feedback` |  |
| POST | `/api/staff/feedback/<pid>` | `handle_feedback` |  |
| POST | `/api/staff/login` | `login` |  |
| GET | `/api/staff/members` | `members` |  |
| POST | `/api/staff/members` | `add_member` |  |
| POST | `/api/staff/members/<pid>/<action>` | `member_active` |  |
| POST | `/api/staff/members/<pid>/reset` | `reset_member` |  |
| POST | `/api/staff/otp/email` | `send_email_code` |  |
| GET | `/api/staff/overview` | `overview` |  |
| GET | `/api/staff/phone-changes` | `phone_changes` |  |
| POST | `/api/staff/phone-changes/<pid>/close` | `phone_change_close` |  |
| POST | `/api/staff/phone-changes/<pid>/code` | `phone_change_code` | Code for a phone number change, sent by WhatsApp to the NEW number (this proves the person owns it). |
| GET | `/api/staff/reports` | `reports` |  |
| POST | `/api/staff/reports/<pid>/decide` | `decide_report` | Uphold (optionally with an enforcement action and a strike) or dismiss a report. |
| GET | `/api/staff/resets` | `resets` |  |
| POST | `/api/staff/resets/<pid>/close` | `reset_close` |  |
| POST | `/api/staff/resets/<pid>/code` | `reset_code` | Make a fresh code and a WhatsApp link that opens the staff member's WhatsApp with the message ready. |
| GET | `/api/staff/site-info` | `site_info_form` |  |
| POST | `/api/staff/site-info` | `site_info_save` |  |
| GET | `/api/staff/users` | `users` |  |
| GET | `/api/staff/users/<pid>` | `user_detail` |  |
| POST | `/api/staff/users/<pid>/moderate` | `moderate` |  |
| POST | `/api/staff/verify` | `verify` |  |

## kb

| Method | Path | Handler | Note |
|---|---|---|---|
| GET | `/api/staff/email` | `email_status` |  |
| POST | `/api/staff/email/retry` | `email_retry` |  |
| POST | `/api/staff/email/test` | `email_test` |  |
| GET | `/api/staff/kb` | `kb_list` |  |
| POST | `/api/staff/kb` | `kb_add` |  |
| POST | `/api/staff/kb/<pid>` | `kb_edit` |  |
| DELETE | `/api/staff/kb/<pid>` | `kb_delete` |  |
| POST | `/api/staff/kb/<pid>/toggle` | `kb_toggle` |  |
| POST | `/api/staff/kb/test` | `kb_test` |  |
| POST | `/api/staff/kb/unanswered/<int:uid>/ignore` | `kb_ignore` |  |
