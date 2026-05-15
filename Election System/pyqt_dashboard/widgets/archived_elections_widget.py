from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                             QTableWidgetItem, QPushButton, QHeaderView, QDialog,
                             QLabel, QMessageBox, QFileDialog, QGridLayout, QScrollArea, QFrame)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from database import db
from datetime import datetime
import csv
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import os
from config import UPLOAD_FOLDER

class ArchivedElectionsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Voting Period", "Status", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.load_elections)
        layout.addWidget(self.table)
        layout.addWidget(self.refresh_btn)
        self.setLayout(layout)
        self.load_elections()

    def load_elections(self):
        with db.get_cursor() as cur:
            cur.execute("""
                SELECT id, title, vote_start, vote_end, is_active
                FROM elections
                ORDER BY vote_end DESC
            """)
            rows = cur.fetchall()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(str(row['id'])))
            self.table.setItem(r, 1, QTableWidgetItem(row['title']))
            period = f"{row['vote_start'][:16]} → {row['vote_end'][:16]}"
            self.table.setItem(r, 2, QTableWidgetItem(period))
            # Determine status for display
            now = datetime.utcnow()
            start = datetime.fromisoformat(row['vote_start'])
            end = datetime.fromisoformat(row['vote_end'])
            if now > end:
                status = "Ended"
            elif now < start:
                status = "Upcoming"
            else:
                status = "Active" if row['is_active'] else "Inactive"
            self.table.setItem(r, 3, QTableWidgetItem(status))
            view_btn = QPushButton("View Results")
            view_btn.clicked.connect(lambda ch, eid=row['id']: self.show_results(eid))
            self.table.setCellWidget(r, 4, view_btn)

    def show_results(self, election_id):
        with db.get_cursor() as cur:
            # Election details
            cur.execute("SELECT title, vote_start, vote_end, is_active FROM elections WHERE id=?", (election_id,))
            election = cur.fetchone()
            if not election:
                QMessageBox.warning(self, "Error", "Election not found")
                return
            # Approved voters count
            cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
            total_reg = cur.fetchone()['total']
            # Distinct voters who voted
            cur.execute("SELECT COUNT(DISTINCT voter_id) as total FROM votes WHERE election_id=?", (election_id,))
            distinct_voters = cur.fetchone()['total']
            turnout = (distinct_voters / total_reg * 100) if total_reg > 0 else 0
            # Candidate results – now filter candidates by election_id
            cur.execute("""
                SELECT c.id, c.name, c.photo_path, COUNT(v.id) as votes
                FROM candidates c
                LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id = ?
                WHERE c.election_id = ?
                GROUP BY c.id
                ORDER BY votes DESC
            """, (election_id, election_id))
            results = cur.fetchall()
            total_votes = sum(r['votes'] for r in results)
            # Determine end reason and time
            end_time = datetime.fromisoformat(election['vote_end'])
            now = datetime.utcnow()
            if now > end_time:
                end_reason = "Voting period ended"
                ended_at = end_time
            elif distinct_voters >= total_reg and total_reg > 0:
                end_reason = "All eligible voters have cast their vote"
                cur.execute("SELECT MAX(timestamp) as last_vote FROM votes WHERE election_id=?", (election_id,))
                last_vote = cur.fetchone()['last_vote']
                ended_at = datetime.fromisoformat(last_vote) if last_vote else end_time
            else:
                end_reason = "Election was manually deactivated"
                ended_at = None

        # Create a dialog for the detailed view
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Election Results - {election['title']}")
        dlg.setMinimumSize(900, 700)
        main_layout = QVBoxLayout()

        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)

        # Election info card
        info_frame = QFrame()
        info_frame.setFrameShape(QFrame.StyledPanel)
        info_layout = QVBoxLayout(info_frame)
        title_label = QLabel(f"<h2 style='color:#f1c40f;'>{election['title']}</h2>")
        title_label.setTextFormat(Qt.RichText)
        info_layout.addWidget(title_label)
        period_label = QLabel(f"<b>Voting Period:</b> {election['vote_start']} → {election['vote_end']}")
        info_layout.addWidget(period_label)
        status_label = QLabel(f"<b>Status:</b> {end_reason}")
        info_layout.addWidget(status_label)
        if ended_at:
            ended_label = QLabel(f"<b>Ended on:</b> {ended_at.strftime('%Y-%m-%d %H:%M:%S')}")
            info_layout.addWidget(ended_label)
        stats_layout = QHBoxLayout()
        stats_layout.addWidget(QLabel(f"<b>Registered Voters:</b> {total_reg}"))
        stats_layout.addWidget(QLabel(f"<b>Votes Cast:</b> {distinct_voters}"))
        stats_layout.addWidget(QLabel(f"<b>Turnout:</b> {turnout:.1f}%"))
        info_layout.addLayout(stats_layout)
        scroll_layout.addWidget(info_frame)

        # Candidates grid - larger cards
        candidates_grid = QGridLayout()
        candidates_grid.setSpacing(25)
        row = 0
        col = 0
        for idx, r in enumerate(results):
            percent = (r['votes'] / distinct_voters * 100) if distinct_voters > 0 else 0
            # Card
            card = QFrame()
            card.setFrameShape(QFrame.Box)
            card.setStyleSheet("QFrame { background-color: #0f1a2c; border: 1px solid #f1c40f; border-radius: 16px; }")
            card.setFixedSize(220, 300)
            card_layout = QVBoxLayout(card)
            # Rank
            rank_label = QLabel(f"#{idx+1}")
            rank_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #f1c40f;")
            card_layout.addWidget(rank_label, alignment=Qt.AlignCenter)
            # Photo (larger)
            photo_label = QLabel()
            photo_path = r['photo_path']
            if photo_path:
                full_path = os.path.join(os.path.dirname(UPLOAD_FOLDER), photo_path)
                if os.path.exists(full_path):
                    pixmap = QPixmap(full_path)
                    scaled = pixmap.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    photo_label.setPixmap(scaled)
                else:
                    photo_label.setText("📷")
                    photo_label.setStyleSheet("font-size: 50px;")
            else:
                photo_label.setText("📷")
                photo_label.setStyleSheet("font-size: 50px;")
            photo_label.setAlignment(Qt.AlignCenter)
            card_layout.addWidget(photo_label)
            # Name
            name_label = QLabel(r['name'])
            name_label.setStyleSheet("font-weight: bold; font-size: 16px; color: #ffffff;")
            name_label.setAlignment(Qt.AlignCenter)
            card_layout.addWidget(name_label)
            # Votes and percentage
            votes_label = QLabel(f"{r['votes']} votes ({percent:.1f}%)")
            votes_label.setStyleSheet("color: #f1c40f; font-size: 14px;")
            votes_label.setAlignment(Qt.AlignCenter)
            card_layout.addWidget(votes_label)
            candidates_grid.addWidget(card, row, col)
            col += 1
            if col > 2:
                col = 0
                row += 1
        scroll_layout.addLayout(candidates_grid)

        scroll.setWidget(scroll_widget)
        main_layout.addWidget(scroll)

        # Export buttons
        btn_layout = QHBoxLayout()
        pdf_btn = QPushButton("Export to PDF")
        pdf_btn.clicked.connect(lambda: self.export_pdf(election, results, total_reg, distinct_voters, turnout, end_reason, ended_at))
        csv_btn = QPushButton("Export to CSV")
        csv_btn.clicked.connect(lambda: self.export_csv(election, results, total_reg, distinct_voters, turnout))
        btn_layout.addWidget(pdf_btn)
        btn_layout.addWidget(csv_btn)
        main_layout.addLayout(btn_layout)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.accept)
        main_layout.addWidget(close_btn)

        dlg.setLayout(main_layout)
        dlg.exec_()
    
    def export_pdf(self, election, results, total_reg, distinct_voters, turnout, end_reason, ended_at):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save PDF", f"{election['title']}_results.pdf", "PDF Files (*.pdf)")
        if not file_path:
            return
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib import colors
            from reportlab.lib.units import inch, mm
            import tempfile
            from PIL import Image as PILImage
            import os

            doc = SimpleDocTemplate(file_path, pagesize=letter)
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle('TitleStyle', parent=styles['Heading1'], textColor=colors.darkblue, alignment=1, fontSize=18)
            heading_style = ParagraphStyle('HeadingStyle', parent=styles['Heading2'], textColor=colors.darkblue, fontSize=14)
            normal_style = styles['Normal']
            card_title_style = ParagraphStyle('CardTitle', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=12, alignment=1)

            elements = []
            # Title
            elements.append(Paragraph(f"Election Results: {election['title']}", title_style))
            elements.append(Spacer(1, 0.2*inch))
            
            # Info container (using table with no borders)
            info_data = [
                [Paragraph(f"<b>Start Date:</b> {election['vote_start']}", normal_style)],
                [Paragraph(f"<b>Expected End Date:</b> {election['vote_end']}", normal_style)],
                [Paragraph(f"<b>Status:</b> {end_reason}", normal_style)],
            ]
            if ended_at:
                info_data.append([Paragraph(f"<b>Ended on:</b> {ended_at.strftime('%Y-%m-%d %H:%M:%S')}", normal_style)])
            info_data.append([Paragraph(f"<b>Total Voters:</b> {total_reg}", normal_style)])
            info_data.append([Paragraph(f"<b>Votes Cast:</b> {distinct_voters}", normal_style)])
            info_data.append([Paragraph(f"<b>Turnout:</b> {turnout:.1f}%", normal_style)])
            
            info_table = Table(info_data, colWidths=[5*inch])
            info_table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), colors.lightgrey),
                ('BOX', (0,0), (-1,-1), 1, colors.black),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('PADDING', (0,0), (-1,-1), 6),
            ]))
            elements.append(info_table)
            elements.append(Spacer(1, 0.2*inch))
            
            # Candidate cards in a grid (3 per row)
            # We'll use a table to arrange the cards
            card_cols = 3
            card_width = 2.2*inch
            card_height = 2.5*inch
            # Prepare card data
            card_rows = []
            row = []
            temp_files = []
            for idx, r in enumerate(results):
                percent = (r['votes'] / distinct_voters * 100) if distinct_voters > 0 else 0
                # Load and resize photo
                photo_path = r['photo_path']
                img = None
                if photo_path:
                    full_path = os.path.join(os.path.dirname(UPLOAD_FOLDER), photo_path)
                    if os.path.exists(full_path):
                        try:
                            pil_img = PILImage.open(full_path)
                            pil_img.thumbnail((100, 100))
                            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.png')
                            pil_img.save(temp_file.name, 'PNG')
                            temp_files.append(temp_file.name)
                            img = Image(temp_file.name, width=1*inch, height=1*inch)
                        except:
                            img = Paragraph("📷", normal_style)
                    else:
                        img = Paragraph("📷", normal_style)
                else:
                    img = Paragraph("📷", normal_style)
                
                # Card content as a table (to have consistent height)
                card_content = [
                    [Paragraph(f"#{idx+1}", card_title_style)],
                    [img],
                    [Paragraph(r['name'], card_title_style)],
                    [Paragraph(f"{r['votes']} votes ({percent:.1f}%)", normal_style)],
                ]
                card_table = Table(card_content, colWidths=[card_width], rowHeights=[0.3*inch, 1.2*inch, 0.4*inch, 0.3*inch])
                card_table.setStyle(TableStyle([
                    ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                    ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                    ('BOX', (0,0), (-1,-1), 1, colors.black),
                    ('BACKGROUND', (0,0), (-1,-1), colors.beige),
                ]))
                row.append(card_table)
                if (idx+1) % card_cols == 0:
                    card_rows.append(row)
                    row = []
            if row:
                # fill empty cells
                while len(row) < card_cols:
                    row.append(Paragraph("", normal_style))
                card_rows.append(row)
            
            # Build the card grid table
            if card_rows:
                card_grid = Table(card_rows, colWidths=[card_width]*card_cols)
                card_grid.setStyle(TableStyle([
                    ('VALIGN', (0,0), (-1,-1), 'TOP'),
                    ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ]))
                elements.append(card_grid)
            
            doc.build(elements)
            # Clean up
            for temp_file in temp_files:
                try:
                    os.unlink(temp_file)
                except:
                    pass
            QMessageBox.information(self, "Success", f"PDF saved to {file_path}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to create PDF: {e}")

            
    def export_csv(self, election, results, total_reg, distinct_voters, turnout):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save CSV", f"{election['title']}_results.csv", "CSV Files (*.csv)")
        if not file_path:
            return
        try:
            with open(file_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["Election Results", election['title']])
                writer.writerow(["Period", f"{election['vote_start']} → {election['vote_end']}"])
                writer.writerow(["Total Registered Voters", total_reg])
                writer.writerow(["Votes Cast", distinct_voters])
                writer.writerow(["Turnout", f"{turnout:.1f}%"])
                writer.writerow([])
                writer.writerow(["Rank", "Candidate", "Votes", "Percentage"])
                total = distinct_voters
                for idx, r in enumerate(results):
                    percent = (r['votes'] / total * 100) if total > 0 else 0
                    writer.writerow([idx+1, r['name'], r['votes'], f"{percent:.1f}%"])
            QMessageBox.information(self, "Success", f"CSV saved to {file_path}")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to save CSV: {e}")