import base64
import os
import hashlib
import re
import sqlite3
import csv
import qrcode
import secrets
from io import StringIO, BytesIO
from datetime import datetime, timedelta
from flask import Blueprint, render_template, jsonify, request, redirect, url_for, session, Response, send_file
from werkzeug.utils import secure_filename
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from database import db, get_current_election, get_registration_status, log_audit, is_voting_accessible
from config import UPLOAD_FOLDER, ALLOWED_EXTENSIONS

public_bp = Blueprint('public', __name__)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def validate_phone(phone):
    return re.match(r'^09\d{8}$', phone) is not None

def validate_id_number(id_number):
    return re.match(r'^(R|E|T)/\d{4}/45$', id_number) is not None

@public_bp.route('/')
def landing():
    election = get_current_election()
    return render_template('landing.html', election=election)

@public_bp.route('/api/election_status')
def election_status():
    election = get_current_election()
    now = datetime.utcnow()
    if not election:
        return jsonify({'status': 'no_election', 'message': 'No election set'})
    start = datetime.fromisoformat(election['vote_start'])
    end = datetime.fromisoformat(election['vote_end'])
    if now < start:
        status = 'not_started'
        seconds_remaining = int((start - now).total_seconds())
    elif now > end:
        status = 'ended'
        seconds_remaining = 0
    else:
        status = 'active'
        seconds_remaining = int((end - now).total_seconds())
    return jsonify({
        'status': status,
        'start': election['vote_start'],
        'end': election['vote_end'],
        'seconds_remaining': seconds_remaining,
        'title': election['title']
    })

@public_bp.route('/register', methods=['GET', 'POST'])
def register():
    # Get the active election
    election = get_current_election()
    if not election:
        return render_template('register_closed.html', reason="No active election. Registration is closed.")
    # Check registration period for the active election
    now = datetime.utcnow()
    reg_start = datetime.fromisoformat(election['reg_start']) if election.get('reg_start') else None
    reg_end = datetime.fromisoformat(election['reg_end']) if election.get('reg_end') else None
    if reg_start and now < reg_start:
        return render_template('register_closed.html', reason=f"Registration starts on {reg_start}.")
    if reg_end and now > reg_end:
        return render_template('register_closed.html', reason="Registration period has ended.")
    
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
            return render_template('register.html', errors=errors, form_data=request.form)
        filename = secure_filename(f"voter_{hashlib.md5(id_number.encode()).hexdigest()[:10]}.jpg")
        photo_path = os.path.join('photos', filename)
        full_path = os.path.join(UPLOAD_FOLDER, filename)
        photo.save(full_path)
        with db.get_cursor() as cur:
            try:
                cur.execute('''
                    INSERT INTO users (role, full_name, id_number, phone, photo_path, registered_election_id, approval_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', ('voter', full_name, id_number, phone, photo_path, election['id'], 'pending_admin'))
                voter_id = cur.lastrowid
                log_audit('voter_registered', details=f"Voter {full_name} ({id_number}) registered for election {election['id']}")
                session['application_id'] = voter_id
                return redirect(url_for('public.register_status'))
            except sqlite3.IntegrityError:
                errors.append("ID number already registered")
                return render_template('register.html', errors=errors, form_data=request.form)
    return render_template('register.html')

@public_bp.route('/register/status')
def register_status():
    app_id = request.args.get('app_id') or session.get('application_id')
    if not app_id:
        return render_template('register_status.html', error="No application ID")
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT id, full_name, id_number, approval_status, verification_code
            FROM users WHERE id = ? AND role = 'voter'
        ''', (app_id,))
        voter = cur.fetchone()
    if not voter:
        return render_template('register_status.html', error="Invalid application ID")
    voter = dict(voter)
    
    # Decrypt the verification code if approved
    if voter['approval_status'] == 'approved' and voter['verification_code']:
        from database import decrypt_code
        voter['verification_code'] = decrypt_code(voter['verification_code'])
    
    qr_base64 = None
    if voter['approval_status'] == 'approved' and voter['verification_code']:
        qr_data = f"Voter:{voter['id']}|Code:{voter['verification_code']}|Name:{voter['full_name']}"
        qr = qrcode.make(qr_data)
        buffered = BytesIO()
        qr.save(buffered, format="PNG")
        qr_base64 = base64.b64encode(buffered.getvalue()).decode()
    return render_template('register_status.html', voter=voter, qr_base64=qr_base64)

@public_bp.route('/live')
def live_results():
    return render_template('live_results.html')

@public_bp.route('/api/results')
def api_results():
    election = get_current_election()
    if not election:
        return jsonify({'status': 'no_election'})

    now = datetime.utcnow()
    vote_start = datetime.fromisoformat(election['vote_start'])
    vote_end = datetime.fromisoformat(election['vote_end'])

    if now < vote_start:
        status = 'not_started'
    elif now > vote_end:
        status = 'ended'
    else:
        status = 'active'

    with db.get_cursor() as cur:
        # Count approved voters (eligible to vote)
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
        total_reg = cur.fetchone()['total']
        
        # Count distinct voters who have cast at least one vote
        cur.execute("SELECT COUNT(DISTINCT voter_id) as total FROM votes WHERE election_id=?", (election['id'],))
        total_voted_distinct = cur.fetchone()['total']
        
        # For percentage display, use distinct voters
        turnout = round((total_voted_distinct / total_reg * 100), 1) if total_reg > 0 else 0
        
        # Get per-candidate vote counts
        cur.execute('''
            SELECT c.id, c.name, c.photo_path, COUNT(v.id) as votes
            FROM candidates c
            LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id = ?
            WHERE c.election_id = ?
            GROUP BY c.id
        ''', (election['id'], election['id']))
        rows = cur.fetchall()

    candidates = []
    for row in rows:
        votes = row['votes']
        percent = (votes / total_voted_distinct * 100) if total_voted_distinct > 0 else 0
        candidates.append({
            'id': row['id'],
            'name': row['name'],
            'photo': row['photo_path'],
            'votes': votes,
            'percentage': round(percent, 1)
        })

    # Sort candidates by votes descending
    candidates.sort(key=lambda x: x['votes'], reverse=True)

    # Determine if election has ended (either by date or all voters voted)
    is_ended = (status == 'ended') or (turnout >= 100 and total_reg > 0)

    winner = candidates[0] if candidates and total_voted_distinct > 0 else None

    return jsonify({
        'status': status,
        'vote_start': election['vote_start'],
        'vote_end': election['vote_end'],
        'title': election['title'],
        'candidates': candidates,
        'total_registered': total_reg,
        'total_voted': total_voted_distinct,
        'turnout_percent': turnout,
        'election_active': election['is_active'],
        'is_ended': is_ended,
        'winner': winner
    })
    
@public_bp.route('/lang/<lang>')
def set_lang(lang):
    if lang in ['en', 'am']:
        session['lang'] = lang
    return redirect(request.referrer or url_for('public.landing'))

@public_bp.route('/export_voters_csv')
def export_voters_csv():
    with db.get_cursor() as cur:
        cur.execute("SELECT full_name, id_number, phone, approval_status FROM users WHERE role='voter'")
        rows = cur.fetchall()
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Full Name', 'ID Number', 'Phone', 'Status'])
    for r in rows:
        cw.writerow([r['full_name'], r['id_number'], r['phone'], r['approval_status']])
    output = si.getvalue()
    return Response(output, mimetype='text/csv', headers={'Content-Disposition': 'attachment;filename=voters.csv'})

@public_bp.route('/export_results_pdf')
def export_results_pdf():
    election = get_current_election()
    if not election:
        return "No active election", 404
    with db.get_cursor() as cur:
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
        total_reg = cur.fetchone()['total']
        cur.execute("SELECT COUNT(*) as total FROM votes WHERE election_id=?", (election['id'],))
        total_voted = cur.fetchone()['total']
        cur.execute('''
            SELECT c.name, COUNT(v.id) as votes
            FROM candidates c
            LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id=?
            GROUP BY c.id
        ''', (election['id'],))
        results = cur.fetchall()
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)
    p.setTitle(f"Election Results - {election['title']}")
    p.drawString(100, 750, f"Election Results: {election['title']}")
    p.drawString(100, 730, f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}")
    p.drawString(100, 710, f"Registered voters: {total_reg}  |  Votes cast: {total_voted}  |  Turnout: {round(total_voted/total_reg*100,1) if total_reg>0 else 0}%")
    y = 680
    for r in results:
        p.drawString(100, y, f"{r['name']}: {r['votes']} votes")
        y -= 20
    p.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name='election_results.pdf', mimetype='application/pdf')

@public_bp.route('/export_results_csv')
def export_results_csv():
    election = get_current_election()
    if not election:
        return "No active election", 404
    with db.get_cursor() as cur:
        cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
        total_reg = cur.fetchone()['total']
        cur.execute("SELECT COUNT(*) as total FROM votes WHERE election_id=?", (election['id'],))
        total_voted = cur.fetchone()['total']
        cur.execute('''
            SELECT c.name, COUNT(v.id) as votes
            FROM candidates c
            LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id=?
            GROUP BY c.id
        ''', (election['id'],))
        results = cur.fetchall()
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Candidate', 'Votes', 'Percentage'])
    for r in results:
        percent = (r['votes'] / total_voted * 100) if total_voted > 0 else 0
        cw.writerow([r['name'], r['votes'], f"{percent:.1f}%"])
    output = si.getvalue()
    return Response(output, mimetype='text/csv', headers={'Content-Disposition': 'attachment;filename=election_results.csv'})

@public_bp.route('/print_card/<int:voter_id>')
def print_card(voter_id):
    from database import decrypt_code
    with db.get_cursor() as cur:
        cur.execute('''
            SELECT full_name, id_number, phone, verification_code, photo_path
            FROM users WHERE id = ? AND role = 'voter'
        ''', (voter_id,))
        voter = cur.fetchone()
        if not voter or not voter['verification_code']:
            return "Not found", 404
        code = decrypt_code(voter['verification_code'])
        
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
    