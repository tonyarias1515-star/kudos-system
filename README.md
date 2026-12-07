# Kudos System

An internal employee-portal feature where colleagues give each other **kudos**, with a public feed and admin **content moderation**. Built with a spec-driven workflow; see [`SPECIFICATION.md`](SPECIFICATION.md).

## Features
- Log in, choose a colleague, write a message (max 500 characters) and send kudos
- Paginated public feed on the dashboard
- Anti-spam: 10 kudos per day, duplicate detection, no self-kudos
- Admin moderation: hide (with a reason), restore, permanent delete, audit log
- JSON API, CSRF protection, responsive UI
- 20 automated tests

## Run it locally
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app kudos init-db
flask --app kudos run
```
Open http://127.0.0.1:5000. Demo users: `admin` (moderator), `aroha`, `ben`, `chen`, `divya`. The password for all of them is `password123`.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Project structure
```
kudos/           Flask app (auth, views, api, admin, services, db, templates, static)
tests/           unittest suite
SPECIFICATION.md Approved requirements and technical design
```
