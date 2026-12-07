"""JSON API (same business rules as the HTML pages)."""

from flask import Blueprint, g, request

from . import services
from .auth import admin_required, login_required

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.get("/users")
@login_required
def users():
    return {"users": services.list_colleagues(g.user["id"])}


@bp.get("/kudos")
@login_required
def feed():
    page = services.get_feed(request.args.get("page", 1, type=int))
    return {"items": page.items, "page": page.page, "has_next": page.has_next}


@bp.post("/kudos")
@login_required
def create():
    data = request.get_json(silent=True) or {}
    try:
        kudos_id = services.create_kudos(
            g.user["id"], data.get("recipient_id"), data.get("message")
        )
    except services.KudosError as e:
        return {"error": str(e)}, 400
    return {"id": kudos_id}, 201


@bp.patch("/admin/kudos/<int:kudos_id>")
@admin_required
def moderate(kudos_id: int):
    data = request.get_json(silent=True) or {}
    try:
        if data.get("is_visible") is False:
            services.hide_kudos(kudos_id, g.user["id"], data.get("reason"))
        elif data.get("is_visible") is True:
            services.unhide_kudos(kudos_id, g.user["id"])
        else:
            return {"error": "Send is_visible: true or false."}, 400
    except services.KudosError as e:
        return {"error": str(e)}, 404 if "not found" in str(e) else 400
    return {"id": kudos_id, "is_visible": data["is_visible"]}


@bp.delete("/admin/kudos/<int:kudos_id>")
@admin_required
def delete(kudos_id: int):
    data = request.get_json(silent=True) or {}
    try:
        services.delete_kudos(kudos_id, g.user["id"], data.get("reason"))
    except services.KudosError as e:
        return {"error": str(e)}, 404
    return "", 204
