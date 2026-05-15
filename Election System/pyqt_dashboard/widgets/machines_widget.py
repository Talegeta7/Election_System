from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                             QTableWidgetItem, QPushButton, QLineEdit, QHeaderView,
                             QMessageBox, QMenu, QAction, QInputDialog)
from database import db, log_audit
import requests

class MachinesWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        form = QHBoxLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Machine Name")
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("IP Address")
        add_btn = QPushButton("Add Machine")
        add_btn.clicked.connect(self.add)
        form.addWidget(self.name_input)
        form.addWidget(self.ip_input)
        form.addWidget(add_btn)
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "IP Address", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        layout.addLayout(form)
        layout.addWidget(self.table)
        layout.addWidget(refresh_btn)
        self.setLayout(layout)
        self.refresh()

    def add(self):
        name = self.name_input.text().strip()
        ip = self.ip_input.text().strip()
        if not name or not ip:
            QMessageBox.warning(self, "Error", "Name and IP required")
            return
        with db.get_cursor() as cur:
            try:
                cur.execute("INSERT INTO voting_machines (machine_name, identifier, enabled) VALUES (?, ?, 1)", (name, ip))
                log_audit('machine_added', details=f"Added machine {name} ({ip})")
                QMessageBox.information(self, "Success", f"Machine {name} added")
                self.name_input.clear()
                self.ip_input.clear()
                self.refresh()
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))

    def refresh(self):
        with db.get_cursor() as cur:
            cur.execute("SELECT id, machine_name, identifier, enabled FROM voting_machines")
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 1, QTableWidgetItem(row['machine_name']))
            self.table.setItem(r, 2, QTableWidgetItem(row['identifier']))
            status_text = "Enabled" if row['enabled'] else "Disabled"
            self.table.setItem(r, 3, QTableWidgetItem(status_text))
            # Actions dropdown
            btn = QPushButton("Actions")
            menu = QMenu()
            edit_action = QAction("Edit", self)
            edit_action.triggered.connect(lambda ch, rid=row['id'], name=row['machine_name'], ip=row['identifier']: self.edit_machine(rid, name, ip))
            toggle_action = QAction("Enable/Disable", self)
            toggle_action.triggered.connect(lambda ch, rid=row['id'], cur=row['enabled']: self.toggle_machine_status(rid, cur))
            delete_action = QAction("Delete", self)
            delete_action.triggered.connect(lambda ch, rid=row['id']: self.delete_machine(rid))
            launch_action = QAction("Launch Kiosk (Remote)", self)
            launch_action.triggered.connect(lambda ch, ip=row['identifier']: self.launch_kiosk(ip))
            close_action = QAction("Close Kiosk (Remote)", self)
            close_action.triggered.connect(lambda ch, ip=row['identifier']: self.close_kiosk(ip))
            menu.addAction(edit_action)
            menu.addAction(toggle_action)
            menu.addAction(delete_action)
            menu.addSeparator()
            menu.addAction(launch_action)
            menu.addAction(close_action)
            btn.setMenu(menu)
            self.table.setCellWidget(r, 4, btn)

    def edit_machine(self, machine_id, old_name, old_ip):
        new_name, ok1 = QInputDialog.getText(self, "Edit Machine", "New name:", text=old_name)
        new_ip, ok2 = QInputDialog.getText(self, "Edit Machine", "New IP address:", text=old_ip)
        if ok1 and ok2 and new_name and new_ip:
            with db.get_cursor() as cur:
                cur.execute("UPDATE voting_machines SET machine_name=?, identifier=? WHERE id=?", (new_name, new_ip, machine_id))
                log_audit('machine_edited', details=f"Edited machine {machine_id} to {new_name} ({new_ip})")
            self.refresh()

    def toggle_machine_status(self, machine_id, current_enabled):
        new_status = 0 if current_enabled else 1
        with db.get_cursor() as cur:
            cur.execute("UPDATE voting_machines SET enabled=? WHERE id=?", (new_status, machine_id))
            log_audit('machine_status_toggled', details=f"Machine {machine_id} status -> {'Enabled' if new_status else 'Disabled'}")
        self.refresh()

    def delete_machine(self, machine_id):
        reply = QMessageBox.question(self, "Confirm Delete", "Delete this machine?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            with db.get_cursor() as cur:
                cur.execute("DELETE FROM voting_machines WHERE id=?", (machine_id,))
                log_audit('machine_deleted', details=f"Deleted machine {machine_id}")
            self.refresh()

    def launch_kiosk(self, ip):
        election_server_ip = "172.20.72.50"  # Change to your election server IP
        try:
            resp = requests.get(f"http://{election_server_ip}:5000/api/election_status", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if data.get('status') not in ('active', 'not_started'):
                    QMessageBox.warning(self, "Not Allowed", "Voting is not available: no active election or voting has ended.")
                    return
            else:
                QMessageBox.warning(self, "Error", "Could not check election status.")
                return
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to connect to server: {e}")
            return
        try:
            resp = requests.post(f"http://{ip}:8080/launch", json={"url": f"http://{election_server_ip}:5000/vote/login"}, timeout=5)
            if resp.status_code == 200:
                QMessageBox.information(self, "Success", f"Kiosk launched on {ip}")
            else:
                QMessageBox.warning(self, "Error", f"Could not launch kiosk on {ip}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Launch failed: {e}")

    def close_kiosk(self, ip):
        try:
            resp = requests.post(f"http://{ip}:8080/close", timeout=5)
            if resp.status_code == 200:
                QMessageBox.information(self, "Success", f"Kiosk closed on {ip}")
            else:
                QMessageBox.warning(self, "Error", f"Could not close kiosk on {ip}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Close failed: {e}")