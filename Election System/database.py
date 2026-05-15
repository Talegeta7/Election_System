import sys
import os
import sqlite3
import secrets
import string
import hashlib
import threading
from contextlib import contextmanager
from datetime import datetime
from config import DB_PATH
from bcrypt import hashpw, gensalt, checkpw
from config import get_encryption_key
from cryptography.fernet import Fernet

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

_fernet = Fernet(get_encryption_key())

def encrypt_code(code: str) -> str:
    return _fernet.encrypt(code.encode()).decode()

def decrypt_code(encrypted: str) -> str:
    try:
        return _fernet.decrypt(encrypted.encode()).decode()
    except:
        return encrypted

_thread_local = threading.local()

class Database:
    def get_connection(self):
        if not hasattr(_thread_local, 'connection') or _thread_local.connection is None:
            conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._init_db(conn)
            _thread_local.connection = conn
        return _thread_local.connection

    def _init_db(self, conn):
        cursor = conn.cursor()

        # Settings table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT CHECK(role IN ('super_admin', 'admin', 'voter')),
                username TEXT UNIQUE,
                password_hash TEXT,
                full_name TEXT NOT NULL,
                id_number TEXT UNIQUE,
                phone TEXT,
                photo_path TEXT,
                registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                registration_deadline TIMESTAMP,
                approval_status TEXT DEFAULT 'pending_admin',
                verification_code TEXT UNIQUE,
                code_used BOOLEAN DEFAULT 0,
                registered_election_id INTEGER REFERENCES elections(id),
                proxy_for INTEGER DEFAULT NULL,
                assigned_admin_id INTEGER DEFAULT NULL,
                max_votes INTEGER DEFAULT 1,
                approved_by INTEGER DEFAULT NULL,
                approved_at TIMESTAMP DEFAULT NULL,
                updated_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (proxy_for) REFERENCES users(id),
                FOREIGN KEY (assigned_admin_id) REFERENCES users(id)
            )
        ''')

        # Candidates table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                photo_path TEXT NOT NULL,
                election_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (election_id) REFERENCES elections(id)
            )
        ''')

        # Elections table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS elections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                vote_start TIMESTAMP NOT NULL,
                vote_end TIMESTAMP NOT NULL,
                reg_start TIMESTAMP,
                reg_end TIMESTAMP,
                is_active BOOLEAN DEFAULT 0,
                access_type TEXT DEFAULT 'restricted',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Votes table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS votes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                voter_id INTEGER NOT NULL,
                candidate_id INTEGER NOT NULL,
                election_id INTEGER NOT NULL,
                voting_session_token TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (voter_id) REFERENCES users(id),
                FOREIGN KEY (candidate_id) REFERENCES candidates(id),
                FOREIGN KEY (election_id) REFERENCES elections(id),
                UNIQUE(voter_id, election_id, candidate_id)
            )
        ''')

        # Voting sessions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS voting_sessions (
                session_token TEXT PRIMARY KEY,
                voter_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP NOT NULL,
                FOREIGN KEY (voter_id) REFERENCES users(id)
            )
        ''')

        # Voting machines whitelist
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS voting_machines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_name TEXT NOT NULL,
                identifier TEXT UNIQUE NOT NULL,
                enabled INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Audit log
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                user_id INTEGER,
                details TEXT,
                prev_hash TEXT,
                hash TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')

        # Admin permissions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER NOT NULL,
                permission TEXT NOT NULL,
                granted BOOLEAN DEFAULT 0,
                granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (admin_id) REFERENCES users(id),
                UNIQUE(admin_id, permission)
            )
        ''')

        # Insert default super-admin
        cursor.execute("SELECT id FROM users WHERE role='super_admin' LIMIT 1")
        if not cursor.fetchone():
            hashed = hashpw('super123'.encode('utf-8'), gensalt())
            cursor.execute('''
                INSERT INTO users (role, username, password_hash, full_name, approval_status, max_votes)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', ('super_admin', 'superadmin', hashed, 'System Super Admin', 'approved', 1))

        conn.commit()

    @contextmanager
    def get_cursor(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

db = Database()

# ------------------- Helper Functions -------------------
def generate_verification_code():
    while True:
        code = ''.join(secrets.choice(string.digits) for _ in range(6))
        with db.get_cursor() as cur:
            cur.execute("SELECT id FROM users WHERE verification_code = ?", (code,))
            if not cur.fetchone():
                return code

def get_current_election():
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT id, title, vote_start, vote_end, reg_start, reg_end, is_active, access_type
            FROM elections WHERE is_active = 1 LIMIT 1
        ''')
        row = cur.fetchone()
        return dict(row) if row else None

def is_election_active():
    election = get_current_election()
    if not election:
        return False
    now = datetime.utcnow()
    start = datetime.fromisoformat(election['vote_start'])
    end = datetime.fromisoformat(election['vote_end'])
    return start <= now <= end

def get_registration_status():
    election = get_current_election()
    if not election:
        return False, "Registration is not yet started. Please wait for the election to be created."
    now = datetime.utcnow()
    vote_start = datetime.fromisoformat(election['vote_start'])
    if now < vote_start:
        return True, None
    else:
        return False, "Voting has already started or ended. Registration is closed."

def is_voting_accessible():
    election = get_current_election()
    if not election:
        return False
    if election.get('access_type') != 'open':
        return False
    now = datetime.utcnow()
    vote_start = datetime.fromisoformat(election['vote_start'])
    vote_end = datetime.fromisoformat(election['vote_end'])
    return vote_start <= now <= vote_end

def verify_admin(username, password):
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT id, password_hash FROM users
            WHERE username = ? AND role IN ('admin', 'super_admin')
        ''', (username,))
        user = cur.fetchone()
        if user and checkpw(password.encode('utf-8'), user['password_hash']):
            return user['id']
    return None

def get_admin_by_id(admin_id):
    with db.get_cursor() as cur:
        cur.execute('SELECT id, username, role FROM users WHERE id = ?', (admin_id,))
        return cur.fetchone()

def log_audit(action, user_id=None, details=None):
    with db.get_cursor() as cur:
        # Get last hash
        cur.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
        last = cur.fetchone()
        prev_hash = last['hash'] if last else "0"*64
        # Encrypt details if it's a vote_cast action
        if action == 'vote_cast' and details:
            details = encrypt_code(details)   # reuse the voter code encryption
        data = f"{action}|{user_id}|{details}|{prev_hash}|{datetime.utcnow()}"
        new_hash = hashlib.sha256(data.encode()).hexdigest()
        cur.execute('''
            INSERT INTO audit_log (action, user_id, details, prev_hash, hash)
            VALUES (?, ?, ?, ?, ?)
        ''', (action, user_id, details, prev_hash, new_hash))

def has_permission(admin_id, permission):
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT granted FROM admin_permissions
            WHERE admin_id = ? AND permission = ?
        ''', (admin_id, permission))
        row = cur.fetchone()
        return row is not None and row['granted'] == 1

def set_permission(admin_id, permission, granted):
    with db.get_cursor() as cur:
        cur.execute('''
            INSERT OR REPLACE INTO admin_permissions (admin_id, permission, granted)
            VALUES (?, ?, ?)
        ''', (admin_id, permission, granted))
        
def is_election_ended():
    """Return True if the active election has ended (by date or all voters voted)."""
    election = get_current_election()
    if not election:
        return True  # no active election, treat as ended
    now = datetime.utcnow()
    vote_end = datetime.fromisoformat(election['vote_end'])
    if now > vote_end:
        return True
    # Check if all approved voters have voted
    with db.get_cursor() as cur:
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
        total_approved = cur.fetchone()['total']
        if total_approved == 0:
            return False
        cur.execute("SELECT COUNT(DISTINCT voter_id) as total FROM votes WHERE election_id=?", (election['id'],))
        distinct_voters = cur.fetchone()['total']
        return distinct_voters >= total_approved