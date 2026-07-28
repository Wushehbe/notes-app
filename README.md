# Cloud Notes App

A simple notes application built with Flask, SQLite, and Firebase.  
Users can register, log in, create/edit/delete notes, and each note is synced to a Cloud Firestore database via the Firebase Admin SDK.

## Features

- User registration and login (Flask-Login, hashed passwords).
- Notes CRUD (create, read, update, delete) stored in SQLite.
- Cloud backup of notes in Firebase Cloud Firestore using Firebase Admin SDK.
- Basic HTML templates and CSS for a clean UI.

## Tech Stack

- **Backend**: Flask (Python), Flask-Login, Flask-SQLAlchemy.
- **Database (local)**: SQLite (`app.db`).
- **Cloud services**: Firebase Admin SDK, Cloud Firestore.
- **Frontend**: HTML templates + CSS.

## Project Structure

```text
notes_app/
├─ app.py                # Flask app, routes, Firestore sync
├─ models.py             # SQLAlchemy models (User, Note)
├─ firebase/
│  ├─ firebase_config.py # Firebase Admin initialization (Python)
│  └─ test_firebase_admin.py # Test script for Admin SDK
├─ templates/            # Jinja2 HTML templates
│  ├─ base.html
│  ├─ login.html
│  ├─ register.html
│  ├─ notes.html
│  ├─ new_note.html
│  └─ edit_note.html
├─ static/
│  └─ style.css
├─ requirements.txt      # Python dependencies
└─ .gitignore            # Ignores venv, DB, and secret key
```

> Note: The Firebase service account file `firebase/serviceAccountKey.json` is **not** committed and must be created locally from the Firebase Console.

## Setup and Run Locally

1. Clone the repository:

```bash
git clone https://github.com/Wushehbe/notes-app.git
cd notes-app
```

2. Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Set up Firebase Admin (local only):

   - Create a Firebase project in the Firebase Console.
   - Go to **Project Settings → Service accounts → Firebase Admin SDK**.
   - Generate a new private key and download the JSON file.
   - Save it as `firebase/serviceAccountKey.json` in the project root.

5. Run the app:

```bash
python app.py
```

Open `http://127.0.0.1:5000/` in your browser.

## How Firestore Sync Works

- When a note is created or edited, the app:
  - Writes the note to SQLite.
  - Uses the Firebase Admin SDK to `set`/`update` a document in the `notes` collection in Firestore.
- When a note is deleted, the app:
  - Deletes the document from Firestore (`notes/{id}`).
  - Deletes the row from SQLite.

## Credits

Created by **Iresh (Wushehbe)** as a learning project combining Flask and Firebase.
