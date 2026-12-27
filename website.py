"""Door 1: the website, for people. Run it, then open http://127.0.0.1:5050"""

import secrets
from functools import wraps

from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import store


def load_secret_key():
    """Signs the login cookie. Made once, kept in data/, never committed."""
    path = store.DB_PATH.parent / "secret_key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
        path.chmod(0o600)
    return path.read_text()


app = Flask(__name__)
app.config.update(SECRET_KEY=load_secret_key(), SESSION_COOKIE_SAMESITE="Lax")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def me():
    return {"source": "website", "actor": session["username"]}


@app.context_processor
def page_globals():
    return {"latest_id": store.latest_activity_id()}


# ---------- signing in ----------

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        password = request.form.get("password", "")
        try:
            if len(password) < 8:
                raise store.DeskError("Use at least 8 characters for the password.")
            user = store.create_user(request.form.get("username"), generate_password_hash(password))
        except store.DeskError as error:
            flash(str(error))
        else:
            session["username"] = user["username"]
            return redirect(url_for("employees"))
    return render_template("auth.html", mode="signup")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = store.find_user(request.form.get("username"))
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session["username"] = user["username"]
            return redirect(url_for("employees"))
        flash("That username and password don't match.")
    return render_template("auth.html", mode="login")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- employees and notes ----------

@app.get("/")
@login_required
def employees():
    search = request.args.get("q", "")
    return render_template("employees.html", employees=store.list_employees(search), search=search)


@app.post("/employees")
@login_required
def add_employee():
    form = request.form
    try:
        employee = store.add_employee(form.get("name"), form.get("email"), form.get("role"), **me())
    except store.DeskError as error:
        flash(str(error))
        return redirect(url_for("employees"))
    return redirect(url_for("employee", employee_id=employee["id"]))


@app.get("/employees/<int:employee_id>")
@login_required
def employee(employee_id):
    try:
        return render_template("employee.html", employee=store.get_employee(employee_id))
    except store.DeskError as error:
        flash(str(error))
        return redirect(url_for("employees"))


@app.post("/employees/<int:employee_id>/notes")
@login_required
def add_note(employee_id):
    try:
        store.add_note(employee_id, request.form.get("body"), **me())
    except store.DeskError as error:
        flash(str(error))
    return redirect(url_for("employee", employee_id=employee_id))


@app.post("/notes/<int:note_id>")
@login_required
def set_note_done(note_id):
    try:
        note = store.set_note_done(note_id, request.form.get("done") == "1", **me())
    except store.DeskError as error:
        flash(str(error))
        return redirect(url_for("employees"))
    return redirect(url_for("employee", employee_id=note["employee_id"]))


# ---------- activity: watch the agent work ----------

@app.get("/activity")
@login_required
def activity():
    return render_template("activity.html", activity=store.list_activity())


@app.get("/latest")
@login_required
def latest():
    """Pages poll this, and reload when something changed."""
    return jsonify(id=store.latest_activity_id())


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050)
