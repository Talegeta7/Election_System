from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from database import db, verify_admin, get_current_election, log_audit, has_permission, encrypt_code, decrypt_code, generate_verification_code
from werkzeug.utils import secure_filename
import os
import hashlib
import sqlite3
from config import UPLOAD_FOLDER
from flask_app.routes.public import allowed_file, validate_id_number, validate_phone
from bcrypt import hashpw, gensalt, checkpw

admin_bp = Blueprint('admin', __name__)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Please login first', 'warning')
            return redirect(url_for('admin.login'))
        return f(*args, **kwargs)
    return decorated

@admin_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        admin_id = verify_admin(username, password)
        if admin_id:
            session['admin_id'] = admin_id
            session['admin_username'] = username
            flash('Logged in successfully', 'success')
            log_audit('admin_login', user_id=admin_id, details=f"Admin {username} logged in")
            return redirect(url_for('admin.dashboard'))
        else:
            flash('Invalid credentials', 'error')
    return render_template('admin_login.html')

@admin_bp.route('/logout')
def logout():
    session.clear()
    flash('Logged out', 'info')
    return redirect(url_for('public.landing'))

@admin_bp.route('/dashboard')
@login_required
def dashboard():
    with db.get_cursor() as cur:
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
        total_voters = cur.fetchone()['total']
        election = get_current_election()
        votes_cast = 0
        if election:
            cur.execute("SELECT COUNT(*) as total FROM votes WHERE election_id=?", (election['id'],))
            votes_cast = cur.fetchone()['total']
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='pending_admin'")
        pending_admin = cur.fetchone()['total']
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='pending_superadmin'")
        pending_super = cur.fetchone()['total']
        cur.execute('''
            SELECT id, full_name, id_number, phone, photo_path
            FROM users WHERE role='voter' AND approval_status='pending_admin'
        ''')
        pending_voters = [dict(row) for row in cur.fetchall()]
        cur.execute('''
            SELECT id, full_name, id_number, phone, photo_path
            FROM users WHERE role='voter' AND approval_status='pending_superadmin'
        ''')
        pending_super_voters = [dict(row) for row in cur.fetchall()]

    admin_id = session['admin_id']
    has_final_perm = has_permission(admin_id, 'final_approval')
    has_cand_perm = has_permission(admin_id, 'manage_candidates')
    has_register_perm = has_permission(admin_id, 'register_voters')
    has_print_perm = has_permission(admin_id, 'print_cards')

    return render_template('admin_dashboard.html',
                           total_voters=total_voters,
                           votes_cast=votes_cast,
                           pending_admin=pending_admin,
                           pending_super=pending_super,
                           pending_voters=pending_voters,
                           pending_super_voters=pending_super_voters,
                           has_final_perm=has_final_perm,
                           has_cand_perm=has_cand_perm,
                           has_register_perm=has_register_perm,
                           has_print_perm=has_print_perm)

@admin_bp.route('/approve/<int:voter_id>', methods=['POST'])
@login_required
def approve_voter(voter_id):
    with db.get_cursor() as cur:
        cur.execute('''
            UPDATE users SET approval_status='pending_superadmin',
            approved_by=?, approved_at=CURRENT_TIMESTAMP
            WHERE id=? AND approval_status='pending_admin'
        ''', (session['admin_id'], voter_id))
        if cur.rowcount:
            log_audit('admin_approved_voter', user_id=session['admin_id'], details=f"Voter {voter_id} moved to pending_superadmin")
            flash('Voter approved (pending super-admin)', 'success')
        else:
            flash('Voter not found or already approved', 'error')
    return redirect(url_for('admin.dashboard'))

@admin_bp.route('/reject/<int:voter_id>', methods=['POST'])
@login_required
def reject_voter(voter_id):
    with db.get_cursor() as cur:
        cur.execute('''
            UPDATE users SET approval_status = 'rejected'
            WHERE id = ? AND approval_status = 'pending_admin'
        ''', (voter_id,))
        if cur.rowcount:
            log_audit('admin_rejected_voter', user_id=session['admin_id'], details=f"Rejected voter {voter_id}")
            flash('Voter rejected.', 'warning')
        else:
            flash('Voter not found or already processed.', 'error')
    return redirect(url_for('admin.dashboard'))

@admin_bp.route('/final_approve/<int:voter_id>', methods=['POST'])
@login_required
def final_approve(voter_id):
    admin_id = session['admin_id']
    if not has_permission(admin_id, 'final_approval'):
        flash("You don't have permission for final approval.", 'error')
        return redirect(url_for('admin.dashboard'))
    code = generate_verification_code()
    encrypted = encrypt_code(code)
    with db.get_cursor() as cur:
        cur.execute('''
            UPDATE users SET approval_status='approved', verification_code=?,
            approved_by=?, approved_at=CURRENT_TIMESTAMP
            WHERE id=? AND approval_status='pending_superadmin'
        ''', (encrypted, admin_id, voter_id))
        if cur.rowcount:
            log_audit('admin_final_approval', user_id=admin_id, details=f"Final approved voter {voter_id} with code {code}")
            flash('Voter approved.', 'success')
        else:
            flash('Voter not found or already approved', 'error')
    return redirect(url_for('admin.dashboard'))

@admin_bp.route('/register_voter', methods=['GET', 'POST'])
@login_required
def admin_register_voter():
    if not has_permission(session['admin_id'], 'register_voters'):
        flash("You don't have permission to register voters.", 'error')
        return redirect(url_for('admin.dashboard'))
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        id_number = request.form.get('id_number')
        phone = request.form.get('phone')
        photo = request.files.get('photo')
        errors = []
        if not full_name:
            errors.append("Full name required")
        if not validate_id_number(id_number):
            errors.append("ID number must be format: R/xxxx/45, E/xxxx/45, or T/xxxx/45")
        if not validate_phone(phone):
            errors.append("Phone must be Ethiopian format: 09xxxxxxxx")
        if not photo or not allowed_file(photo.filename):
            errors.append("Valid photo (JPG/PNG) required")
        if photo.content_length > 5 * 1024 * 1024:
            errors.append("Photo size must be less than 5 MB.")
        if errors:
            return render_template('admin_register_voter.html', errors=errors)
        filename = secure_filename(f"voter_{hashlib.md5(id_number.encode()).hexdigest()[:10]}.jpg")
        photo_path = os.path.join('photos', filename)
        full_path = os.path.join(UPLOAD_FOLDER, filename)
        photo.save(full_path)
        with db.get_cursor() as cur:
            try:
                cur.execute('''
                    INSERT INTO users (role, full_name, id_number, phone, photo_path, approval_status)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', ('voter', full_name, id_number, phone, photo_path, 'pending_superadmin'))
                log_audit('admin_registered_voter', user_id=session['admin_id'], details=f"Registered {full_name}")
                flash("Voter registered. Waiting for super‑admin final approval.", 'success')
            except sqlite3.IntegrityError:
                flash("ID number already registered.", 'error')
        return redirect(url_for('admin.dashboard'))
    return render_template('admin_register_voter.html')

@admin_bp.route('/print_voter_card/<int:voter_id>')
@login_required
def print_voter_card(voter_id):
    if not has_permission(session['admin_id'], 'print_cards'):
        flash("No permission to print cards.", 'error')
        return redirect(url_for('admin.dashboard'))
    
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT full_name, id_number, phone, verification_code, photo_path
            FROM users WHERE id = ? AND role = 'voter'
        ''', (voter_id,))
        voter = cur.fetchone()
        if not voter or not voter['verification_code']:
            flash("Voter not found or no code generated.", 'error')
            return redirect(url_for('admin.dashboard'))
        try:
            code = decrypt_code(voter['verification_code'])
        except Exception:
            flash("Could not decrypt code.", 'error')
            return redirect(url_for('admin.dashboard'))
        
        # Get photo as base64
        photo_base64 = None
        if voter['photo_path']:
            photo_full = os.path.join(UPLOAD_FOLDER, os.path.basename(voter['photo_path']))
            if os.path.exists(photo_full):
                import base64
                with open(photo_full, 'rb') as f:
                    photo_base64 = base64.b64encode(f.read()).decode()
        
        # Generate QR code
        import qrcode
        from io import BytesIO
        import base64
        qr_data = f"{code}\n{voter['full_name']}"
        qr = qrcode.make(qr_data)
        buffered = BytesIO()
        qr.save(buffered, format="PNG")
        qr_base64 = base64.b64encode(buffered.getvalue()).decode()
    
    return render_template('voter_card_template.html',
                           name=voter['full_name'],
                           id_number=voter['id_number'],
                           phone=voter['phone'],
                           code=code,
                           photo=f"data:image/jpeg;base64,{photo_base64}" if photo_base64 else None,
                           qr_code=f"data:image/png;base64,{qr_base64}")
    
@admin_bp.route('/voters')
@login_required
def voters():
    status = request.args.get('status', 'all')
    search = request.args.get('search', '')
    with db.get_cursor() as cur:
        query = """
            SELECT id, full_name, id_number, phone, approval_status, verification_code
            FROM users WHERE role='voter'
        """
        params = []
        if status != 'all':
            query += " AND approval_status = ?"
            params.append(status)
        if search:
            query += " AND (full_name LIKE ? OR id_number LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%"])
        query += " ORDER BY id DESC"
        cur.execute(query, params)
        voters = [dict(row) for row in cur.fetchall()]
    has_print_perm = has_permission(session['admin_id'], 'print_cards')
    return render_template('admin_voters.html', voters=voters, selected_status=status, search=search, has_print_perm=has_print_perm)

@admin_bp.route('/candidates')
@login_required
def candidates_list():
    if not has_permission(session['admin_id'], 'manage_candidates'):
        flash("No permission to manage candidates", 'error')
        return redirect(url_for('admin.dashboard'))
    election = get_current_election()
    if not election:
        flash("No active election", 'warning')
        candidates = []
    else:
        with db.get_cursor() as cur:
            cur.execute("SELECT id, name, photo_path FROM candidates WHERE election_id = ?", (election['id'],))
            candidates = [dict(row) for row in cur.fetchall()]
    return render_template('admin_candidates.html', candidates=candidates)

@admin_bp.route('/candidates/add', methods=['POST'])
@login_required
def add_candidate():
    if not has_permission(session['admin_id'], 'manage_candidates'):
        return "Forbidden", 403
    name = request.form.get('name')
    photo = request.files.get('photo')
    if not name or not photo:
        flash("Name and photo required", 'error')
        return redirect(url_for('admin.candidates_list'))
    election = get_current_election()
    if not election:
        flash("No active election to add candidates to", 'error')
        return redirect(url_for('admin.candidates_list'))
    # ... save photo ...
    with db.get_cursor() as cur:
        cur.execute("INSERT INTO candidates (name, photo_path, election_id) VALUES (?, ?, ?)",
                    (name, photo_path, election['id']))
        log_audit('candidate_added', user_id=session['admin_id'], details=f"Added candidate {name} for election {election['id']}")
    flash("Candidate added", 'success')
    return redirect(url_for('admin.candidates_list'))

@admin_bp.route('/candidates/delete/<int:cand_id>', methods=['POST'])
@login_required
def delete_candidate(cand_id):
    if not has_permission(session['admin_id'], 'manage_candidates'):
        return "Forbidden", 403
    with db.get_cursor() as cur:
        cur.execute("DELETE FROM candidates WHERE id=?", (cand_id,))
        log_audit('candidate_deleted', user_id=session['admin_id'], details=f"Deleted candidate {cand_id}")
    flash("Candidate deleted", 'success')
    return redirect(url_for('admin.candidates_list'))

@admin_bp.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        current = request.form.get('current_password')
        new = request.form.get('new_password')
        confirm = request.form.get('confirm_password')
        
        if new != confirm:
            flash("New passwords do not match.", 'error')
            return redirect(url_for('admin.change_password'))
        
        if len(new) < 4:
            flash("Password must be at least 4 characters.", 'error')
            return redirect(url_for('admin.change_password'))
        
        with db.get_cursor() as cur:
            cur.execute("SELECT password_hash FROM users WHERE id = ?", (session['admin_id'],))
            user = cur.fetchone()
            if not user or not checkpw(current.encode('utf-8'), user['password_hash']):
                flash("Current password is incorrect.", 'error')
                return redirect(url_for('admin.change_password'))
            
            new_hashed = hashpw(new.encode('utf-8'), gensalt())
            cur.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hashed, session['admin_id']))
            log_audit('admin_password_changed', user_id=session['admin_id'], details="Admin changed password")
        
        flash("Password changed successfully. Please login again.", 'success')
        session.clear()
        return redirect(url_for('admin.login'))
    
    return render_template('admin_change_password.html')