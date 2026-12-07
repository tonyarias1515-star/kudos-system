"""HTML pages for regular users."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from . import services
from .auth import login_required

bp = Blueprint("views", __name__)


@bp.get("/")
@login_required
def dashboard():
    page = request.args.get("page", 1, type=int)
    return render_template(
        "dashboard.html",
        colleagues=services.list_colleagues(g.user["id"]),
        feed=services.get_feed(page),
        max_len=services.MAX_MESSAGE_LENGTH,
    )


@bp.post("/kudos")
@login_required
def submit_kudos():
    try:
        services.create_kudos(
            g.user["id"], request.form.get("recipient_id"), request.form.get("message")
        )
        flash("Kudos sent! 🎉", "success")
    except services.KudosError as e:
        flash(str(e), "error")
    return redirect(url_for("views.dashboard"))
