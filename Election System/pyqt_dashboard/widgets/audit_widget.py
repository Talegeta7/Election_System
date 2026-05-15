from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem,
                             QPushButton, QHeaderView, QLineEdit, QHBoxLayout, QLabel, QComboBox)
from database import db

class AuditWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        # Filter bar
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Filter by Action:"))
        self.action_filter = QLineEdit()
        self.action_filter.setPlaceholderText("e.g., admin_login")
        self.action_filter.textChanged.connect(self.load)
        filter_layout.addWidget(self.action_filter)
        filter_layout.addWidget(QLabel("User ID:"))
        self.user_filter = QLineEdit()
        self.user_filter.setPlaceholderText("User ID")
        self.user_filter.textChanged.connect(self.load)
        filter_layout.addWidget(self.user_filter)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load)
        filter_layout.addWidget(refresh_btn)
        layout.addLayout(filter_layout)
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Timestamp", "Action", "User ID", "Details"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        self.setLayout(layout)
        self.load()

    def load(self):
        action = self.action_filter.text().strip()
        user_id = self.user_filter.text().strip()
        with db.get_cursor() as cur:
            query = "SELECT timestamp, action, user_id, details FROM audit_log WHERE 1=1"
            params = []
            if action:
                query += " AND action LIKE ?"
                params.append(f"%{action}%")
            if user_id:
                query += " AND user_id = ?"
                params.append(user_id)
            query += " ORDER BY timestamp DESC LIMIT 500"
            cur.execute(query, params)
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(row['timestamp']))
            self.table.setItem(r, 1, QTableWidgetItem(row['action']))
            self.table.setItem(r, 2, QTableWidgetItem(str(row['user_id']) if row['user_id'] else ''))
            details = row['details']
            # Decrypt vote_cast details
            if row['action'] == 'vote_cast' and details:
                from database import decrypt_code
                try:
                    details = decrypt_code(details)
                except Exception:
                    pass   # fallback to encrypted string
            self.table.setItem(r, 3, QTableWidgetItem(details or ''))