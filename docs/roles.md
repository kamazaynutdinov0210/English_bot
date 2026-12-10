# Roles & permissions matrix

Least privilege. Server-side checks.

| Capability | Super Admin | Content Manager | Teacher/Reviewer | Support | User |
|---|---|---|---|---|---|
| own learning data | ✓ | ✓ | ✓ | ✓ | ✓ |
| manage own settings/notifications | ✓ | ✓ | ✓ | ✓ | ✓ |
| create/edit/publish courses & lessons | ✓ | ✓ | – | – | – |
| manage video/subtitles/questions | ✓ | ✓ | – | – | – |
| manage reading/writing tasks | ✓ | ✓ | ✓(writing review) | – | – |
| manage vocabulary | ✓ | ✓ | – | – | – |
| manage placement items | ✓ | ✓ | ✓ | – | – |
| review writing appeals | ✓ | – | ✓ | – | – |
| view placement item stats / problem questions | ✓ | ✓ | ✓ | – | – |
| view AI-quality stats | ✓ | – | ✓ | – | – |
| view notification delivery stats | ✓ | – | – | ✓ | – |
| manage users | ✓ | – | – | ✓(support, limited) | – |
| **set roles** | ✓ | – | – | – | – |
| system settings / secrets | ✓ | – | – | – | – |
| view others' personal data | ✓ | – | – | ✓(support) | – |
| audit log | ✓ | – | – | – | – |
| secure upload | ✓ | ✓ | – | – | – |
| content JSON export | ✓ | ✓ | – | – | – |

Grant via CLI `python -m app.cli grant-admin <telegram_id> <role>` or `POST /api/admin/users/{id}/role` (Super Admin). First admin bootstrapped with `INITIAL_ADMIN_TELEGRAM_IDS`. All critical admin actions audit-logged. Content manager **cannot** see personal writing data; support **cannot** edit content.


