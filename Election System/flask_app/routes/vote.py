import uuid
import qrcode
from io import BytesIO
import base64
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify
from database import db, get_current_election, log_audit, decrypt_code, is_election_ended
from config import VOTING_SESSION_TIMEOUT, ENABLE_VOTING_MACHINE_WHITELIST

vote_bp = Blueprint('vote', __name__)

rate_limit_store = {}

def is_machine_whitelisted(ip):
    if not ENABLE_VOTING_MACHINE_WHITELIST:
        return True
    election = get_current_election()
    if election and election.get('access_type') == 'open':
        return True
    with db.get_cursor() as cur:
        cur.execute("SELECT id FROM voting_machines WHERE identifier = ?", (ip,))
        return cur.fetchone() is not None

@vote_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        ip = request.remote_addr
        now = datetime.utcnow()
        if ip in rate_limit_store:
            attempts, first_attempt = rate_limit_store[ip]
            if now - first_attempt < timedelta(minutes=1) and attempts >= 5:
                return render_template('vote_login.html', error="Too many attempts. Try again later.")
            if now - first_attempt > timedelta(minutes=1):
                rate_limit_store[ip] = (1, now)
            else:
                rate_limit_store[ip] = (attempts + 1, first_attempt)
        else:
            rate_limit_store[ip] = (1, now)

        code = request.form.get('code')
        id_number = request.form.get('id_number')
        with db.get_cursor() as cur:
            cur.execute('''
                SELECT id, full_name, id_number, approval_status, code_used, verification_code, max_votes
                FROM users WHERE id_number = ? AND role = 'voter'
            ''', (id_number,))
            voter = cur.fetchone()
        if not voter:
            return render_template('vote_login.html', error="Invalid code or ID number")
        voter = dict(voter)
        if voter['approval_status'] != 'approved':
            return render_template('vote_login.html', error="Your account is not approved yet")
        if voter['code_used']:
            return render_template('vote_login.html', error="You have already voted")
        stored_code = decrypt_code(voter['verification_code']) if voter['verification_code'] else ''
        if stored_code != code:
            return render_template('vote_login.html', error="Invalid code or ID number")
        election = get_current_election()
        if not election:
            return render_template('vote_login.html', error="No active election")
        now = datetime.utcnow()
        start = datetime.fromisoformat(election['vote_start'])
        end = datetime.fromisoformat(election['vote_end'])
        if now < start:
            return render_template('vote_login.html', error=f"Voting starts at {start}")
        if now > end:
            return render_template('vote_login.html', error="Voting has ended")
        if not is_machine_whitelisted(request.remote_addr):
            return render_template('vote_login.html', error="This computer is not authorized for voting")
        session_token = str(uuid.uuid4())
        expires = datetime.utcnow() + timedelta(seconds=VOTING_SESSION_TIMEOUT)
        with db.get_cursor() as cur:
            cur.execute('INSERT INTO voting_sessions (session_token, voter_id, expires_at) VALUES (?, ?, ?)',
                        (session_token, voter['id'], expires))
        session['voting_token'] = session_token
        session['voter_id'] = voter['id']
        session['max_votes'] = voter['max_votes']
        return redirect(url_for('vote.vote_page'))
    
    # --- GET request ---
    # Check if the election has ended (by date or all voters voted)
    if is_election_ended():
        return render_template('vote_ended.html')
    return render_template('vote_login.html')

@vote_bp.route('/')
def vote_page():
    if 'voting_token' not in session:
        return redirect(url_for('vote.login'))
    with db.get_cursor() as cur:
        cur.execute('SELECT expires_at FROM voting_sessions WHERE session_token = ?', (session['voting_token'],))
        sess = cur.fetchone()
        if not sess or datetime.utcnow() > datetime.fromisoformat(sess['expires_at']):
            session.pop('voting_token', None)
            return redirect(url_for('vote.login'))
        election = get_current_election()
        if not election:
            return redirect(url_for('vote.login'))
        cur.execute("SELECT id, name, photo_path FROM candidates WHERE election_id = ?", (election['id'],))
        candidates = [dict(row) for row in cur.fetchall()]
    return render_template('vote.html', candidates=candidates, max_votes=session.get('max_votes', 1))

@vote_bp.route('/cast', methods=['POST'])
def cast_vote():
    if 'voting_token' not in session:
        return jsonify({'error': 'No active session'}), 401
    candidate_ids = request.form.getlist('candidate_id')
    if not candidate_ids:
        return jsonify({'error': 'No candidate selected'}), 400
    voter_id = session['voter_id']
    session_token = session['voting_token']
    max_votes = session.get('max_votes', 1)
    election = get_current_election()
    if not election:
        return jsonify({'error': 'No active election'}), 400
    with db.get_cursor() as cur:
        if len(candidate_ids) > max_votes:
            return jsonify({'error': f'You can only select up to {max_votes} candidates'}), 400
        cur.execute("SELECT id FROM votes WHERE voter_id = ? AND election_id = ? LIMIT 1", (voter_id, election['id']))
        if cur.fetchone():
            return jsonify({'error': 'Already voted'}), 400
        for cand_id in candidate_ids:
            cur.execute('''
                INSERT INTO votes (voter_id, candidate_id, election_id, voting_session_token)
                VALUES (?, ?, ?, ?)
            ''', (voter_id, cand_id, election['id'], session_token))
        cur.execute("UPDATE users SET code_used = 1 WHERE id = ?", (voter_id,))
        cur.execute("DELETE FROM voting_sessions WHERE session_token = ?", (session_token,))
        log_audit('vote_cast', user_id=voter_id, details=f"Voted for candidates: {candidate_ids}")
        session['last_vote'] = {
            'voter_id': voter_id,
            'candidates': candidate_ids,
            'timestamp': datetime.utcnow().isoformat()
        }
        session.pop('voting_token', None)
    return redirect(url_for('vote.thank_you'))

@vote_bp.route('/thankyou')
def thank_you():
    vote_info = session.get('last_vote', {})
    if not vote_info:
        return redirect(url_for('vote.login'))
    
    # Get voter details
    with db.get_cursor() as cur:
        cur.execute("SELECT full_name, id_number FROM users WHERE id = ?", (vote_info['voter_id'],))
        voter = cur.fetchone()
        if not voter:
            return redirect(url_for('vote.login'))
    
    # Get candidate names
    candidate_names = []
    for cand_id in vote_info['candidates']:
        with db.get_cursor() as cur:
            cur.execute("SELECT name FROM candidates WHERE id = ?", (cand_id,))
            row = cur.fetchone()
            if row:
                candidate_names.append(row['name'])
    
    # Generate QR code
    receipt_data = f"Voter:{vote_info['voter_id']}|Candidates:{','.join(vote_info['candidates'])}|Time:{vote_info['timestamp']}"
    qr = qrcode.make(receipt_data)
    buffered = BytesIO()
    qr.save(buffered, format="PNG")
    qr_base64 = base64.b64encode(buffered.getvalue()).decode()
    
    # Load election logo (if exists)
    import os
    logo_base64 = None
    logo_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'flask_app', 'static', 'images', 'logo.jpg')
    if os.path.exists(logo_path):
        with open(logo_path, 'rb') as f:
            logo_base64 = base64.b64encode(f.read()).decode()
    
    # Get election access type
    election = get_current_election()
    access_type = election['access_type'] if election else 'restricted'
    
    # Clear the vote info from session so it cannot be reused
    session.pop('last_vote', None)
    
    return render_template('thankyou.html', 
                           voter=voter,
                           candidates=', '.join(candidate_names),
                           qr_code=qr_base64,
                           logo_base64=logo_base64,
                           access_type=access_type)
    
@vote_bp.route('/keepalive', methods=['POST'])
def keepalive():
    if 'voting_token' in session:
        with db.get_cursor() as cur:
            cur.execute('''
                UPDATE voting_sessions SET expires_at = datetime('now', '+15 minutes')
                WHERE session_token = ?
            ''', (session['voting_token'],))
    return '', 200