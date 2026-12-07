"""Admin moderation pages."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from . import services
from .auth import admin_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/kudos")
@admin_required
def moderation():
    page = request.args.get("page", 1, type=int)
    return render_template(
        "admin/moderation.html",
        feed=services.get_feed(page, include_hidden=True),
        log=services.get_moderation_log(),
    )


def _act(action, kudos_id: int, success: str, **kwargs):
    try:
        action(kudos_id, g.user["id"], **kwargs)
        flash(success, "success")
    except services.KudosError as e:
        flash(str(e), "error")
    return redirect(url_for("admin.moderation"))


@bp.post("/kudos/<int:kudos_id>/hide")
@admin_required
def hide(kudos_id: int):
    return _act(services.hide_kudos, kudos_id, "Kudos hidden.", reason=request.form.get("reason"))


@bp.post("/kudos/<int:kudos_id>/unhide")
@admin_required
def unhide(kudos_id: int):
    return _act(services.unhide_kudos, kudos_id, "Kudos restored.")


@bp.post("/kudos/<int:kudos_id>/delete")
@admin_required
def delete(kudos_id: int):
    return _act(services.delete_kudos, kudos_id, "Kudos deleted.", reason=request.form.get("reason"))
