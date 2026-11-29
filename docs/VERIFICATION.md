# Verification — 1.1.0

## Automated

`python -m unittest discover -s tests -v`

37 integration/security tests cover:

- Required registration, login/logout, password checks and private lesson gating.
- Signed Telegram initData and numeric-ID administrator access.
- Answer privacy, correct/incorrect answers, boolean rejection, XP idempotency.
- Free projects versus paid advanced modules.
- Stars identity, amount/currency matching and duplicate successful-payment processing.
- Cross-user note/ticket isolation; persistent bookmarks and code drafts.
- Project submission, administrator feedback, XP only after approval, resubmission reset.
- One-time Telegram account linking and prevention of replacing registered identities.
- AI-unconfigured response, API request without profile name/birth year (mock provider).
- Group isolation and cross-origin mutation rejection.
- Trilingual curriculum consistency for all 80 units.
- Administrator lesson edits without exposing quiz answers to learners.

`node --check web/app.js` and `node --check web/admin.js` validates browser JavaScript syntax.

- AI diagnostic classification separates exhausted API quota from request throttling.
- Staff grant, change, immediate revocation, owner protection and blocked-account safeguards.
- Role-scoped API access and absence of unrelated student/financial data for support and mentor roles.
- Draft/published multilingual announcements, numeric-ID validation, search pagination, literal search and completed-only statistics.
- Ticket close/reopen auditing, explicit denied `/admin` reply and image-upload fallback.

## Browser checks

Registration through all profile steps; course open; Python quiz and feedback; UZ/RU/EN switching; saved note retained across language switch; independent project submission form; JavaScript output (1 then 2); infinite loop stopped at the two-second limit. Synthetic development account only.

1.1 browser checks: owner dashboard, add support staff, three-language announcement creation and student visibility, reply and close ticket, system status, UZ/RU/EN admin switch. Tested against an isolated local fixture database; no production learner records or permissions were changed.

## Live verification boundary

Railway release 1.1 reached SUCCESS; production logs confirmed both bot identities and successful profile-photo installation. The initial OpenAI probe returned HTTP 429 (quota/rate limit), so live AI success is not certified. Telegram signed-user login and actual Stars payment/refund still require owner-side verification. Backend payment and AI tests use controlled inputs/mocks. Do not claim live payment or AI verification from a passing `/health` check.

## Scope

20 introductory tracks, 60 free learning units (including practice/project tasks), 20 additional paid lessons. This is a starting curriculum, not a complete professional degree or a promise to replace every offline course. Server-side arbitrary code execution and video courses are not included. No load/stress test or independent security audit has been performed.
