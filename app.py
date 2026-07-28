import firebase_admin
from firebase_admin import credentials, firestore

# Initialize Firebase Admin if not already
cred = credentials.Certificate("firebase/serviceAccountKey.json")
if not firebase_admin._apps:
    firebase_admin.initialize_app(cred)

# Firestore client
db_fs = firestore.client()

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user
)
from werkzeug.security import generate_password_hash, check_password_hash

from models import db, User, Note




app = Flask(__name__)
app.config["SECRET_KEY"] = "secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


with app.app_context():
    db.create_all()


@app.route("/")
def home():
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        existing = User.query.filter_by(email=email).first()
        if existing:
            flash("Email already exists")
            return redirect(url_for("register"))

        user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        flash("Registration successful")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for("notes"))

        flash("Invalid credentials")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


@app.route("/notes")
@login_required
def notes():
    notes = Note.query.filter_by(user_id=current_user.id).order_by(Note.created_at.desc()).all()
    return render_template("notes.html", notes=notes)


@app.route("/notes/new", methods=["GET", "POST"])
@login_required
def new_note():
    if request.method == "POST":
        title = request.form["title"].strip()
        content = request.form["content"].strip()

        note = Note(
            title=title,
            content=content,
            user_id=current_user.id
        )

        db.session.add(note)
        db.session.commit()

        # Save to Firestore
        try:
            db_fs.collection("notes").document(str(note.id)).set({
                "user_id": note.user_id,
                "title": note.title,
                "content": note.content,
                "created_at": note.created_at.isoformat(),
                "updated_at": note.updated_at.isoformat()
                if note.updated_at else None,
            })
            note.synced_to_cloud = True
            db.session.commit()
        except Exception as e:
            # For now, log or ignore; app should still work even if Firestore fails
            print("Firestore sync error:", e)

        flash("Note created (and synced to cloud)")
        return redirect(url_for("notes"))

    return render_template("new_note.html")

@app.route("/notes/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_note(id):
    note = Note.query.get_or_404(id)

    if note.user_id != current_user.id:
        return "Unauthorized", 403

    if request.method == "POST":
        note.title = request.form["title"].strip()
        note.content = request.form["content"].strip()
        db.session.commit()

        # Update Firestore
        try:
            db_fs.collection("notes").document(str(note.id)).update({
                "title": note.title,
                "content": note.content,
                "updated_at": note.updated_at.isoformat()
                if note.updated_at else None,
            })
            note.synced_to_cloud = True
            db.session.commit()
        except Exception as e:
            print("Firestore update error:", e)

        flash("Note updated (and synced to cloud)")
        return redirect(url_for("notes"))

    return render_template("edit_note.html", note=note)

@app.route("/notes/<int:id>/delete", methods=["POST"])
@login_required
def delete_note(id):
    note = Note.query.get_or_404(id)

    if note.user_id != current_user.id:
        return "Unauthorized", 403

    # Delete from Firestore first (optional)
    try:
        db_fs.collection("notes").document(str(note.id)).delete()
    except Exception as e:
        print("Firestore delete error:", e)

    db.session.delete(note)
    db.session.commit()

    flash("Note deleted")
    return redirect(url_for("notes"))

if __name__ == "__main__":
    app.run(debug=True)