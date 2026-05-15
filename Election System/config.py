import os
import base64
from cryptography.fernet import Fernet

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, 'instance')
DB_PATH = os.path.join(INSTANCE_DIR, 'election.db')
KEY_FILE = os.path.join(INSTANCE_DIR, 'fernet.key')

SECRET_KEY = 'your-secret-key-change-in-production'
SESSION_TYPE = 'filesystem'

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'flask_app', 'static', 'photos')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
MAX_CONTENT_LENGTH = 5 * 1024 * 1024

ENABLE_VOTING_MACHINE_WHITELIST = True
VOTING_SESSION_TIMEOUT = 15 * 60

def get_encryption_key():
    if not os.path.exists(KEY_FILE):
        os.makedirs(INSTANCE_DIR, exist_ok=True)
        key = Fernet.generate_key()
        with open(KEY_FILE, 'wb') as f:
            f.write(key)
    else:
        with open(KEY_FILE, 'rb') as f:
            key = f.read()
    return key