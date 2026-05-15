from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QHeaderView, QMessageBox, QHBoxLayout,
                             QLineEdit, QDialog, QFormLayout, QDialogButtonBox,
                             QMenu, QAction, QInputDialog)
from database import db, log_audit
from bcrypt import hashpw, gensalt

class AddAdminDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add New Admin")
        self.setMinimumWidth(350)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.username = QLineEdit()
        self.username.setPlaceholderText("admin_username")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("••••••••")
        self.full_name = QLineEdit()
        self.full_name.setPlaceholderText("Full Name")
        form.addRow("Username:", self.username)
        form.addRow("Password:", self.password)
        form.addRow("Full Name:", self.full_name)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_data(self):
        return (self.username.text().strip(),
                self.password.text(),
                self.full_name.text().strip())

class AdminsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton("+ Add New Admin")
        self.add_btn.clicked.connect(self.add_admin)
        self.refresh_btn = QPushButton("Refresh List")
        self.refresh_btn.clicked.connect(self.refresh)
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.refresh_btn)
        btn_layout.addStretch()
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["ID", "Username", "Full Name", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addLayout(btn_layout)
        layout.addWidget(self.table)
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, username, full_name, approval_status FROM users WHERE role='admin'")
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 1, QTableWidgetItem(row['username']))
            self.table.setItem(r, 2, QTableWidgetItem(row['full_name']))
            status_text = "Active" if row['approval_status'] == 'approved' else "Disabled"
            self.table.setItem(r, 3, QTableWidgetItem(status_text))
            # Actions dropdown
            btn = QPushButton("Actions")
            menu = QMenu()
            edit_action = QAction("Edit", self)
            edit_action.triggered.connect(lambda ch, uid=row['id'], uname=row['username'], fname=row['full_name']: self.edit_admin(uid, uname, fname))
            toggle_action = QAction("Enable/Disable", self)
            toggle_action.triggered.connect(lambda ch, uid=row['id'], cur=row['approval_status']: self.toggle_admin_status(uid, cur))
            delete_action = QAction("Delete", self)
            delete_action.triggered.connect(lambda ch, uid=row['id']: self.delete_admin(uid))
            menu.addAction(edit_action)
            menu.addAction(toggle_action)
            menu.addAction(delete_action)
            btn.setMenu(menu)
            self.table.setCellWidget(r, 4, btn)

    def add_admin(self):
        dialog = AddAdminDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            username, password, full_name = dialog.get_data()
            if not username or not password or not full_name:
                QMessageBox.warning(self, "Error", "All fields required")
                return
            hashed = hashpw(password.encode('utf-8'), gensalt())
            with db.get_cursor() as cur:
                try:
                    cur.execute('''
                        INSERT INTO users (role, username, password_hash, full_name, approval_status)
                        VALUES (?, ?, ?, ?, ?)
                    ''', ('admin', username, hashed, full_name, 'approved'))
                    log_audit('admin_created', details=f"Admin {username} added")
                    QMessageBox.information(self, "Success", f"Admin '{username}' added")
                    self.refresh()
                except Exception as e:
                    QMessageBox.warning(self, "Error", f"Username exists: {str(e)}")

    def edit_admin(self, admin_id, old_username, old_fullname):
        new_username, ok1 = QInputDialog.getText(self, "Edit Admin", "New username:", text=old_username)
        new_fullname, ok2 = QInputDialog.getText(self, "Edit Admin", "New full name:", text=old_fullname)
        if ok1 and ok2 and new_username and new_fullname:
            with db.get_cursor() as cur:
                cur.execute("UPDATE users SET username=?, full_name=? WHERE id=?", (new_username, new_fullname, admin_id))
                log_audit('admin_edited', details=f"Admin {admin_id} updated")
            self.refresh()

    def toggle_admin_status(self, admin_id, current_status):
        new_status = 'rejected' if current_status == 'approved' else 'approved'
        with db.get_cursor() as cur:
            cur.execute("UPDATE users SET approval_status=? WHERE id=?", (new_status, admin_id))
            log_audit('admin_status_toggled', details=f"Admin {admin_id} status -> {new_status}")
        QMessageBox.information(self, "Info", f"Admin status: {'Enabled' if new_status == 'approved' else 'Disabled'}")
        self.refresh()

    def delete_admin(self, admin_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT COUNT(*) as cnt FROM users WHERE assigned_admin_id = ?", (admin_id,))
            count = cur.fetchone()['cnt']
            if count > 0:
                reply = QMessageBox.question(self, "Warning",
                                             f"This admin is assigned to {count} voter(s). Unassign them and delete?",
                                             QMessageBox.Yes | QMessageBox.No)
                if reply == QMessageBox.Yes:
                    cur.execute("UPDATE users SET assigned_admin_id = NULL WHERE assigned_admin_id = ?", (admin_id,))
                else:
                    return
            cur.execute("DELETE FROM audit_log WHERE user_id = ?", (admin_id,))
            reply = QMessageBox.question(self, "Confirm Delete", "Delete this admin?",
                                         QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                cur.execute("DELETE FROM users WHERE id=? AND role='admin'", (admin_id,))
                log_audit('admin_deleted', details=f"Deleted admin {admin_id}")
        self.refresh()