"""Личный кабинет, обратная связь и административные операции."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .auth import allowed, create_account, get_db, requires
from .constants import ROLES
from .db import now
from .web_helpers import integer, services

support = Blueprint("support", __name__)


@support.route("/feedback", methods=["GET", "POST"])
@requires()
def feedback():
    db = get_db()
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()
        if not 3 <= len(subject) <= 120 or not 10 <= len(message) <= 3000:
            raise ValueError("Укажите тему (3–120 символов) и сообщение (10–3000 символов)")
        db.execute("INSERT INTO feedback(user_id, subject, message, created_at) VALUES (?, ?, ?, ?)",
                   (g.user["id"], subject, message, now()))
        db.audit(g.user["id"], "Отправка обращения", subject)
        flash("Обращение принято", "success")
        return redirect(url_for("support.feedback"))
    rows = db.query("SELECT * FROM feedback WHERE user_id=? ORDER BY created_at DESC", (g.user["id"],))
    return render_template("feedback.html", messages=rows)


@support.get("/workspace")
@requires()
def workspace():
    s = services()
    owner = g.user["id"]
    runs = [row for row in s["models"].runs() if row["owner_id"] == owner]
    datasets = [row for row in s["datasets"].list() if row["owner_id"] == owner]
    return render_template("workspace.html", runs=runs, datasets=datasets,
                           forecasts=s["forecast"].history(owner))


@support.get("/admin")
@requires("admin")
def admin():
    db = get_db()
    users = db.query("SELECT id, username, display_name, role, active, created_at FROM users ORDER BY id")
    messages = db.query("SELECT f.*, u.username FROM feedback f LEFT JOIN users u ON u.id=f.user_id ORDER BY f.created_at DESC LIMIT 100")
    audit = db.query("SELECT a.*, u.username FROM audit_log a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100")
    return render_template("admin.html", users=users, roles=ROLES, messages=messages, audit=audit,
                           integrity=db.integrity(), counts=services()["repo"].summary_counts())


@support.post("/admin/users")
@requires("admin")
def admin_create_user():
    db = get_db()
    username = request.form.get("username", "")
    create_account(db, username, request.form.get("display_name", ""),
                   request.form.get("password", ""), request.form.get("role", "viewer"))
    db.audit(g.user["id"], "Создание учетной записи", username)
    flash("Учетная запись создана", "success")
    return redirect(url_for("support.admin"))


@support.post("/admin/users/<int:user_id>/toggle")
@requires("admin")
def admin_toggle_user(user_id):
    if user_id == g.user["id"]:
        raise ValueError("Нельзя отключить свою учетную запись")
    db = get_db()
    with db.write() as connection:
        user = connection.execute("SELECT id, username, role, active FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise ValueError("Учетная запись не найдена")
        if user["role"] == "admin" and user["active"]:
            administrators = connection.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]
            if administrators <= 1:
                raise ValueError("Должна остаться хотя бы одна активная учетная запись администратора")
        connection.execute("UPDATE users SET active=? WHERE id=?", (1 - user["active"], user_id))
    db.audit(g.user["id"], "Изменение состояния учетной записи", user["username"])
    flash("Состояние учетной записи изменено", "success")
    return redirect(url_for("support.admin"))


@support.post("/admin/feedback/<int:message_id>/reply")
@requires("admin")
def admin_reply(message_id):
    db = get_db()
    reply = request.form.get("reply", "").strip()
    if not 3 <= len(reply) <= 3000:
        raise ValueError("Ответ должен содержать от 3 до 3000 символов")
    record = db.one("SELECT id FROM feedback WHERE id=?", (message_id,))
    if not record:
        raise ValueError("Обращение не найдено")
    db.execute("UPDATE feedback SET reply=?, status='closed', updated_at=? WHERE id=?", (reply, now(), message_id))
    db.audit(g.user["id"], "Ответ на обращение", str(message_id))
    flash("Ответ сохранен", "success")
    return redirect(url_for("support.admin"))
