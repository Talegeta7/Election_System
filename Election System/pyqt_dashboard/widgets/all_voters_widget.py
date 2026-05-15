from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QHeaderView, QComboBox, QLineEdit, QLabel,
                             QMessageBox, QDialog, QFormLayout, QDialogButtonBox, QSpinBox,
                             QMenu, QAction, QCheckBox, QAbstractItemView, QFileDialog)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap, QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog
from database import db, generate_verification_code, encrypt_code, decrypt_code, log_audit, get_current_election
from config import UPLOAD_FOLDER
import os
import qrcode
from io import BytesIO
import base64
import re

# ----------------------------------------------------------------------
# Dialogs for single actions
# ----------------------------------------------------------------------
class EditVoterDialog(QDialog):
    def __init__(self, voter_data, parent=None):
        super().__init__(parent)
        self.voter_id = voter_data['id']
        self.setWindowTitle(f"Edit Voter - {voter_data['full_name']}")
        self.setMinimumWidth(350)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.full_name = QLineEdit(voter_data['full_name'])
        self.id_number = QLineEdit(voter_data['id_number'])
        self.phone = QLineEdit(voter_data['phone'])
        form.addRow("Full Name:", self.full_name)
        form.addRow("ID Number:", self.id_number)
        form.addRow("Phone:", self.phone)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_data(self):
        return {
            'full_name': self.full_name.text().strip(),
            'id_number': self.id_number.text().strip(),
            'phone': self.phone.text().strip()
        }

class AssignAdminDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Assign Admin to Selected Voters")
        self.setMinimumWidth(300)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.admin_combo = QComboBox()
        self.admin_combo.addItem("Unassigned", None)
        with db.get_cursor() as cur:
            cur.execute("SELECT id, username FROM users WHERE role='admin'")
            admins = cur.fetchall()
            for a in admins:
                self.admin_combo.addItem(a['username'], a['id'])
        form.addRow("Assign to Admin:", self.admin_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_selected_admin(self):
        return self.admin_combo.currentData()

class SetMaxVotesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Set Max Votes for Selected Voters")
        self.setMinimumWidth(250)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.spin = QSpinBox()
        self.spin.setRange(1, 10)
        self.spin.setValue(1)
        form.addRow("Maximum votes allowed:", self.spin)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_max_votes(self):
        return self.spin.value()

class ChangeStatusBatchDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Change Status for Selected Voters")
        self.setMinimumWidth(250)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.status_combo = QComboBox()
        self.status_combo.addItems(["pending_admin", "pending_superadmin", "approved", "rejected"])
        form.addRow("New Status:", self.status_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_status(self):
        return self.status_combo.currentText()

# ----------------------------------------------------------------------
# Main All Voters Widget
# ----------------------------------------------------------------------
class AllVotersWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        
        # Batch action buttons (first line)
        batch_layout = QHBoxLayout()
        batch_layout.addStretch()
        self.delete_btn = QPushButton("Delete Selected")
        self.delete_btn.clicked.connect(self.batch_delete)
        batch_layout.addWidget(self.delete_btn)
        self.status_btn = QPushButton("Change Status")
        self.status_btn.clicked.connect(self.batch_change_status)
        batch_layout.addWidget(self.status_btn)
        self.assign_btn = QPushButton("Assign Admin")
        self.assign_btn.clicked.connect(self.batch_assign_admin)
        batch_layout.addWidget(self.assign_btn)
        self.maxvotes_btn = QPushButton("Set Max Votes")
        self.maxvotes_btn.clicked.connect(self.batch_set_max_votes)
        batch_layout.addWidget(self.maxvotes_btn)
        self.print_btn = QPushButton("Print Cards")
        self.print_btn.clicked.connect(self.batch_print_cards)
        batch_layout.addWidget(self.print_btn)
        self.reset_btn = QPushButton("Reset Voting Status")
        self.reset_btn.clicked.connect(self.batch_reset_voting)
        batch_layout.addWidget(self.reset_btn)
        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.clicked.connect(self.select_all)
        batch_layout.addWidget(self.select_all_btn)
        self.clear_all_btn = QPushButton("Clear All")
        self.clear_all_btn.clicked.connect(self.clear_all)
        batch_layout.addWidget(self.clear_all_btn)
        batch_layout.addStretch()
        layout.addLayout(batch_layout)
        
        # Filter components (second line) - enhanced with election and voted status
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Registered Election:"))
        self.election_filter = QComboBox()
        self.election_filter.addItem("All Elections", None)
        with db.get_cursor() as cur:
            cur.execute("SELECT id, title FROM elections ORDER BY id DESC")
            for row in cur.fetchall():
                self.election_filter.addItem(row['title'], row['id'])
        self.election_filter.currentIndexChanged.connect(self.refresh)
        filter_layout.addWidget(self.election_filter)
        
        filter_layout.addWidget(QLabel("Voted in that Election:"))
        self.voted_filter = QComboBox()
        self.voted_filter.addItems(["All", "Voted", "Not Voted"])
        self.voted_filter.currentIndexChanged.connect(self.refresh)
        filter_layout.addWidget(self.voted_filter)
        
        filter_layout.addWidget(QLabel("Search:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Name or ID Number")
        self.search_input.textChanged.connect(self.refresh)
        filter_layout.addWidget(self.search_input)
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        filter_layout.addWidget(refresh_btn)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)
        
        # Table (columns may be adjusted)
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["Select", "ID", "Full Name", "ID Number", "Phone", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table)
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        election_id = self.election_filter.currentData()
        voted_status = self.voted_filter.currentText()
        search = self.search_input.text().strip()
        with db.get_cursor() as cur:
            query = """
                SELECT u.id, u.full_name, u.id_number, u.phone, u.approval_status,
                       (SELECT COUNT(*) FROM votes WHERE voter_id = u.id AND election_id = u.registered_election_id) as has_voted
                FROM users u
                WHERE u.role = 'voter'
            """
            params = []
            if election_id is not None:
                query += " AND u.registered_election_id = ?"
                params.append(election_id)
            if voted_status == "Voted":
                query += " AND has_voted > 0"
            elif voted_status == "Not Voted":
                query += " AND (has_voted = 0 OR has_voted IS NULL)"
            if search:
                query += " AND (u.full_name LIKE ? OR u.id_number LIKE ?)"
                params.extend([f"%{search}%", f"%{search}%"])
            query += " ORDER BY u.id DESC"
            cur.execute(query, params)
            rows = cur.fetchall()

        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            # Checkbox
            check_widget = QWidget()
            check_layout = QHBoxLayout()
            check_layout.setAlignment(Qt.AlignCenter)
            cb = QCheckBox()
            check_layout.addWidget(cb)
            check_widget.setLayout(check_layout)
            self.table.setCellWidget(r, 0, check_widget)
            self.table.setItem(r, 1, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 2, QTableWidgetItem(row['full_name']))
            self.table.setItem(r, 3, QTableWidgetItem(row['id_number']))
            self.table.setItem(r, 4, QTableWidgetItem(row['phone']))
            self.table.setItem(r, 5, QTableWidgetItem(row['approval_status']))
            # Actions dropdown
            btn = QPushButton("Actions")
            menu = QMenu()
            view_action = QAction("View Details", self)
            view_action.triggered.connect(lambda ch, vid=row['id']: self.show_details(vid))
            menu.addAction(view_action)
            edit_action = QAction("Edit", self)
            edit_action.triggered.connect(lambda ch, vid=row['id']: self.edit_voter(vid))
            menu.addAction(edit_action)
            delete_action = QAction("Delete", self)
            delete_action.triggered.connect(lambda ch, vid=row['id']: self.delete_voter(vid))
            menu.addAction(delete_action)
            assign_action = QAction("Assign Admin", self)
            assign_action.triggered.connect(lambda ch, vid=row['id']: self.assign_admin(vid))
            menu.addAction(assign_action)
            maxvotes_action = QAction("Set Max Votes", self)
            maxvotes_action.triggered.connect(lambda ch, vid=row['id']: self.set_max_votes(vid))
            menu.addAction(maxvotes_action)
            status_action = QAction("Change Status", self)
            status_action.triggered.connect(lambda ch, vid=row['id']: self.change_status(vid))
            menu.addAction(status_action)
            print_action = QAction("Print Card", self)
            print_action.triggered.connect(lambda ch, vid=row['id']: self.print_card(vid))
            menu.addAction(print_action)
            btn.setMenu(menu)
            self.table.setCellWidget(r, 6, btn)

    # ------------------------------------------------------------------
    # Batch selection helpers
    # ------------------------------------------------------------------
    def get_selected_voter_ids(self):
        selected = []
        for row in range(self.table.rowCount()):
            widget = self.table.cellWidget(row, 0)
            if widget:
                cb = widget.layout().itemAt(0).widget()
                if cb.isChecked():
                    voter_id = int(self.table.item(row, 1).text())
                    selected.append(voter_id)
        return selected

    def select_all(self):
        for row in range(self.table.rowCount()):
            widget = self.table.cellWidget(row, 0)
            if widget:
                cb = widget.layout().itemAt(0).widget()
                cb.setChecked(True)

    def clear_all(self):
        for row in range(self.table.rowCount()):
            widget = self.table.cellWidget(row, 0)
            if widget:
                cb = widget.layout().itemAt(0).widget()
                cb.setChecked(False)

    # ------------------------------------------------------------------
    # Batch actions
    # ------------------------------------------------------------------
    def batch_delete(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        reply = QMessageBox.question(self, "Confirm Delete",
                                     f"Delete {len(selected)} voter(s)? This action cannot be undone.",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            for vid in selected:
                self.delete_voter(vid, confirm=False)
            self.refresh()
            QMessageBox.information(self, "Success", f"Deleted {len(selected)} voter(s).")

    def batch_change_status(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        dialog = ChangeStatusBatchDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            new_status = dialog.get_status()
            for vid in selected:
                self.change_status(vid, new_status, confirm=False)
            self.refresh()
            QMessageBox.information(self, "Success", f"Status changed to '{new_status}' for {len(selected)} voter(s).")

    def batch_assign_admin(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        dialog = AssignAdminDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            admin_id = dialog.get_selected_admin()
            for vid in selected:
                with db.get_cursor() as cur:
                    cur.execute("UPDATE users SET assigned_admin_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                                (admin_id, vid))
                    log_audit('voter_assigned', details=f"Voter {vid} assigned to admin {admin_id if admin_id else 'None'}")
            self.refresh()
            QMessageBox.information(self, "Success", f"Assigned {len(selected)} voter(s) to admin {admin_id if admin_id else 'Unassigned'}.")

    def batch_set_max_votes(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        dialog = SetMaxVotesDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            max_votes = dialog.get_max_votes()
            for vid in selected:
                with db.get_cursor() as cur:
                    cur.execute("UPDATE users SET max_votes = ? WHERE id = ?", (max_votes, vid))
                    log_audit('max_votes_updated', details=f"Voter {vid} max_votes set to {max_votes}")
            self.refresh()
            QMessageBox.information(self, "Success", f"Set max votes to {max_votes} for {len(selected)} voter(s).")

    def batch_print_cards(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        for vid in selected:
            self.print_card(vid)
        QMessageBox.information(self, "Info", f"Printed {len(selected)} card(s).")

    def batch_reset_voting(self):
        selected = self.get_selected_voter_ids()
        if not selected:
            QMessageBox.warning(self, "No Selection", "No voters selected.")
            return
        # Get current active election
        from database import get_current_election
        active = get_current_election()
        active_id = active['id'] if active else None
        # Get all elections (including inactive)
        with db.get_cursor() as cur:
            cur.execute("SELECT id, title FROM elections ORDER BY id DESC")
            all_elections = cur.fetchall()
        # Exclude active election from list
        target_elections = [e for e in all_elections if e['id'] != active_id]
        if not target_elections:
            QMessageBox.warning(self, "No Target", "No inactive elections available to move voters to.")
            return
        # Choose target election
        dialog = QDialog(self)
        dialog.setWindowTitle("Move Voters to New Election")
        layout = QVBoxLayout()
        combo = QComboBox()
        for e in target_elections:
            combo.addItem(e['title'], e['id'])
        layout.addWidget(combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        if dialog.exec_() != QDialog.Accepted:
            return
        target_election_id = combo.currentData()
        reply = QMessageBox.question(self, "Confirm",
                                    f"Move {len(selected)} voter(s) to the selected election and reset their vote status?",
                                    QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            for vid in selected:
                with db.get_cursor() as cur:
                    # Update registered election and reset code_used
                    cur.execute("UPDATE users SET registered_election_id = ?, code_used = 0 WHERE id = ?", (target_election_id, vid))
                    log_audit('voter_election_changed', details=f"Voter {vid} moved to election {target_election_id}")
            self.refresh()
            QMessageBox.information(self, "Success", f"Moved {len(selected)} voter(s).")
            
    # ------------------------------------------------------------------
    # Single voter actions
    # ------------------------------------------------------------------
    def edit_voter(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, full_name, id_number, phone FROM users WHERE id=?", (voter_id,))
            voter = cur.fetchone()
            if not voter:
                QMessageBox.warning(self, "Error", "Voter not found")
                return
        dialog = EditVoterDialog(dict(voter), self)
        if dialog.exec_() == QDialog.Accepted:
            new_data = dialog.get_data()
            with db.get_cursor() as cur:
                cur.execute('''
                    UPDATE users SET full_name=?, id_number=?, phone=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                ''', (new_data['full_name'], new_data['id_number'], new_data['phone'], voter_id))
                log_audit('voter_edited', details=f"Voter {voter_id} edited")
            self.refresh()

    def delete_voter(self, voter_id, confirm=True):
        with db.get_cursor() as cur:
            cur.execute("SELECT COUNT(*) as cnt FROM votes WHERE voter_id=?", (voter_id,))
            votes = cur.fetchone()['cnt']
            if votes > 0:
                QMessageBox.warning(self, "Cannot Delete", "This voter has already voted. Votes cannot be deleted.")
                return
        if confirm:
            reply = QMessageBox.question(self, "Confirm Delete",
                                         "Delete this voter? This action cannot be undone.",
                                         QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
        with db.get_cursor() as cur:
            cur.execute("DELETE FROM users WHERE id=? AND role='voter'", (voter_id,))
            log_audit('voter_deleted', details=f"Voter {voter_id} deleted")

    def assign_admin(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT assigned_admin_id FROM users WHERE id=?", (voter_id,))
            row = cur.fetchone()
            current_admin_id = row['assigned_admin_id'] if row else None
        dialog = QDialog(self)
        dialog.setWindowTitle("Assign Admin")
        layout = QVBoxLayout()
        form = QFormLayout()
        combo = QComboBox()
        combo.addItem("Unassigned", None)
        with db.get_cursor() as cur:
            cur.execute("SELECT id, username FROM users WHERE role='admin'")
            admins = cur.fetchall()
            for a in admins:
                combo.addItem(a['username'], a['id'])
        idx = combo.findData(current_admin_id)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        form.addRow("Assign to Admin:", combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        if dialog.exec_() == QDialog.Accepted:
            admin_id = combo.currentData()
            with db.get_cursor() as cur:
                cur.execute("UPDATE users SET assigned_admin_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", 
                            (admin_id, voter_id))
                log_audit('voter_assigned', details=f"Voter {voter_id} assigned to admin {admin_id if admin_id else 'None'}")
            self.refresh()

    def set_max_votes(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT max_votes FROM users WHERE id=?", (voter_id,))
            row = cur.fetchone()
            current = row['max_votes'] if row else 1
        dialog = QDialog(self)
        dialog.setWindowTitle("Set Max Votes")
        layout = QVBoxLayout()
        form = QFormLayout()
        spin = QSpinBox()
        spin.setRange(1, 10)
        spin.setValue(current)
        form.addRow("Maximum votes allowed:", spin)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        if dialog.exec_() == QDialog.Accepted:
            new_max = spin.value()
            with db.get_cursor() as cur:
                cur.execute("UPDATE users SET max_votes = ? WHERE id = ?", (new_max, voter_id))
                log_audit('max_votes_updated', details=f"Voter {voter_id} max_votes set to {new_max}")
            self.refresh()

    def change_status(self, voter_id, new_status=None, confirm=True):
        if new_status is None:
            with db.get_cursor() as cur:
                cur.execute("SELECT approval_status, verification_code FROM users WHERE id=?", (voter_id,))
                row = cur.fetchone()
                if not row:
                    return
                current = row['approval_status']
            dialog = QDialog(self)
            dialog.setWindowTitle("Change Approval Status")
            layout = QVBoxLayout()
            form = QFormLayout()
            combo = QComboBox()
            combo.addItems(["pending_admin", "pending_superadmin", "approved", "rejected"])
            combo.setCurrentText(current)
            form.addRow("New Status:", combo)
            buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addLayout(form)
            layout.addWidget(buttons)
            dialog.setLayout(layout)
            if dialog.exec_() != QDialog.Accepted:
                return
            new_status = combo.currentText()
        with db.get_cursor() as cur:
            cur.execute("UPDATE users SET approval_status = ? WHERE id = ?", (new_status, voter_id))
            log_audit('status_changed', details=f"Voter {voter_id} status changed to {new_status}")
            if new_status == 'approved':
                cur.execute("SELECT verification_code FROM users WHERE id=?", (voter_id,))
                row2 = cur.fetchone()
                if not row2['verification_code']:
                    plain_code = generate_verification_code()
                    encrypted = encrypt_code(plain_code)
                    cur.execute("UPDATE users SET verification_code = ? WHERE id = ?", (encrypted, voter_id))
                    QMessageBox.information(self, "Info", f"Generated new code: {plain_code}")

    def show_details(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute('''
                SELECT id, full_name, id_number, phone, photo_path, approval_status,
                       verification_code, code_used, max_votes, assigned_admin_id,
                       registration_date, created_at
                FROM users WHERE id = ?
            ''', (voter_id,))
            voter = cur.fetchone()
            if not voter:
                QMessageBox.warning(self, "Error", "Voter not found")
                return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Voter Details - {voter['full_name']}")
        dlg.setMinimumWidth(500)
        layout = QVBoxLayout()

        photo_path = voter['photo_path']
        if photo_path and os.path.exists(os.path.join(UPLOAD_FOLDER, os.path.basename(photo_path))):
            pixmap = QPixmap(os.path.join(UPLOAD_FOLDER, os.path.basename(photo_path)))
            pixmap = pixmap.scaled(200, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            img_label = QLabel()
            img_label.setPixmap(pixmap)
            img_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(img_label)
        else:
            no_photo = QLabel("📷 No photo available")
            no_photo.setAlignment(Qt.AlignCenter)
            layout.addWidget(no_photo)

        code_display = "Not generated"
        if voter['verification_code']:
            try:
                code_display = decrypt_code(voter['verification_code'])
            except:
                code_display = "Error decrypting"

        info = f"""
        <b>ID:</b> {voter['id']}<br>
        <b>Full Name:</b> {voter['full_name']}<br>
        <b>ID Number:</b> {voter['id_number']}<br>
        <b>Phone:</b> {voter['phone']}<br>
        <b>Status:</b> {voter['approval_status']}<br>
        <b>Verification Code:</b> {code_display}<br>
        <b>Code Used:</b> {'Yes' if voter['code_used'] else 'No'}<br>
        <b>Max Votes:</b> {voter['max_votes']}<br>
        <b>Assigned Admin ID:</b> {voter['assigned_admin_id'] or 'None'}<br>
        <b>Registration Date:</b> {voter['registration_date']}<br>
        <b>Created At:</b> {voter['created_at']}
        """
        info_label = QLabel(info)
        info_label.setTextFormat(Qt.RichText)
        layout.addWidget(info_label)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(close_btn)

        dlg.setLayout(layout)
        dlg.exec_()

    def print_card(self, voter_id):
        with db.get_cursor() as cur:
            cur.execute('''
                SELECT full_name, id_number, phone, verification_code
                FROM users WHERE id = ? AND role = 'voter'
            ''', (voter_id,))
            voter = cur.fetchone()
            if not voter:
                QMessageBox.warning(self, "Error", "Voter not found")
                return
            if not voter['verification_code']:
                QMessageBox.warning(self, "No Code", "This voter has not been approved yet.")
                return
            try:
                code = decrypt_code(voter['verification_code'])
            except Exception as e:
                QMessageBox.warning(self, "Decryption Error", f"Could not decrypt code: {e}")
                return

        qr_data = f"{code}\n{voter['full_name']}"
        qr = qrcode.make(qr_data)
        buffered = BytesIO()
        qr.save(buffered, format="PNG")
        qr_base64 = base64.b64encode(buffered.getvalue()).decode()

        logo_placeholder = "🗳️"

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Voter Card - {voter['full_name']}</title>
            <style>
                @page {{
                    size: 85.6mm 54mm;
                    margin: 0;
                }}
                body {{
                    margin: 0;
                    padding: 0;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    height: 100%;
                    font-family: Arial, Helvetica, sans-serif;
                    background: white;
                }}
                .card {{
                    width: 85.6mm;
                    height: 54mm;
                    background: white;
                    border-radius: 3mm;
                    box-shadow: 0 0 2mm rgba(0,0,0,0.2);
                    overflow: hidden;
                    display: flex;
                    flex-direction: column;
                }}
                .card-header {{
                    background: #001f3f;
                    color: #f1c40f;
                    padding: 2mm 3mm;
                    display: flex;
                    align-items: center;
                    gap: 3mm;
                }}
                .logo {{
                    width: 10mm;
                    height: 10mm;
                    background: #f1c40f;
                    border-radius: 50%;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    font-size: 6mm;
                }}
                .title {{
                    flex: 1;
                    font-size: 4mm;
                    font-weight: bold;
                }}
                .subtitle {{
                    font-size: 2.5mm;
                    color: #ddd;
                }}
                .card-body {{
                    padding: 3mm;
                    flex: 1;
                }}
                .info-row {{
                    font-size: 3mm;
                    margin-bottom: 1.5mm;
                }}
                .label {{
                    font-weight: bold;
                    display: inline-block;
                    width: 20mm;
                }}
                .code-section {{
                    background: #fef9e7;
                    border: 0.5mm dashed #f1c40f;
                    border-radius: 2mm;
                    padding: 1mm;
                    text-align: center;
                    margin: 2mm 0;
                }}
                .code {{
                    font-size: 5mm;
                    font-weight: bold;
                    letter-spacing: 1mm;
                    font-family: monospace;
                }}
                .qr-code {{
                    text-align: right;
                    margin-top: -12mm;
                }}
                .qr-code img {{
                    width: 12mm;
                    height: 12mm;
                }}
                .footer {{
                    background: #f1c40f;
                    color: #001f3f;
                    font-size: 2.2mm;
                    text-align: center;
                    padding: 1mm;
                }}
            </style>
        </head>
        <body>
            <div class="card">
                <div class="card-header">
                    <div class="logo">{logo_placeholder}</div>
                    <div>
                        <div class="title">Ethiopian Election System</div>
                        <div class="subtitle">Voter Card</div>
                    </div>
                </div>
                <div class="card-body">
                    <div class="info-row"><span class="label">Name:</span> {voter['full_name']}</div>
                    <div class="info-row"><span class="label">ID Number:</span> {voter['id_number']}</div>
                    <div class="info-row"><span class="label">Phone:</span> {voter['phone']}</div>
                    <div class="code-section">
                        <div class="code">{code}</div>
                    </div>
                    <div class="qr-code">
                        <img src="data:image/png;base64,{qr_base64}" alt="QR">
                    </div>
                </div>
                <div class="footer">
                    Valid only on whitelisted machines
                </div>
            </div>
        </body>
        </html>
        """
        printer = QPrinter(QPrinter.HighResolution)
        from PyQt5.QtCore import QSizeF
        printer.setPageSizeMM(QSizeF(85.6, 54))
        printer.setPageMargins(0, 0, 0, 0, QPrinter.Millimeter)

        dialog = QPrintDialog(printer)
        if dialog.exec_() == QPrintDialog.Accepted:
            doc = QTextDocument()
            doc.setHtml(html)
            doc.print_(printer)