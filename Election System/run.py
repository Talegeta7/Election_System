import threading
from flask_app import create_app
from pyqt_dashboard.main_window import start_pyqt

def run_flask():
    app, socketio = create_app()
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    start_pyqt()