"""Business rules for kudos: validation, anti-spam, feed and moderation.

Routes (HTML and JSON) both call these functions, so the rules live in one place.
"""

from dataclasses import dataclass
from typing import List, Optional

from .db import get_db

MAX_MESSAGE_LENGTH = 500
DAILY_LIMIT = 10           # kudos a user can send per rolling 24 hours
DUPLICATE_WINDOW_HOURS = 24
PAGE_SIZE = 20


class KudosError(ValueError):
    """Validation error with a user-friendly message."""


@dataclass
class Page:
    items: List[dict]
    page: int
    has_next: bool


def list_colleagues(current_user_id: int) -> List[dict]:
    rows = get_db().execute(
        "SELECT id, display_name FROM users WHERE id <> ? ORDER BY display_name",
        (current_user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def create_kudos(sender_id: int, recipient_id, message: Optional[str]) -> int:
    db = get_db()

    try:
        recipient_id = int(recipient_id)
    except (TypeError, ValueError):
        raise KudosError("Please choose a colleague.")

    message = (message or "").strip()
    if not message:
        raise KudosError("Your message can't be empty.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise KudosError(f"Messages are limited to {MAX_MESSAGE_LENGTH} characters.")
    if recipient_id == sender_id:
        raise KudosError("You can't give kudos to yourself.")
    if not db.execute("SELECT 1 FROM users WHERE id = ?", (recipient_id,)).fetchone():
        raise KudosError("That colleague doesn't exist.")

    sent_today = db.execute(
        "SELECT COUNT(*) FROM kudos WHERE sender_id = ? "
        "AND created_at >= datetime('now', '-1 day')",
        (sender_id,),
    ).fetchone()[0]
    if sent_today >= DAILY_LIMIT:
        raise KudosError(f"You've reached the limit of {DAILY_LIMIT} kudos per day.")

    duplicate = db.execute(
        "SELECT 1 FROM kudos WHERE sender_id = ? AND recipient_id = ? "
        "AND lower(message) = lower(?) AND created_at >= datetime('now', ?)",
        (sender_id, recipient_id, message, f"-{DUPLICATE_WINDOW_HOURS} hours"),
    ).fetchone()
    if duplicate:
        raise KudosError("You've already sent this exact message to this colleague today.")

    cur = db.execute(
        "INSERT INTO kudos (sender_id, recipient_id, message) VALUES (?, ?, ?)",
        (sender_id, recipient_id, message),
    )
    db.commit()
    return cur.lastrowid


_FEED_SELECT = """
    SELECT k.id, k.message, k.created_at, k.is_visible,
           k.moderated_at, k.moderation_reason,
           s.display_name AS sender, r.display_name AS recipient,
           m.display_name AS moderator
    FROM kudos k
    JOIN users s ON s.id = k.sender_id
    JOIN users r ON r.id = k.recipient_id
    LEFT JOIN users m ON m.id = k.moderated_by
"""


def get_feed(page: int = 1, include_hidden: bool = False) -> Page:
    page = max(1, int(page))
    where = "" if include_hidden else "WHERE k.is_visible = 1"
    rows = get_db().execute(
        f"{_FEED_SELECT} {where} ORDER BY k.created_at DESC, k.id DESC LIMIT ? OFFSET ?",
        (PAGE_SIZE + 1, (page - 1) * PAGE_SIZE),
    ).fetchall()
    items = [dict(r) for r in rows[:PAGE_SIZE]]
    for item in items:
        item["is_visible"] = bool(item["is_visible"])
    return Page(items=items, page=page, has_next=len(rows) > PAGE_SIZE)


def _get_kudos_or_raise(kudos_id: int):
    row = get_db().execute("SELECT * FROM kudos WHERE id = ?", (kudos_id,)).fetchone()
    if row is None:
        raise KudosError("Kudos not found.")
    return row


def _log(action: str, kudos_row, admin_id: int, reason: Optional[str]) -> None:
    get_db().execute(
        "INSERT INTO moderation_log (kudos_id, admin_id, action, reason, message_snapshot) "
        "VALUES (?, ?, ?, ?, ?)",
        (kudos_row["id"], admin_id, action, reason, kudos_row["message"]),
    )


def hide_kudos(kudos_id: int, admin_id: int, reason: Optional[str]) -> None:
    reason = (reason or "").strip()
    if not reason:
        raise KudosError("Please give a reason for hiding this kudos.")
    row = _get_kudos_or_raise(kudos_id)
    db = get_db()
    db.execute(
        "UPDATE kudos SET is_visible = 0, moderated_by = ?, "
        "moderated_at = datetime('now'), moderation_reason = ? WHERE id = ?",
        (admin_id, reason[:500], kudos_id),
    )
    _log("hide", row, admin_id, reason)
    db.commit()


def unhide_kudos(kudos_id: int, admin_id: int) -> None:
    row = _get_kudos_or_raise(kudos_id)
    db = get_db()
    db.execute(
        "UPDATE kudos SET is_visible = 1, moderated_by = ?, "
        "moderated_at = datetime('now'), moderation_reason = NULL WHERE id = ?",
        (admin_id, kudos_id),
    )
    _log("unhide", row, admin_id, None)
    db.commit()


def delete_kudos(kudos_id: int, admin_id: int, reason: Optional[str]) -> None:
    row = _get_kudos_or_raise(kudos_id)
    db = get_db()
    _log("delete", row, admin_id, (reason or "").strip() or None)
    db.execute("DELETE FROM kudos WHERE id = ?", (kudos_id,))
    db.commit()


def get_moderation_log(limit: int = 50) -> List[dict]:
    rows = get_db().execute(
        "SELECT l.*, u.display_name AS admin FROM moderation_log l "
        "JOIN users u ON u.id = l.admin_id ORDER BY l.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]
