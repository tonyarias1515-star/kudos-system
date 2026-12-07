"""Tests for the Kudos System. Run: python -m unittest discover -s tests -v"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kudos import create_app, services  # noqa: E402
from kudos.db import DEMO_PASSWORD, get_db, init_db  # noqa: E402

CSRF = "test-token"


class KudosTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.app = create_app({"TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test"})
        with self.app.app_context():
            init_db()
            self.ids = {r["username"]: r["id"] for r in get_db().execute("SELECT id, username FROM users")}
        self.client = self.app.test_client()

    def tearDown(self):
        os.close(self.db_fd)
        os.unlink(self.db_path)

    # helpers -------------------------------------------------------------
    def login(self, username="aroha"):
        with self.client.session_transaction() as s:
            s["csrf_token"] = CSRF
        return self.client.post(
            "/login", data={"username": username, "password": DEMO_PASSWORD, "csrf_token": CSRF}
        )

    def send(self, to="ben", message="Thanks for the help!"):
        return self.client.post(
            "/kudos",
            data={"recipient_id": self.ids[to], "message": message, "csrf_token": CSRF},
            follow_redirects=True,
        )

    def count_kudos(self):
        with self.app.app_context():
            return get_db().execute("SELECT COUNT(*) FROM kudos").fetchone()[0]


class TestAuth(KudosTestCase):
    def test_dashboard_requires_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_bad_password_rejected(self):
        with self.client.session_transaction() as s:
            s["csrf_token"] = CSRF
        r = self.client.post("/login", data={"username": "aroha", "password": "nope", "csrf_token": CSRF})
        self.assertIn(b"Incorrect username or password", r.data)

    def test_post_without_csrf_rejected(self):
        self.login()
        r = self.client.post("/kudos", data={"recipient_id": self.ids["ben"], "message": "hi"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.count_kudos(), 0)

    def test_api_requires_login(self):
        self.assertEqual(self.client.get("/api/kudos").status_code, 401)


class TestGiveKudos(KudosTestCase):
    def test_colleague_list_excludes_self(self):
        self.login("aroha")
        names = [u["display_name"] for u in self.client.get("/api/users").get_json()["users"]]
        self.assertNotIn("Aroha Ngata", names)
        self.assertIn("Ben Carter", names)

    def test_submit_and_see_in_feed(self):
        self.login()
        r = self.send(message="Great demo today!")
        self.assertIn(b"Kudos sent!", r.data)
        self.assertIn(b"Great demo today!", r.data)

    def test_message_is_html_escaped(self):
        self.login()
        r = self.send(message="<script>alert(1)</script>")
        self.assertNotIn(b"<script>alert(1)</script>", r.data)
        self.assertIn(b"&lt;script&gt;", r.data)

    def test_validation_rules(self):
        self.login("aroha")
        cases = [
            ("ben", "   ", b"can&#39;t be empty"),
            ("ben", "x" * 501, b"limited to 500 characters"),
            ("aroha", "me!", b"to yourself"),
        ]
        for to, msg, expected in cases:
            with self.subTest(to=to, msg=msg[:10]):
                self.assertIn(expected, self.send(to=to, message=msg).data)
        self.assertEqual(self.count_kudos(), 0)

    def test_unknown_recipient(self):
        self.login()
        with self.client.session_transaction() as s:
            s["csrf_token"] = CSRF
        r = self.client.post("/api/kudos", json={"recipient_id": 9999, "message": "hi"},
                             headers={"X-CSRF-Token": CSRF})
        self.assertEqual(r.status_code, 400)

    def test_500_characters_allowed(self):
        self.login()
        self.send(message="x" * 500)
        self.assertEqual(self.count_kudos(), 1)

    def test_duplicate_blocked(self):
        self.login()
        self.send(message="Thanks!")
        r = self.send(message="  thanks!  ")
        self.assertIn(b"already sent this exact message", r.data)
        self.assertEqual(self.count_kudos(), 1)

    def test_daily_limit(self):
        self.login()
        for i in range(services.DAILY_LIMIT):
            self.send(message=f"Thanks #{i}")
        r = self.send(message="One too many")
        self.assertIn(b"limit of 10 kudos per day", r.data)
        self.assertEqual(self.count_kudos(), services.DAILY_LIMIT)

    def test_feed_pagination(self):
        with self.app.app_context():
            db = get_db()
            db.executemany(
                "INSERT INTO kudos (sender_id, recipient_id, message) VALUES (?, ?, ?)",
                [(self.ids["ben"], self.ids["chen"], f"msg {i}") for i in range(25)],
            )
            db.commit()
        self.login()
        p1 = self.client.get("/api/kudos").get_json()
        p2 = self.client.get("/api/kudos?page=2").get_json()
        self.assertEqual(len(p1["items"]), 20)
        self.assertTrue(p1["has_next"])
        self.assertEqual(len(p2["items"]), 5)
        self.assertFalse(p2["has_next"])


class TestModeration(KudosTestCase):
    def setUp(self):
        super().setUp()
        self.login("aroha")
        self.send(message="Inappropriate message")
        with self.app.app_context():
            self.kid = get_db().execute("SELECT id FROM kudos").fetchone()[0]

    def admin_post(self, action, **data):
        return self.client.post(f"/admin/kudos/{self.kid}/{action}",
                                data={"csrf_token": CSRF, **data}, follow_redirects=True)

    def test_non_admin_cannot_moderate(self):
        self.assertEqual(self.client.get("/admin/kudos").status_code, 403)
        self.assertEqual(self.admin_post("hide", reason="x").status_code, 403)

    def test_hide_removes_from_feed_and_records_fields(self):
        self.login("admin")
        self.admin_post("hide", reason="Offensive language")
        feed = self.client.get("/api/kudos").get_json()["items"]
        self.assertEqual(feed, [])
        with self.app.app_context():
            row = get_db().execute("SELECT * FROM kudos WHERE id = ?", (self.kid,)).fetchone()
        self.assertEqual(row["is_visible"], 0)
        self.assertEqual(row["moderated_by"], self.ids["admin"])
        self.assertIsNotNone(row["moderated_at"])
        self.assertEqual(row["moderation_reason"], "Offensive language")

    def test_hide_requires_reason(self):
        self.login("admin")
        r = self.admin_post("hide", reason=" ")
        self.assertIn(b"give a reason", r.data)

    def test_unhide_restores(self):
        self.login("admin")
        self.admin_post("hide", reason="Mistake")
        self.admin_post("unhide")
        self.assertEqual(len(self.client.get("/api/kudos").get_json()["items"]), 1)

    def test_delete_is_permanent_but_logged(self):
        self.login("admin")
        self.admin_post("delete", reason="Spam")
        self.assertEqual(self.count_kudos(), 0)
        with self.app.app_context():
            log = get_db().execute("SELECT * FROM moderation_log").fetchall()
        self.assertEqual(log[0]["action"], "delete")
        self.assertEqual(log[0]["message_snapshot"], "Inappropriate message")

    def test_api_moderation(self):
        self.login("admin")
        h = {"X-CSRF-Token": CSRF}
        r = self.client.patch(f"/api/admin/kudos/{self.kid}", json={"is_visible": False, "reason": "Spam"}, headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.delete("/api/admin/kudos/999", headers=h).status_code, 404)

    def test_admin_page_shows_hidden_items(self):
        self.login("admin")
        self.admin_post("hide", reason="Offensive")
        page = self.client.get("/admin/kudos").data
        self.assertIn(b"Inappropriate message", page)
        self.assertIn(b"Hidden", page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
