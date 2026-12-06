"""Проверка учетных данных, права доступа и защита изменяющих запросов."""

import hmac
import re
import secrets
from functools import wraps

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .constants import ROLE_LEVEL, ROLES
from .db import now

auth = Blueprint("auth", __name__)


def get_db():
    return current_app.extensions["eduquality_db"]


def validate_password(password):
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ValueError("Пароль должен содержать от 10 до 128 символов")
    if not any(char.isdigit() for char in password) or not any(char.isalpha() for char in password):
        raise ValueError("В пароле должны присутствовать буквы и цифры")


def create_account(db, username, display_name, password, role):
    username = username.strip().lower()
    display_name = display_name.strip()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
        raise ValueError("Логин: от 3 до 32 латинских букв, цифр или знаков . _ -")
    if not 2 <= len(display_name) <= 100:
        raise ValueError("Имя пользователя должно содержать от 2 до 100 символов")
    if role not in ROLES:
        raise ValueError("Некорректная роль")
    validate_password(password)
    if db.scalar("SELECT COUNT(*) FROM users WHERE username=?", (username,)):
        raise ValueError("Учетная запись с таким логином уже существует")
    return db.execute(
        "INSERT INTO users(username, display_name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
        (username, display_name, generate_password_hash(password), role, now()),
    )


def initialize_accounts(db, config):
    if db.scalar("SELECT COUNT(*) FROM users"):
        return
    if config["DEMO_MODE"]:
        # Демонстрационные записи создаются только в учебном режиме.
        accounts = [
            ("viewer", "Наблюдатель", "ViewerDemo2026!", "viewer"),
            ("analyst", "Аналитик", "AnalystDemo2026!", "analyst"),
            ("admin", "Администратор", "AdminDemo2026!", "admin"),
        ]
    else:
        if not config["ADMIN_PASSWORD"]:
            raise RuntimeError("Для рабочего режима задайте EDUQUALITY_ADMIN_PASSWORD")
        accounts = [("admin", "Администратор", config["ADMIN_PASSWORD"], "admin")]
    for account in accounts:
        create_account(db, *account)


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def load_user_and_protect():
    user_id = session.get("user_id")
    g.user = None
    if isinstance(user_id, int):
        g.user = get_db().one(
            "SELECT id, username, display_name, role, active FROM users WHERE id=? AND active=1",
            (user_id,),
        )
        if not g.user:
            session.clear()

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        provided = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        stored = session.get("csrf_token", "")
        if not stored or not hmac.compare_digest(stored, provided):
            abort(400, description="Срок действия формы истек. Откройте ее повторно.")


def requires(role="viewer"):
    def decorator(function):
        @wraps(function)
        def guarded(*args, **kwargs):
            if not g.user:
                return redirect(url_for("auth.login", next=request.path))
            if ROLE_LEVEL[g.user["role"]] < ROLE_LEVEL[role]:
                abort(403, description="Недостаточно прав для этой операции")
            return function(*args, **kwargs)
        return guarded
    return decorator


def allowed(role):
    return bool(g.user and ROLE_LEVEL[g.user["role"]] >= ROLE_LEVEL[role])


@auth.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("monitoring.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()[:32]
        password = request.form.get("password", "")[:128]
        user = get_db().one("SELECT * FROM users WHERE username=? AND active=1", (username,))
        # Не раскрываем, существует ли введенный логин.
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Неверный логин или пароль", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            csrf_token()
            get_db().audit(user["id"], "Вход в систему")
            target = request.args.get("next", "")
            if target.startswith("/") and not target.startswith("//") and "\\" not in target:
                return redirect(target)
            return redirect(url_for("monitoring.dashboard"))
    return render_template("login.html", demo=current_app.config["DEMO_MODE"])


@auth.post("/logout")
@requires()
def logout():
    get_db().audit(g.user["id"], "Выход из системы")
    session.clear()
    return redirect(url_for("auth.login"))


@auth.route("/profile", methods=["GET", "POST"])
@requires()
def profile():
    if request.method == "POST":
        old = request.form.get("old_password", "")
        password = request.form.get("new_password", "")
        confirmation = request.form.get("confirmation", "")
        record = get_db().one("SELECT * FROM users WHERE id=?", (g.user["id"],))
        try:
            if not check_password_hash(record["password_hash"], old[:128]):
                raise ValueError("Текущий пароль введен неверно")
            validate_password(password)
            if password != confirmation:
                raise ValueError("Новые пароли не совпадают")
            get_db().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), record["id"]))
            get_db().audit(record["id"], "Изменение пароля")
            flash("Пароль изменен", "success")
            return redirect(url_for("auth.profile"))
        except ValueError as exc:
            flash(str(exc), "error")
    return render_template("profile.html")
