from datetime import datetime
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QDateTimeEdit,
                             QLineEdit, QPushButton, QLabel, QMessageBox, QGroupBox,
                             QTableWidget, QTableWidgetItem, QHeaderView, QHBoxLayout,
                             QMenu, QAction, QInputDialog, QDialog, QDialogButtonBox, QComboBox)
from PyQt5.QtCore import QDateTime
from database import db, get_current_election, log_audit

class EditElectionDialog(QDialog):
    def __init__(self, election_data, parent=None):
        super().__init__(parent)
        self.election_id = election_data['id']
        self.setWindowTitle(f"Edit Election - {election_data['title']}")
        self.setMinimumWidth(450)
        layout = QVBoxLayout()
        form = QFormLayout()
        self.title_input = QLineEdit(election_data['title'])
        self.start_edit = QDateTimeEdit()
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDateTime(QDateTime.fromString(election_data['vote_start'], "yyyy-MM-dd HH:mm:ss"))
        self.end_edit = QDateTimeEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDateTime(QDateTime.fromString(election_data['vote_end'], "yyyy-MM-dd HH:mm:ss"))
        self.reg_start_edit = QDateTimeEdit()
        self.reg_start_edit.setCalendarPopup(True)
        if election_data.get('reg_start'):
            self.reg_start_edit.setDateTime(QDateTime.fromString(election_data['reg_start'], "yyyy-MM-dd HH:mm:ss"))
        else:
            self.reg_start_edit.setDateTime(QDateTime.currentDateTime())
        self.reg_end_edit = QDateTimeEdit()
        self.reg_end_edit.setCalendarPopup(True)
        if election_data.get('reg_end'):
            self.reg_end_edit.setDateTime(QDateTime.fromString(election_data['reg_end'], "yyyy-MM-dd HH:mm:ss"))
        else:
            self.reg_end_edit.setDateTime(QDateTime.currentDateTime().addDays(7))
        self.access_combo = QComboBox()
        self.access_combo.addItems(["restricted", "open"])
        self.access_combo.setCurrentText(election_data.get('access_type', 'restricted'))
        form.addRow("Title:", self.title_input)
        form.addRow("Vote Start:", self.start_edit)
        form.addRow("Vote End:", self.end_edit)
        form.addRow("Registration Start:", self.reg_start_edit)
        form.addRow("Registration End:", self.reg_end_edit)
        form.addRow("Access Type:", self.access_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

    def get_data(self):
        start_qdt = self.start_edit.dateTime()
        end_qdt = self.end_edit.dateTime()
        reg_start_qdt = self.reg_start_edit.dateTime()
        reg_end_qdt = self.reg_end_edit.dateTime()
        if hasattr(start_qdt, 'toPyDateTime'):
            start = start_qdt.toPyDateTime()
            end = end_qdt.toPyDateTime()
            reg_start = reg_start_qdt.toPyDateTime()
            reg_end = reg_end_qdt.toPyDateTime()
        else:
            start_str = start_qdt.toString("yyyy-MM-dd HH:mm:ss")
            end_str = end_qdt.toString("yyyy-MM-dd HH:mm:ss")
            reg_start_str = reg_start_qdt.toString("yyyy-MM-dd HH:mm:ss")
            reg_end_str = reg_end_qdt.toString("yyyy-MM-dd HH:mm:ss")
            start = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            reg_start = datetime.strptime(reg_start_str, "%Y-%m-%d %H:%M:%S")
            reg_end = datetime.strptime(reg_end_str, "%Y-%m-%d %H:%M:%S")
        return {
            'title': self.title_input.text().strip(),
            'vote_start': start,
            'vote_end': end,
            'reg_start': reg_start,
            'reg_end': reg_end,
            'access_type': self.access_combo.currentText()
        }

class ElectionsWidget(QWidget):
    def __init__(self):
        super().__init__()
        main_layout = QVBoxLayout()

        # Create election form
        form_group = QGroupBox("Create New Election")
        form = QFormLayout()
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("e.g., General Election 2025")
        self.start_edit = QDateTimeEdit()
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDateTime(QDateTime.currentDateTime())
        self.end_edit = QDateTimeEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDateTime(QDateTime.currentDateTime().addDays(1))
        self.reg_start_edit = QDateTimeEdit()
        self.reg_start_edit.setCalendarPopup(True)
        self.reg_start_edit.setDateTime(QDateTime.currentDateTime())
        self.reg_end_edit = QDateTimeEdit()
        self.reg_end_edit.setCalendarPopup(True)
        self.reg_end_edit.setDateTime(QDateTime.currentDateTime().addDays(7))
        self.access_combo = QComboBox()
        self.access_combo.addItems(["restricted", "open"])
        form.addRow("Title:", self.title_input)
        form.addRow("Vote Start:", self.start_edit)
        form.addRow("Vote End:", self.end_edit)
        form.addRow("Registration Start:", self.reg_start_edit)
        form.addRow("Registration End:", self.reg_end_edit)
        form.addRow("Access Type:", self.access_combo)
        form_group.setLayout(form)

        self.save_btn = QPushButton("Save & Activate Election")
        self.save_btn.clicked.connect(self.save)

        # Table of all elections
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Vote Start", "Vote End", "Reg Period", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)

        refresh_btn = QPushButton("Refresh Elections")
        refresh_btn.clicked.connect(self.refresh_table)

        # Current election status
        status_group = QGroupBox("Current Election Status")
        status_layout = QVBoxLayout()
        self.status_label = QLabel()
        status_layout.addWidget(self.status_label)
        status_group.setLayout(status_layout)

        main_layout.addWidget(form_group)
        main_layout.addWidget(self.save_btn)
        main_layout.addWidget(self.table)
        main_layout.addWidget(refresh_btn)
        main_layout.addWidget(status_group)
        main_layout.addStretch()
        self.setLayout(main_layout)
        self.refresh_table()
        self.refresh_status()

    def save(self):
        title = self.title_input.text().strip()
        if not title:
            QMessageBox.warning(self, "Error", "Election title required")
            return
        start_qdt = self.start_edit.dateTime()
        end_qdt = self.end_edit.dateTime()
        reg_start_qdt = self.reg_start_edit.dateTime()
        reg_end_qdt = self.reg_end_edit.dateTime()
        if hasattr(start_qdt, 'toPyDateTime'):
            start = start_qdt.toPyDateTime()
            end = end_qdt.toPyDateTime()
            reg_start = reg_start_qdt.toPyDateTime()
            reg_end = reg_end_qdt.toPyDateTime()
        else:
            start_str = start_qdt.toString("yyyy-MM-dd HH:mm:ss")
            end_str = end_qdt.toString("yyyy-MM-dd HH:mm:ss")
            reg_start_str = reg_start_qdt.toString("yyyy-MM-dd HH:mm:ss")
            reg_end_str = reg_end_qdt.toString("yyyy-MM-dd HH:mm:ss")
            start = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            reg_start = datetime.strptime(reg_start_str, "%Y-%m-%d %H:%M:%S")
            reg_end = datetime.strptime(reg_end_str, "%Y-%m-%d %H:%M:%S")
        if start >= end:
            QMessageBox.warning(self, "Error", "Vote end must be after vote start")
            return
        if reg_start >= reg_end:
            QMessageBox.warning(self, "Error", "Registration end must be after registration start")
            return
        # Check if there is already an active election
        current_active = get_current_election()
        if current_active:
            reply = QMessageBox.question(self, "Confirm", "An active election already exists. Deactivate it and create a new one?",
                                         QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                with db.get_cursor() as cur:
                    cur.execute("UPDATE elections SET is_active = 0")
            else:
                return
        with db.get_cursor() as cur:
            cur.execute('''
                INSERT INTO elections (title, vote_start, vote_end, reg_start, reg_end, is_active, access_type)
                VALUES (?, ?, ?, ?, ?, 1, ?)
            ''', (title, start, end, reg_start, reg_end, self.access_combo.currentText()))
            log_audit('election_created', details=f"Election '{title}' from {start} to {end}, reg {reg_start} to {reg_end}")
        QMessageBox.information(self, "Success", "Election activated")
        self.refresh_table()
        self.refresh_status()

    def refresh_table(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, title, vote_start, vote_end, reg_start, reg_end, is_active, access_type FROM elections ORDER BY id DESC")
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        now = datetime.utcnow()
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 1, QTableWidgetItem(row['title']))
            self.table.setItem(r, 2, QTableWidgetItem(row['vote_start']))
            self.table.setItem(r, 3, QTableWidgetItem(row['vote_end']))
            reg_period = f"{row['reg_start']} → {row['reg_end']}" if row['reg_start'] and row['reg_end'] else "Not set"
            self.table.setItem(r, 4, QTableWidgetItem(reg_period))
            # Determine status based on dates and voting completion
            start = datetime.fromisoformat(row['vote_start'])
            end = datetime.fromisoformat(row['vote_end'])
            # Get total approved voters for this election
            with db.get_cursor() as cur2:
                cur2.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved' AND registered_election_id = ?", (row['id'],))
                total_approved = cur2.fetchone()['total']
                cur2.execute("SELECT COUNT(DISTINCT voter_id) as total FROM votes WHERE election_id = ?", (row['id'],))
                distinct_voters = cur2.fetchone()['total']
            all_voted = (distinct_voters >= total_approved) if total_approved > 0 else False

            if row['is_active'] and now >= start and now <= end and not all_voted:
                status = "Active (ongoing)"
            elif row['is_active'] and now > end:
                status = "Ended (date passed)"
            elif row['is_active'] and all_voted:
                status = "Ended (all voted)"
            elif row['is_active'] and now < start:
                status = "Active (future)"
            else:
                status = "Inactive"
            self.table.setItem(r, 5, QTableWidgetItem(status))

            # Actions dropdown
            btn = QPushButton("Actions")
            menu = QMenu()
            edit_action = QAction("Edit", self)
            edit_action.triggered.connect(lambda ch, rid=row['id'], title=row['title'], start=row['vote_start'], end=row['vote_end'], reg_start=row['reg_start'], reg_end=row['reg_end'], access=row['access_type']: self.edit_election(rid, title, start, end, reg_start, reg_end, access))
            toggle_action = QAction("Enable/Disable", self)
            toggle_action.triggered.connect(lambda ch, rid=row['id'], cur=row['is_active']: self.toggle_election_status(rid, cur))
            delete_action = QAction("Delete", self)
            delete_action.triggered.connect(lambda ch, rid=row['id']: self.delete_election(rid))
            menu.addAction(edit_action)
            menu.addAction(toggle_action)
            menu.addAction(delete_action)
            btn.setMenu(menu)
            self.table.setCellWidget(r, 6, btn)

    def edit_election(self, election_id, old_title, old_start, old_end, old_reg_start, old_reg_end, old_access):
        election_data = {
            'id': election_id,
            'title': old_title,
            'vote_start': old_start,
            'vote_end': old_end,
            'reg_start': old_reg_start,
            'reg_end': old_reg_end,
            'access_type': old_access
        }
        dialog = EditElectionDialog(election_data, self)
        if dialog.exec_() == QDialog.Accepted:
            new_data = dialog.get_data()
            if new_data['vote_start'] >= new_data['vote_end']:
                QMessageBox.warning(self, "Error", "Vote end must be after vote start")
                return
            if new_data['reg_start'] >= new_data['reg_end']:
                QMessageBox.warning(self, "Error", "Registration end must be after registration start")
                return
            with db.get_cursor() as cur:
                cur.execute('''
                    UPDATE elections SET title=?, vote_start=?, vote_end=?, reg_start=?, reg_end=?, access_type=?
                    WHERE id=?
                ''', (new_data['title'], new_data['vote_start'], new_data['vote_end'], new_data['reg_start'], new_data['reg_end'], new_data['access_type'], election_id))
                log_audit('election_edited', details=f"Election {election_id} updated")
            QMessageBox.information(self, "Success", "Election updated")
            self.refresh_table()
            self.refresh_status()

    def toggle_election_status(self, election_id, current_active):
        new_status = 0 if current_active else 1
        with db.get_cursor() as cur:
            if new_status == 1:
                cur.execute("UPDATE elections SET is_active = 0")
            cur.execute("UPDATE elections SET is_active = ? WHERE id=?", (new_status, election_id))
            log_audit('election_status_toggled', details=f"Election {election_id} status -> {'Active' if new_status else 'Inactive'}")
        QMessageBox.information(self, "Info", f"Election {'activated' if new_status else 'deactivated'}")
        self.refresh_table()
        self.refresh_status()

    def delete_election(self, election_id):
        reply = QMessageBox.question(self, "Confirm Delete", "Delete this election?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with db.get_cursor() as cur:
                cur.execute("DELETE FROM elections WHERE id=?", (election_id,))
                log_audit('election_deleted', details=f"Deleted election {election_id}")
            self.refresh_table()
            self.refresh_status()

    def refresh_status(self):
        e = get_current_election()
        if e:
            reg_period = f"Reg: {e['reg_start']} → {e['reg_end']}" if e.get('reg_start') and e.get('reg_end') else "Reg period not set"
            self.status_label.setText(f"✅ Active Election: {e['title']}\n🗓️ Vote: {e['vote_start']} → {e['vote_end']}\n{reg_period}\n🔒 Access: {e['access_type']}")
        else:
            self.status_label.setText("⚠️ No active election. Create one above.")