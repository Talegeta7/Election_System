import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, render_template, session, request, redirect, url_for
from datetime import datetime, timedelta
from flask_socketio import SocketIO
from config import SECRET_KEY, UPLOAD_FOLDER, MAX_CONTENT_LENGTH
import os
from database import get_current_election, is_voting_accessible

socketio = SocketIO()

def create_app():
    app = Flask(__name__, 
                template_folder='templates',
                static_folder='static')
    app.config['SECRET_KEY'] = SECRET_KEY
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    from .routes.public import public_bp
    from .routes.admin import admin_bp
    from .routes.vote import vote_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(vote_bp, url_prefix='/vote')

    # Session timeout for admin
    @app.before_request
    def check_session_timeout():
        if 'admin_id' in session and request.endpoint and request.endpoint.startswith('admin.'):
            last_active = session.get('last_active')
            now = time.time()
            if last_active:
                # Convert datetime to timestamp if it's a datetime object
                if isinstance(last_active, datetime):
                    last_active = last_active.timestamp()
                if now - last_active > 15 * 60:
                    session.clear()
                    return redirect(url_for('admin.login'))
            session['last_active'] = now
            
    @app.context_processor
    def inject_globals():
        from .translations import get_text
        lang = session.get('lang', 'en')
        return dict(
            _=lambda key: get_text(key, lang),
            current_lang=lang,
            get_current_election=get_current_election,
            is_voting_accessible=is_voting_accessible
        )

    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('base.html', content="<h1>404</h1>"), 404

    socketio.init_app(app, cors_allowed_origins="*")
    return app, socketio