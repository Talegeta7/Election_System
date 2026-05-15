from PyQt5.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QPushButton, QLabel
from database import verify_admin

class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Super-Admin Login")
        self.setFixedSize(350, 200)
        self.setModal(True)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.username = QLineEdit()
        self.username.setPlaceholderText("superadmin")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("password")
        form.addRow("Username:", self.username)
        form.addRow("Password:", self.password)
        self.login_btn = QPushButton("Login")
        self.login_btn.clicked.connect(self.check_login)
        self.error_label = QLabel()
        self.error_label.setStyleSheet("color: red;")
        self.error_label.hide()
        layout.addLayout(form)
        layout.addWidget(self.login_btn)
        layout.addWidget(self.error_label)
        self.setLayout(layout)

    def check_login(self):
        username = self.username.text().strip()
        password = self.password.text()
        if not username or not password:
            self.error_label.setText("Enter username and password")
            self.error_label.show()
            return
        admin_id = verify_admin(username, password)
        if admin_id:
            self.accept()
        else:
            self.error_label.setText("Invalid credentials")
            self.error_label.show()