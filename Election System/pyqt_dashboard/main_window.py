import sys
import os
import subprocess
import platform
import requests
from PyQt5.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                             QListWidget, QStackedWidget, QApplication, QAction, QMessageBox)
from PyQt5.QtCore import Qt
from .widgets.voters_widget import VotersWidget
from .widgets.candidates_widget import CandidatesWidget
from .widgets.elections_widget import ElectionsWidget
from .widgets.machines_widget import MachinesWidget
from .widgets.admins_widget import AdminsWidget
from .widgets.audit_widget import AuditWidget
from .widgets.stats_widget import StatsWidget
from .widgets.all_voters_widget import AllVotersWidget
from .widgets.web_control_widget import WebControlWidget
from .widgets.permissions_widget import PermissionsWidget
from .widgets.archived_elections_widget import ArchivedElectionsWidget
from .change_password_dialog import ChangePasswordDialog
from .login_dialog import LoginDialog
from database import db

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Super-Admin Dashboard - Election System")
        self.setGeometry(100, 100, 1300, 800)

        style_path = os.path.join(os.path.dirname(__file__), "styles.qss")
        if os.path.exists(style_path):
            with open(style_path, "r") as f:
                self.setStyleSheet(f.read())
        else:
            self.setStyleSheet("""
                QMainWindow { background-color: #f0f4f8; }
                QListWidget { background-color: #ffffff; color: #2c3e50; }
                QListWidget::item:selected { background-color: #f1c40f; color: #2c3e50; }
                QPushButton { background-color: #f1c40f; color: #2c3e50; }
            """)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # Sidebar
        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(200)
        self.sidebar.addItem("✓ Approve Voters")
        self.sidebar.addItem("📷 Candidates")
        self.sidebar.addItem("🗳️ Elections")
        self.sidebar.addItem("🖥️ Voting Machines")
        self.sidebar.addItem("👥 Admin Management")
        self.sidebar.addItem("📜 Audit Log")
        self.sidebar.addItem("📊 Statistics")
        self.sidebar.addItem("📋 All Voters")
        self.sidebar.addItem("🌐 Web Control")
        self.sidebar.addItem("🔐 Permissions")
        self.sidebar.addItem("📜 Archived Elections")
        self.sidebar.currentRowChanged.connect(self.switch_page)

        # Stacked content
        self.content_stack = QStackedWidget()
        self.content_stack.addWidget(VotersWidget())
        self.content_stack.addWidget(CandidatesWidget())
        self.content_stack.addWidget(ElectionsWidget())
        self.content_stack.addWidget(MachinesWidget())
        self.content_stack.addWidget(AdminsWidget())
        self.content_stack.addWidget(AuditWidget())
        self.content_stack.addWidget(StatsWidget())
        self.content_stack.addWidget(AllVotersWidget())
        self.content_stack.addWidget(WebControlWidget())
        self.content_stack.addWidget(PermissionsWidget())
        self.content_stack.addWidget(ArchivedElectionsWidget())

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.content_stack, 1)

        # Menu bar
        menubar = self.menuBar()
        security_menu = menubar.addMenu("🔒 Security")
        change_pw_action = QAction("Change Password", self)
        change_pw_action.triggered.connect(self.change_password)
        security_menu.addAction(change_pw_action)
        logout_action = QAction("Logout", self)
        logout_action.triggered.connect(self.logout)
        security_menu.addAction(logout_action)

        voting_menu = menubar.addMenu("🗳️ Voting")
        local_kiosk_action = QAction("Open Voting Page (Local Kiosk)", self)
        local_kiosk_action.triggered.connect(self.launch_local_kiosk)
        voting_menu.addAction(local_kiosk_action)

        help_menu = menubar.addMenu("❓ Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self.about)
        help_menu.addAction(about_action)

        self.statusBar().showMessage("Ready")

    def switch_page(self, index):
        self.content_stack.setCurrentIndex(index)
        widget = self.content_stack.currentWidget()
        if hasattr(widget, 'refresh'):
            widget.refresh()
        self.statusBar().showMessage(f"Viewing: {self.sidebar.currentItem().text()}", 2000)

    def change_password(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, username FROM users WHERE role='super_admin' LIMIT 1")
            user = cur.fetchone()
            if user:
                dlg = ChangePasswordDialog(user['id'], user['username'], self)
                dlg.exec_()
            else:
                QMessageBox.warning(self, "Error", "Super-admin not found")

    def logout(self):
        reply = QMessageBox.question(self, "Logout", "Are you sure you want to logout?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.close()
            QApplication.quit()

    def about(self):
        QMessageBox.about(self, "About Election System",
                          "<h2>Offline Election System</h2>"
                          "<p>Version 3.0</p>"
                          "<p>Blue-White-Yellow Theme</p>"
                          "<p>Built with PyQt5 and Flask</p>")

    def launch_local_kiosk(self):
        try:
            resp = requests.get("http://127.0.0.1:5000/api/election_status", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                status = data.get('status')
                if status not in ('active', 'not_started'):
                    QMessageBox.warning(self, "Not Allowed", "Voting is not available: no active election or voting has ended.")
                    return
            else:
                QMessageBox.warning(self, "Error", "Could not check election status.")
                return
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to connect to server: {e}")
            return

        url = "http://127.0.0.1:5000/vote/login"
        system = platform.system()
        try:
            if system == "Linux":
                for browser in ["google-chrome", "chromium-browser", "chromium"]:
                    try:
                        subprocess.Popen([browser, "--kiosk", url])
                        return
                    except FileNotFoundError:
                        continue
                subprocess.Popen(["firefox", "--kiosk", url])
            elif system == "Windows":
                subprocess.Popen(["chrome.exe", "--kiosk", url])
            elif system == "Darwin":
                subprocess.Popen(["open", "-a", "Google Chrome", "--args", "--kiosk", url])
            else:
                QMessageBox.warning(self, "Error", "Unsupported operating system")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to launch browser: {e}")

def start_pyqt():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    while True:
        login = LoginDialog()
        if login.exec_() == LoginDialog.Accepted:
            window = MainWindow()
            window.show()
            app.exec_()
        else:
            break
    sys.exit(0)