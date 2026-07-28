import firebase_admin
from firebase_admin import credentials

cred = credentials.Certificate("firebase/serviceAccountKey.json")
if not firebase_admin._apps:
    firebase_admin.initialize_app(cred)

print("Firebase Admin initialized:", bool(firebase_admin._apps))