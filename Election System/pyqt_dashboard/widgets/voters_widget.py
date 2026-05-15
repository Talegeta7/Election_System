from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QHeaderView, QMessageBox, QLabel, QDialog)
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog
from PyQt5.QtGui import QTextDocument, QPixmap
from PyQt5.QtCore import Qt, QTimer
from database import db, generate_verification_code, encrypt_code, decrypt_code, log_audit
from config import UPLOAD_FOLDER
import os

class VotersWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Photo", "Full Name", "ID Number", "Phone", "Actions"])
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(2, 180)
        self.table.setColumnWidth(5, 330)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(70)
        self.refresh_btn = QPushButton("Refresh List")
        self.refresh_btn.clicked.connect(self.load_voters)
        layout.addWidget(self.table)
        layout.addWidget(self.refresh_btn)
        self.setLayout(layout)
        self.load_voters()
        self.timer = QTimer()
        self.timer.timeout.connect(self.load_voters)
        self.timer.start(20000)  # 20 seconds

    def load_voters(self):
        with db.get_cursor() as cur:
            cur.execute('''
                SELECT id, full_name, id_number, phone, photo_path
                FROM users
                WHERE role='voter' AND approval_status='pending_superadmin'
            ''')
            voters = cur.fetchall()
        self.table.setRowCount(len(voters))
        for row, v in enumerate(voters):
            # ID
            id_item = QTableWidgetItem(str(v['id']))
            id_item.setTextAlignment(Qt.AlignVCenter)
            self.table.setItem(row, 0, id_item)
            # Photo
            photo_label = QLabel()
            photo_label.setAlignment(Qt.AlignCenter)
            photo_label.setFixedSize(60, 60)
            photo_path = v['photo_path']
            if photo_path:
                full_path = os.path.join(UPLOAD_FOLDER, os.path.basename(photo_path))
                if os.path.exists(full_path):
                    pixmap = QPixmap(full_path)
                    scaled = pixmap.scaled(60, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    photo_label.setPixmap(scaled)
                else:
                    photo_label.setText("📷")
            else:
                photo_label.setText("📷")
            photo_label.setStyleSheet("border: 1px solid #f1c40f; border-radius: 4px;")
            photo_label.mousePressEvent = lambda event, vid=v['id']: self.show_large_photo(vid)
            self.table.setCellWidget(row, 1, photo_label)
            # Full Name
            name_item = QTableWidgetItem(v['full_name'])
            name_item.setTextAlignment(Qt.AlignVCenter)
            self.table.setItem(row, 2, name_item)
            # ID Number
            idnum_item = QTableWidgetItem(v['id_number'])
            idnum_item.setTextAlignment(Qt.AlignVCenter)
            self.table.setItem(row, 3, idnum_item)
            # Phone
            phone_item = QTableWidgetItem(v['phone'])
            phone_item.setTextAlignment(Qt.AlignVCenter)
            self.table.setItem(row, 4, phone_item)
            # Buttons
            btn_widget = QWidget()
            btn_layout = QHBoxLayout()
            btn_layout.setContentsMargins(2, 2, 2, 2)
            btn_layout.setSpacing(5)
            approve_btn = QPushButton("Approve")
            approve_btn.setFixedWidth(100)
            approve_btn.clicked.connect(lambda checked, vv=v: self.approve(vv))
            print_btn = QPushButton("Print Card")
            print_btn.setFixedWidth(100)
            print_btn.clicked.connect(lambda checked, vv=v: self.print_card(vv))
            reject_btn = QPushButton("Reject")
            reject_btn.setFixedWidth(100)
            reject_btn.clicked.connect(lambda checked, vv=v: self.reject(vv))
            btn_layout.addWidget(approve_btn)
            btn_layout.addWidget(print_btn)
            btn_layout.addWidget(reject_btn)
            btn_widget.setLayout(btn_layout)
            self.table.setCellWidget(row, 5, btn_widget)

    def show_large_photo(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT photo_path FROM users WHERE id=?", (voter_id,))
            row = cur.fetchone()
            if not row or not row['photo_path']:
                QMessageBox.warning(self, "No Photo", "This voter has no photo.")
                return
            full_path = os.path.join(UPLOAD_FOLDER, os.path.basename(row['photo_path']))
            if not os.path.exists(full_path):
                QMessageBox.warning(self, "Error", "Photo file not found.")
                return
        dlg = QDialog(self)
        dlg.setWindowTitle("Voter Photo")
        layout = QVBoxLayout()
        pixmap = QPixmap(full_path)
        scaled = pixmap.scaled(400, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        label = QLabel()
        label.setPixmap(scaled)
        layout.addWidget(label)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(close_btn)
        dlg.setLayout(layout)
        dlg.exec_()

    def approve(self, voter):
        plain_code = generate_verification_code()
        encrypted_code = encrypt_code(plain_code)
        # Get super-admin ID (assuming first super_admin)
        with db.get_cursor() as cur:
            cur.execute("SELECT id FROM users WHERE role='super_admin' LIMIT 1")
            super_admin = cur.fetchone()
            super_admin_id = super_admin['id'] if super_admin else 1
            cur.execute('''
                UPDATE users SET approval_status='approved', verification_code=?,
                approved_by=?, approved_at=CURRENT_TIMESTAMP
                WHERE id=?
            ''', (encrypted_code, super_admin_id, voter['id']))
            log_audit('super_admin_approved', user_id=super_admin_id, details=f"Voter {voter['full_name']} got code {plain_code}")
        QMessageBox.information(self, "Success", f"Voter {voter['full_name']} approved.")
        self.load_voters()

    def print_card(self, voter):
        with db.get_cursor() as cur:
            cur.execute("SELECT verification_code FROM users WHERE id=?", (voter['id'],))
            row = cur.fetchone()
            if row and row['verification_code']:
                code = decrypt_code(row['verification_code'])
            else:
                code = "No code generated"
        html = f"""
        <html>
        <body style="font-family: Arial; padding: 20px;">
            <h2 style="color: #001f3f;">Voter Card</h2>
            <p><strong>Name:</strong> {voter['full_name']}</p>
            <p><strong>ID Number:</strong> {voter['id_number']}</p>
            <p><strong>Phone:</strong> {voter['phone']}</p>
            <p><strong>Voting Code:</strong> <span style="font-size:24px; font-weight:bold;">{code}</span></p>
            <hr>
            <p>Use this code on a whitelisted computer to vote.</p>
        </body>
        </html>
        """
        printer = QPrinter(QPrinter.HighResolution)
        dialog = QPrintDialog(printer)
        if dialog.exec_() == QPrintDialog.Accepted:
            doc = QTextDocument()
            doc.setHtml(html)
            doc.print_(printer)

    def reject(self, voter):
        reply = QMessageBox.question(self, "Confirm Reject", f"Reject voter {voter['full_name']}?\nThis action cannot be undone.",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with db.get_cursor() as cur:
                cur.execute("UPDATE users SET approval_status='rejected' WHERE id=?", (voter['id'],))
                log_audit('super_admin_rejected', details=f"Rejected voter {voter['full_name']} (ID: {voter['id']})")
            QMessageBox.information(self, "Success", f"Voter {voter['full_name']} rejected.")
            self.load_voters()