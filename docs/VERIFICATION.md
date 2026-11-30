# Verification — 1.2.0

## Automated checks

Run with Python 3.12 and the pinned production dependencies:

```
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/admin.js
node --check web/workspace.js
```

56 automated tests pass. The suite retains the 1.1 authentication, registration, numeric Telegram ownership, role enforcement, signed Telegram authentication, payment idempotency and amount/currency checks, private notes, projects, refunds, admin content, announcements, bot fallback and diagnostic checks.

New coverage:
- Group roles scoped to one group; immediate revocation and protected ownership.
- No role grants to outsiders; students cannot view other students’ results or invitations.
- Mentor coursework permissions; paid lesson access remains per account.
- Rotated/paused invitations, idempotent join at capacity, archive/restore without deletion.
- Assignment validation, duplicate protection and actual quiz results.
- Group announcements, leave/removal and cross-group authorization.
- Private personal tasks, validated dates and preferences; real completions only in study activity.
- Server-selected Free/Plus/Mentor/Center AI routes; client-supplied routing ignored.
- No expensive fallback, failed-request quota restoration, daily quota enforcement.
- Private chat history scoped to lesson and provider; clearing history does not reset quotas.
- No profile identity or API keys in provider prompts/public endpoints.
- Provider-specific payloads, bounded configuration and repeated schema migrations.

## Browser QA

An isolated `/tmp` database and temporary QA entrypoints were used outside the repository. No production accounts, payments, messages, purchases or administrator roles were changed by QA.

Verified in the cloud browser: new registration/language screen, desktop light/dark dashboards, personal planner, task creation, Russian/English language switching, course/lesson search and navigation, lesson-aware AI dialog, owner group details, role update to group admin, member table, assignments and admin provider diagnostics. Phone-sized QA uses the actual application in a 390px iframe; this exercises responsive media queries without modifying production code.

## External services

API payload and billing/permission failure tests use mocks. A passing health check is not a certification of a live AI response or Stars transaction. New DeepSeek key and a funded/authorized OpenAI key must be supplied in Railway Variables. The admin system page and startup probes report each real provider response separately. No real Stars charge or refund was initiated during this release.

Production retains one worker, one replica and persistent SQLite volume. Stop the local QA preview and restore `scripts/dev.mjs` before committing. Never publish QA entrypoints or a test database.
