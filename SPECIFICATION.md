# Kudos System Specification

**Project:** Kudos for the internal employee portal (Datacom)
**Author:** Antonio Arias, Graduate Developer acting as AI Architect
**Status:** ✅ Approved for implementation
**Repository:** https://github.com/tonyarias1515-star/kudos-system

---

## 0. How this specification was produced

1. **Initial prompt given to the agentic AI**
   > Create a feature for our internal web app that allows users to give 'kudos' to their colleagues. A user should be able to select another user from a list, write a short message of appreciation, and submit it. There should also be a public feed on the main dashboard where all recently submitted kudos are visible.

2. **AI-generated draft.** The AI produced user stories 1–4, a two-table schema (`users`, `kudos`) and the main endpoints.

3. **Architect review: changes I made before approving**

| # | Gap found in the AI draft | Change made |
|---|---|---|
| R1 | No content moderation at all | Added **User Story 5** (admin can hide or delete inappropriate kudos) with acceptance criteria |
| R2 | No way to restore a mistakenly hidden message | Hiding is a reversible soft hide (`is_visible`); deleting is a separate, permanent action |
| R3 | No accountability for moderation | Added `moderated_by`, `moderated_at`, `moderation_reason` to `kudos`, plus a `moderation_log` audit table that survives deletions |
| R4 | Spam and duplicates not considered | Added a daily send limit (10 per 24 h) and duplicate detection (same sender, recipient and message within 24 h) |
| R5 | Self-kudos allowed | Blocked in the application layer and with a DB `CHECK` constraint |
| R6 | Feed unbounded | Pagination (20 per page) and a composite index on `(is_visible, created_at)` |
| R7 | Security not addressed | Login required, role-based admin access, CSRF tokens, output escaping, parameterised SQL |

4. **Approval.** The spec below is the final version that was approved and used to drive implementation.

---

## 1. Functional Requirements

### 1.1 User Stories

1. As a **user**, I can log in so that kudos are tied to my identity.
2. As a **user**, I can select a colleague from a list (which excludes me).
3. As a **user**, I can write a message of appreciation of up to 500 characters.
4. As a **user**, I can submit the kudos, and it is stored in the database.
5. As a **user**, I can view a paginated public feed of recent kudos on the dashboard.
6. **(Added in review)** As an **administrator**, I can **hide or delete** inappropriate kudos messages so that the public feed stays professional.
7. **(Added in review)** As an **administrator**, I can **restore** a hidden kudos and see an **audit log** of all moderation actions.

### 1.2 Acceptance Criteria

**Login (US1)**
- Unauthenticated users are redirected to `/login`. API calls return `401`.
- Wrong credentials show "Incorrect username or password" without saying which one was wrong.

**Select colleague (US2)**
- The list is sorted by display name and never contains the current user.

**Write message (US3)**
- The message is trimmed. An empty message is rejected. 1–500 characters is accepted, 501 or more is rejected.
- A live character counter is shown on the form.

**Submit (US4)**
- On success, a confirmation message appears and the kudos shows at the top of the feed.
- Rejected when: the recipient is missing or unknown, the sender is the recipient, the sender has hit the daily limit (10 per rolling 24 h), or it duplicates an earlier kudos (same sender, recipient and message, case-insensitive, within 24 h).
- Every error shows a clear message and nothing is saved.

**Public feed (US5)**
- Shows sender, recipient, message and timestamp, newest first, 20 per page with Newer and Older links.
- Only kudos where `is_visible = true` appear.
- Messages are HTML-escaped (no XSS).

**Moderation (US6–US7)**
- Only users with `is_admin = true` can open `/admin/kudos` or the moderation API. Everyone else gets `403`.
- The admin view lists all kudos, including hidden ones, with their status.
- **Hide** requires a reason. It sets `is_visible = false`, `moderated_by`, `moderated_at` and `moderation_reason`, and removes the kudos from the public feed immediately.
- **Restore** sets `is_visible = true` and clears the reason.
- **Delete** asks for confirmation and removes the row permanently.
- Every hide, restore and delete writes a `moderation_log` entry with the admin, action, reason and a snapshot of the message.

### 1.3 Non-functional Requirements
- Responsive layout. The form and feed stack on screens narrower than 760 px.
- Input validation runs on the server. Client-side limits are only for convenience.
- Errors are logged on the server. Users see friendly 403, 404 and 500 pages.

### 1.4 Edge Cases Considered

| Case | Handling |
|---|---|
| Spam or flooding | Daily limit of 10 |
| Duplicate submissions or double-click | 24 h duplicate check |
| Offensive content | Admin hide or delete, with audit log |
| Admin hides by mistake | Restore |
| HTML or script in a message | Auto-escaped by Jinja2 |
| Very long words | CSS `overflow-wrap:anywhere` |
| Recipient account deleted | `ON DELETE CASCADE` on kudos |
| Moderator account deleted | `moderated_by` is set to `NULL` |

---

## 2. Technical Design

### 2.1 Stack
Python 3.10+, Flask 3, SQLite (swappable for PostgreSQL), server-rendered Jinja2 templates, and a small JSON API. Tests use `unittest` with the Flask test client.

### 2.2 Database Schema

**users**

| Field | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| username | TEXT UNIQUE NOT NULL | |
| display_name | TEXT NOT NULL | |
| password_hash | TEXT NOT NULL | Werkzeug hash |
| is_admin | BOOLEAN NOT NULL DEFAULT false | Role flag |
| created_at | DATETIME DEFAULT now | |

**kudos**

| Field | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| sender_id | FK → users.id | ON DELETE CASCADE |
| recipient_id | FK → users.id | ON DELETE CASCADE, `CHECK sender_id <> recipient_id` |
| message | TEXT NOT NULL | `CHECK length 1–500` |
| created_at | DATETIME DEFAULT now | |
| **is_visible** | **BOOLEAN NOT NULL DEFAULT true** | **Added in review**: soft hide |
| **moderated_by** | **FK → users.id, NULL** | **Added in review**: ON DELETE SET NULL |
| **moderated_at** | **DATETIME NULL** | **Added in review** |
| **moderation_reason** | **TEXT NULL** | **Added in review** |

Indexes: `(is_visible, created_at DESC)` for the feed, and `(sender_id, created_at)` for the rate-limit and duplicate checks.

**moderation_log** (added in review)

| Field | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| kudos_id | INTEGER NOT NULL | No FK, so entries survive a hard delete |
| admin_id | FK → users.id | |
| action | TEXT | `hide`, `unhide` or `delete` |
| reason | TEXT NULL | |
| message_snapshot | TEXT | Message text at the time of the action |
| created_at | DATETIME DEFAULT now | |

Relationships: `users 1—* kudos` (as sender), `users 1—* kudos` (as recipient), `users 1—* moderation_log`.

### 2.3 Endpoints

**HTML**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET/POST | `/login` | – | Log in |
| POST | `/logout` | user | Log out |
| GET | `/?page=n` | user | Dashboard: form and feed |
| POST | `/kudos` | user | Submit kudos (form) |
| GET | `/admin/kudos?page=n` | admin | Moderation table and log |
| POST | `/admin/kudos/<id>/hide` | admin | Hide (needs `reason`) |
| POST | `/admin/kudos/<id>/unhide` | admin | Restore |
| POST | `/admin/kudos/<id>/delete` | admin | Permanent delete |
| GET | `/health` | – | Health check |

**JSON API**

| Method | Path | Auth | Body | Responses |
|---|---|---|---|---|
| GET | `/api/users` | user | – | `200 {users:[{id,display_name}]}` |
| GET | `/api/kudos?page=n` | user | – | `200 {items, page, has_next}` |
| POST | `/api/kudos` | user | `{recipient_id, message}` | `201 {id}` · `400 {error}` · `401` |
| PATCH | `/api/admin/kudos/<id>` | admin | `{is_visible: bool, reason}` | `200` · `400` · `403` · `404` |
| DELETE | `/api/admin/kudos/<id>` | admin | `{reason?}` | `204` · `403` · `404` |

State-changing requests need a CSRF token, sent as the `csrf_token` form field or the `X-CSRF-Token` header.

### 2.4 Components

```
kudos/
├── __init__.py   App factory, error handlers, /health
├── db.py         Connection, schema init, demo seed, `flask init-db`
├── services.py   All business rules: validation, rate limit, duplicates, feed, moderation
├── auth.py       Login/logout, login_required, admin_required, CSRF
├── views.py      Dashboard and kudos submission (HTML)
├── api.py        JSON API
├── admin.py      Moderation pages
├── templates/    base, login, dashboard, admin/moderation, error
└── static/style.css   Responsive styles
```
UI flow: **Login → Dashboard** (Give Kudos form + Recent Kudos feed) **→ Moderation** (admins only: table with Hide, Restore and Delete, plus the log).

### 2.5 Security
- Passwords are hashed with Werkzeug (scrypt/pbkdf2). The session cookie is HttpOnly and SameSite=Lax.
- The session is regenerated on login. The `next` redirect only allows local paths.
- Role check on every admin route (`admin_required`).
- CSRF token on every state-changing request.
- Parameterised SQL everywhere. Jinja2 auto-escaping on all output.
- Validation runs server-side in a single service layer shared by the HTML pages and the API.

### 2.6 Performance
- Pagination with `LIMIT 21 OFFSET n` (one extra row tells us whether there is a next page).
- Composite indexes for the feed query and the per-sender checks.
- Future: cache the first feed page for about 30 seconds, and move to PostgreSQL with keyset pagination at scale.

### 2.7 Error Handling and Logging
- Validation errors are raised as `KudosError`. They show as flash messages in HTML and as `400 {error}` in the API.
- Custom 403, 404 and 500 pages. Unhandled exceptions are logged with a traceback.
- The moderation audit trail is kept in `moderation_log`.

---

## 3. Implementation Plan

| # | Task | Depends on |
|---|---|---|
| T1 | Project scaffold, app factory, config | – |
| T2 | Schema (`users`, `kudos` with moderation fields, `moderation_log`), seed, `init-db` | T1 |
| T3 | Auth: login, logout, `login_required`, `admin_required`, CSRF | T2 |
| T4 | Service layer: create_kudos (validation, limit, duplicates), get_feed (pagination) | T2 |
| T5 | Dashboard UI: colleague select, message form with counter, feed | T3, T4 |
| T6 | JSON API: users, feed, create | T3, T4 |
| T7 | Moderation service: hide, unhide, delete, audit log | T4 |
| T8 | Admin UI and moderation API | T3, T7 |
| T9 | Error pages, logging, responsive CSS | T5, T8 |
| T10 | Automated tests and README | all |

### 3.1 Testing Strategy
`tests/test_kudos.py` has 20 `unittest` tests using the Flask test client and a temporary database:
- **Auth:** login redirect, bad password, CSRF rejection, API 401.
- **Give kudos:** colleague list excludes self, submit and see in feed, XSS escaping, empty, 501-char and self validation, 500 characters allowed, unknown recipient, duplicates, daily limit, pagination.
- **Moderation:** non-admin gets 403, hide removes from the feed and fills the moderation fields, a reason is required, restore, delete is permanent but logged, moderation API, admin page shows hidden items.

Result: **20 / 20 passing**.

### 3.2 Deployment
- Set a strong `SECRET_KEY` environment variable. Run behind a WSGI server (`gunicorn "kudos:create_app()"`) with HTTPS.
- Run `flask --app kudos init-db` once. Replace the demo users with the company SSO in production.
- Moving to PostgreSQL for multi-instance deployment needs only a change in `db.py`.

---

## 4. Reflection

1. **Spec-driven vs. traditional coding.** Writing the spec first meant every design decision (moderation, anti-spam, security) was made before any code. Implementation became a matter of following the task list rather than discovering requirements along the way.
2. **Hardest part of the review.** Spotting what the AI left out. Its draft fully answered the literal request but missed moderation, accountability and abuse cases. Those only appear when you think about real users and admins.
3. **Effect on quality.** Because the moderation fields and audit log were in the schema from the start, the code needed no migrations or rework. Every acceptance criterion maps to an automated test.
