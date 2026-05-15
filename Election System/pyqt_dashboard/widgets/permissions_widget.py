from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QHeaderView, QCheckBox)
from database import db, has_permission, set_permission

class PermissionsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Admin", "Final Approval", "Manage Candidates", "Register Voters", "Print Cards"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh)
        layout.addWidget(self.table)
        layout.addWidget(self.refresh_btn)
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, username FROM users WHERE role='admin'")
            admins = cur.fetchall()
        self.table.setRowCount(len(admins))
        for r, admin in enumerate(admins):
            admin_id = admin['id']
            username = admin['username']
            self.table.setItem(r, 0, QTableWidgetItem(username))

            cb_final = QCheckBox()
            cb_final.setChecked(has_permission(admin_id, 'final_approval'))
            cb_final.stateChanged.connect(lambda state, aid=admin_id: self.toggle_perm(aid, 'final_approval', state))
            self.table.setCellWidget(r, 1, cb_final)

            cb_cand = QCheckBox()
            cb_cand.setChecked(has_permission(admin_id, 'manage_candidates'))
            cb_cand.stateChanged.connect(lambda state, aid=admin_id: self.toggle_perm(aid, 'manage_candidates', state))
            self.table.setCellWidget(r, 2, cb_cand)

            cb_register = QCheckBox()
            cb_register.setChecked(has_permission(admin_id, 'register_voters'))
            cb_register.stateChanged.connect(lambda state, aid=admin_id: self.toggle_perm(aid, 'register_voters', state))
            self.table.setCellWidget(r, 3, cb_register)

            cb_print = QCheckBox()
            cb_print.setChecked(has_permission(admin_id, 'print_cards'))
            cb_print.stateChanged.connect(lambda state, aid=admin_id: self.toggle_perm(aid, 'print_cards', state))
            self.table.setCellWidget(r, 4, cb_print)

    def toggle_perm(self, admin_id, perm, state):
        granted = (state == 2)  # Qt.Checked
        set_permission(admin_id, perm, granted)