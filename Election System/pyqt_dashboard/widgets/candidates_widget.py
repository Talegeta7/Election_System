import os, shutil
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                             QTableWidgetItem, QPushButton, QFileDialog, QLineEdit,
                             QHeaderView, QMessageBox, QInputDialog, QComboBox, QLabel)
from database import db, log_audit
from config import UPLOAD_FOLDER

class CandidatesWidget(QWidget):
    def __init__(self):

        super().__init__()
        layout = QVBoxLayout()
        
        # Election selector
        election_layout = QHBoxLayout()
        election_layout.addWidget(QLabel("Select Election:"))
        self.election_combo = QComboBox()
        self.election_combo.currentIndexChanged.connect(self.load)
        election_layout.addWidget(self.election_combo)
        layout.addLayout(election_layout)
        
        # Add candidate form
        form = QHBoxLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Candidate Name")
        self.photo_input = QLineEdit()
        self.photo_input.setPlaceholderText("Photo Path")
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self.browse)
        add_btn = QPushButton("Add Candidate")
        add_btn.clicked.connect(self.add)
        form.addWidget(self.name_input)
        form.addWidget(self.photo_input)
        form.addWidget(browse_btn)
        form.addWidget(add_btn)
        layout.addLayout(form)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Photo", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load)
        layout.addWidget(self.table)
        layout.addWidget(refresh_btn)
        self.setLayout(layout)
        
        self.load_elections()
        self.load()

    def load_elections(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, title FROM elections ORDER BY id DESC")
            elections = cur.fetchall()
        self.election_combo.clear()
        for e in elections:
            self.election_combo.addItem(f"{e['title']} (ID:{e['id']})", e['id'])
        if self.election_combo.count() == 0:
            self.election_combo.addItem("No elections yet", None)

    def load(self):
        election_id = self.election_combo.currentData()
        if not election_id:
            self.table.setRowCount(0)
            return
        with db.get_cursor() as cur:
            cur.execute("SELECT id, name, photo_path FROM candidates WHERE election_id = ?", (election_id,))
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 1, QTableWidgetItem(row['name']))
            self.table.setItem(r, 2, QTableWidgetItem(row['photo_path']))
            # Actions
            btn_widget = QWidget()
            btn_layout = QHBoxLayout()
            edit_btn = QPushButton("Edit")
            edit_btn.clicked.connect(lambda ch, rid=row['id']: self.edit_candidate(rid))
            del_btn = QPushButton("Delete")
            del_btn.clicked.connect(lambda ch, rid=row['id']: self.delete_candidate(rid))
            btn_layout.addWidget(edit_btn)
            btn_layout.addWidget(del_btn)
            btn_widget.setLayout(btn_layout)
            self.table.setCellWidget(r, 3, btn_widget)

    def browse(self):
        fname, _ = QFileDialog.getOpenFileName(self, "Select Photo", "", "Images (*.png *.jpg *.jpeg)")
        if fname:
            self.photo_input.setText(fname)

    def add(self):
        name = self.name_input.text().strip()
        src = self.photo_input.text().strip()
        election_id = self.election_combo.currentData()
        if not name or not src:
            QMessageBox.warning(self, "Error", "Name and photo required")
            return
        if os.path.getsize(src) > 5 * 1024 * 1024:
            QMessageBox.warning(self, "Error", "Photo size must be less than 5 MB.")
            return
        if not election_id:
            QMessageBox.warning(self, "Error", "Please select an election first")
            return
        dest_dir = os.path.join(UPLOAD_FOLDER, "candidates")
        os.makedirs(dest_dir, exist_ok=True)
        ext = os.path.splitext(src)[1]
        dest_name = f"cand_{name.replace(' ', '_')}{ext}"
        dest_path = os.path.join(dest_dir, dest_name)
        shutil.copyfile(src, dest_path)
        rel_path = os.path.join("photos", "candidates", dest_name).replace("\\", "/")
        with db.get_cursor() as cur:
            cur.execute("INSERT INTO candidates (name, photo_path, election_id) VALUES (?, ?, ?)",
                        (name, rel_path, election_id))
            log_audit('candidate_added', details=f"Added candidate {name} for election {election_id}")
        QMessageBox.information(self, "Success", f"Candidate {name} added")
        self.name_input.clear()
        self.photo_input.clear()
        self.load()

    def edit_candidate(self, cand_id):
        with db.get_cursor() as cur:
            cur.execute("SELECT name FROM candidates WHERE id=?", (cand_id,))
            old_name = cur.fetchone()['name']
        new_name, ok = QInputDialog.getText(self, "Edit Candidate", "New name:", text=old_name)
        if ok and new_name:
            with db.get_cursor() as cur:
                cur.execute("UPDATE candidates SET name=? WHERE id=?", (new_name, cand_id))
                log_audit('candidate_edited', details=f"Candidate {cand_id} renamed to {new_name}")
            self.load()

    def delete_candidate(self, cand_id):
        reply = QMessageBox.question(self, "Confirm Delete", "Delete this candidate?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with db.get_cursor() as cur:
                cur.execute("DELETE FROM candidates WHERE id=?", (cand_id,))
                log_audit('candidate_deleted', details=f"Deleted candidate {cand_id}")
            self.load()