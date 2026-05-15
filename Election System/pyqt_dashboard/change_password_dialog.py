from PyQt5.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QLineEdit, QPushButton, QMessageBox
from database import db
from bcrypt import hashpw, gensalt, checkpw

class ChangePasswordDialog(QDialog):
    def __init__(self, user_id, username, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        self.username = username
        self.setWindowTitle(f"Change Password - {username}")
        self.setMinimumWidth(350)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.old_pw = QLineEdit()
        self.old_pw.setEchoMode(QLineEdit.Password)
        self.new_pw = QLineEdit()
        self.new_pw.setEchoMode(QLineEdit.Password)
        self.confirm_pw = QLineEdit()
        self.confirm_pw.setEchoMode(QLineEdit.Password)
        form.addRow("Old Password:", self.old_pw)
        form.addRow("New Password:", self.new_pw)
        form.addRow("Confirm:", self.confirm_pw)
        btn = QPushButton("Change Password")
        btn.clicked.connect(self.change)
        layout.addLayout(form)
        layout.addWidget(btn)
        self.setLayout(layout)

    def change(self):
        old = self.old_pw.text()
        new = self.new_pw.text()
        confirm = self.confirm_pw.text()
        if new != confirm:
            QMessageBox.warning(self, "Error", "New passwords do not match")
            return
        if len(new) < 4:
            QMessageBox.warning(self, "Error", "Password must be at least 4 characters")
            return
        with db.get_cursor() as cur:
            cur.execute("SELECT password_hash FROM users WHERE id=?", (self.user_id,))
            row = cur.fetchone()
            if not row:
                QMessageBox.warning(self, "Error", "User not found")
                return
            if not checkpw(old.encode('utf-8'), row['password_hash']):
                QMessageBox.warning(self, "Error", "Old password incorrect")
                return
            hashed = hashpw(new.encode('utf-8'), gensalt())
            cur.execute("UPDATE users SET password_hash=? WHERE id=?", (hashed, self.user_id))
        QMessageBox.information(self, "Success", "Password changed")
        self.accept()