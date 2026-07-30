import os
import sys
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

import firebase_admin
from firebase_admin import credentials

import webbrowser
import threading


# =========================
# Helper: resource path for PyInstaller
# =========================
def get_resource_path(relative_path):
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# =========================
# Flask app configuration
# =========================
app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-to-a-random-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///notes.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


# =========================
# Firebase initialization
# =========================
# Make sure firebase/serviceAccountKey.json exists and is included via --add-data
import firebase_admin
from firebase_admin import credentials, firestore

cred_path = get_resource_path("firebase/serviceAccountKey.json")
cred = credentials.Certificate(cred_path)

if not firebase_admin._apps:
    firebase_admin.initialize_app(cred)

firestore_client = firestore.client()
NOTES_COLLECTION = firestore_client.collection("notes")


# =========================
# Database models
# =========================
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    notes = db.relationship("Note", backref="owner", lazy=True)


class Note(db.Model):
    __tablename__ = "notes"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    synced_to_cloud = db.Column(db.Boolean, default=False)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# =========================
# Routes: Authentication
# =========================
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return redirect(url_for("register"))

        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
            return redirect(url_for("register"))

        user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password)
        )
        db.session.add(user)
        db.session.commit()

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password_hash, password):
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        login_user(user)
        flash("Logged in successfully.", "success")
        return redirect(url_for("notes_list"))

    return render_template("login.html")

# =========================
# Routes: Notes
# =========================
@app.route("/notes")
@login_required
def notes_list():
    user_notes = Note.query.filter_by(user_id=current_user.id).order_by(Note.created_at.desc()).all()
    return render_template("notes.html", notes=user_notes)


@app.route("/notes/new", methods=["GET", "POST"])
@login_required
def new_note():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        if not title or not content:
            flash("Title and content are required.", "error")
            return redirect(url_for("new_note"))

        note = Note(title=title, content=content, user_id=current_user.id)
        db.session.add(note)
        db.session.commit()

        # Sync to Firestore
        try:
            doc_ref = NOTES_COLLECTION.document()
            doc_ref.set({
                "user_id": current_user.id,
                "title": title,
                "content": content,
                "created_at": note.created_at.isoformat(),
                "updated_at": note.updated_at.isoformat(),
            })
            note.synced_to_cloud = True
            db.session.commit()
            flash("Note created and synced to cloud.", "success")
        except Exception:
            flash("Note created, but cloud sync failed.", "warning")

        return redirect(url_for("notes_list"))

    return render_template("new_note.html")


@app.route("/notes/<int:note_id>/edit", methods=["GET", "POST"])
@login_required
def edit_note(note_id):
    note = Note.query.filter_by(id=note_id, user_id=current_user.id).first_or_404()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        if not title or not content:
            flash("Title and content are required.", "error")
            return redirect(url_for("edit_note", note_id=note_id))

        note.title = title
        note.content = content
        # updated_at will auto-update via onupdate
        db.session.commit()

        # Sync to Firestore
        try:
            # Find doc by querying user_id + id or store note_id in Firestore
            # Simple approach: query by user_id and title (or store note_id in Firestore)
            # For simplicity, we assume you add note_id to Firestore when creating.
            # Here we just update a document with matching user_id and title.
            docs = NOTES_COLLECTION.where("user_id", "==", current_user.id)\
                                   .where("title", "==", title).limit(1).stream()
            for doc in docs:
                NOTES_COLLECTION.document(doc.id).update({
                    "content": content,
                    "updated_at": note.updated_at.isoformat(),
                })
                break

            note.synced_to_cloud = True
            db.session.commit()
            flash("Note updated and synced to cloud.", "success")
        except Exception:
            flash("Note updated, but cloud sync failed.", "warning")

        return redirect(url_for("notes_list"))

    return render_template("edit_note.html", note=note)


@app.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    note = Note.query.filter_by(id=note_id, user_id=current_user.id).first_or_404()

    # Delete from Firestore (best if you stored note_id in Firestore)
    try:
        docs = NOTES_COLLECTION.where("user_id", "==", current_user.id)\
                               .where("title", "==", note.title).limit(1).stream()
        for doc in docs:
            NOTES_COLLECTION.document(doc.id).delete()
            break
    except Exception:
        pass

    db.session.delete(note)
    db.session.commit()

    flash("Note deleted.", "info")
    return redirect(url_for("notes_list"))


# ... other routes ...

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("notes_list"))
    return redirect(url_for("login"))


# =========================
# Run app + auto-open browser
# =========================
def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    # Optional: open browser automatically
     # Create DB tables if they don't exist
    with app.app_context():
        db.create_all()

    # Optional: open browser automatically
    threading.Thread(target=open_browser).start()
    app.run(debug=False)