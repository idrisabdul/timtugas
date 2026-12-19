import os
import secrets
from datetime import date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, abort, flash
from dotenv import load_dotenv
from models import db, User, GroupRoom, Task

load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-me")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///timtugas.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapper

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form["name"].strip()
            email = request.form["email"].strip().lower()
            password = request.form["password"]
            if User.query.filter_by(email=email).first():
                flash("Email sudah terdaftar.", "warning")
                return redirect(url_for("register"))
            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            session["user_id"] = user.id
            flash("Registrasi berhasil! Silakan buat atau gabung kelompok.", "success")
            return redirect(url_for("dashboard"))
        return render_template("login.html", mode="register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form["email"].strip().lower()
            password = request.form["password"]
            user = User.query.filter_by(email=email).first()
            if not user or not user.check_password(password):
                flash("Email atau kata sandi tidak valid.", "danger")
                return redirect(url_for("login"))
            session["user_id"] = user.id
            return redirect(url_for("dashboard"))
        return render_template("login.html", mode="login")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/", methods=["GET"])
    @app.route("/dashboard", methods=["GET"])
    @login_required
    def dashboard():
        user = db.session.get(User, session["user_id"])
        group = db.session.get(GroupRoom, user.group_id) if user.group_id else None
        tasks = Task.query.filter_by(group_id=group.id).all() if group else []
        total = len(tasks)
        done = sum(1 for t in tasks if t.status == "Selesai")
        in_progress = sum(1 for t in tasks if t.status == "Proses")
        todo = sum(1 for t in tasks if t.status == "Belum")
        progress = round((done / total) * 100) if total else 0

        member_stats = {}
        for t in tasks:
            entry = member_stats.setdefault(t.assignee_name, {"total": 0, "done": 0})
            entry["total"] += 1
            if t.status == "Selesai":
                entry["done"] += 1

        return render_template(
            "dashboard.html",
            user=user,
            group=group,
            tasks=tasks,
            progress=progress,
            done=done,
            in_progress=in_progress,
            todo=todo,
            total=total,
            member_stats=member_stats,
        )

    @app.route("/groups/create", methods=["POST"])
    @login_required
    def create_group():
        user = db.session.get(User, session["user_id"])
        name = request.form["name"].strip()
        if not name:
            flash("Nama kelompok wajib diisi.", "warning")
            return redirect(url_for("dashboard"))
        code = secrets.token_hex(3).upper()
        group = GroupRoom(name=name, invite_code=code)
        db.session.add(group)
        db.session.flush()
        user.group_id = group.id
        db.session.commit()
        flash(f"Kelompok '{name}' berhasil dibuat. Kode undangan: {code}", "success")
        return redirect(url_for("dashboard"))

    @app.route("/groups/join", methods=["POST"])
    @login_required
    def join_group():
        user = db.session.get(User, session["user_id"])
        code = request.form["invite_code"].strip().upper()
        group = GroupRoom.query.filter_by(invite_code=code).first()
        if not group:
            flash("Kode undangan tidak ditemukan.", "danger")
            return redirect(url_for("dashboard"))
        user.group_id = group.id
        db.session.commit()
        flash(f"Berhasil bergabung ke kelompok '{group.name}'.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/tasks", methods=["GET", "POST"])
    @login_required
    def tasks_view():
        user = db.session.get(User, session["user_id"])
        if not user.group_id:
            flash("Silakan buat atau gabung kelompok terlebih dahulu.", "warning")
            return redirect(url_for("dashboard"))
        group = db.session.get(GroupRoom, user.group_id)
        if request.method == "POST":
            due_str = request.form["due_date"]
            task = Task(
                group_id=user.group_id,
                title=request.form["title"].strip(),
                assignee_name=request.form["assignee_name"].strip(),
                due_date=date.fromisoformat(due_str),
                status=request.form.get("status", "Belum"),
            )
            db.session.add(task)
            db.session.commit()
            flash("Tugas berhasil ditambahkan.", "success")
            return redirect(url_for("tasks_view"))
        tasks = Task.query.filter_by(group_id=user.group_id).order_by(Task.due_date.asc()).all()
        return render_template("tasks.html", user=user, group=group, tasks=tasks)

    @app.route("/tasks/<int:task_id>/status", methods=["POST"])
    @login_required
    def update_task_status(task_id):
        user = db.session.get(User, session["user_id"])
        task = db.get_or_404(Task, task_id)
        if task.group_id != user.group_id:
            abort(403)
        task.status = request.form["status"]
        db.session.commit()
        flash("Status tugas diperbarui.", "success")
        return redirect(url_for("tasks_view"))

    @app.route("/tasks/<int:task_id>/delete", methods=["POST"])
    @login_required
    def delete_task(task_id):
        user = db.session.get(User, session["user_id"])
        task = db.get_or_404(Task, task_id)
        if task.group_id != user.group_id:
            abort(403)
        db.session.delete(task)
        db.session.commit()
        flash("Tugas dihapus.", "info")
        return redirect(url_for("tasks_view"))

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
