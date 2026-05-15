from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QPushButton, QGroupBox, QFormLayout)
from database import db, get_current_election

class StatsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        
        # Election info
        self.election_group = QGroupBox("Current Election")
        election_layout = QFormLayout()
        self.election_title = QLabel("-")
        self.election_dates = QLabel("-")
        election_layout.addRow("Title:", self.election_title)
        election_layout.addRow("Voting Period:", self.election_dates)
        self.election_group.setLayout(election_layout)
        
        # Voter stats
        self.stats_group = QGroupBox("Voter Statistics")
        stats_layout = QFormLayout()
        self.total_reg = QLabel("0")
        self.approved = QLabel("0")
        self.votes_cast = QLabel("0")   # distinct voters who voted
        self.turnout = QLabel("0%")
        stats_layout.addRow("Total Registered Voters:", self.total_reg)
        stats_layout.addRow("Approved Voters:", self.approved)
        stats_layout.addRow("Voters Who Voted:", self.votes_cast)
        stats_layout.addRow("Turnout:", self.turnout)
        self.stats_group.setLayout(stats_layout)
        
        # Candidate results
        self.candidates_group = QGroupBox("Candidate Results")
        self.candidates_layout = QFormLayout()
        self.candidates_group.setLayout(self.candidates_layout)
        
        self.refresh_btn = QPushButton("Refresh Statistics")
        self.refresh_btn.clicked.connect(self.refresh)
        
        layout.addWidget(self.election_group)
        layout.addWidget(self.stats_group)
        layout.addWidget(self.candidates_group)
        layout.addWidget(self.refresh_btn)
        layout.addStretch()
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        election = get_current_election()
        if election:
            self.election_title.setText(election['title'])
            self.election_dates.setText(f"{election['vote_start']} → {election['vote_end']}")
        else:
            self.election_title.setText("No active election")
            self.election_dates.setText("")
        
        with db.get_cursor() as cur:
            # Total registered voters (all roles)
            cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter'")
            total_reg = cur.fetchone()['total']
            
            # Approved voters
            cur.execute("SELECT COUNT(*) as total FROM users WHERE role='voter' AND approval_status='approved'")
            approved = cur.fetchone()['total']
            
            # Distinct voters who cast at least one vote (for this election)
            votes_cast = 0
            if election:
                cur.execute("SELECT COUNT(DISTINCT voter_id) as total FROM votes WHERE election_id=?", (election['id'],))
                votes_cast = cur.fetchone()['total']
            
            turnout = (votes_cast / approved * 100) if approved > 0 else 0
            self.total_reg.setText(str(total_reg))
            self.approved.setText(str(approved))
            self.votes_cast.setText(str(votes_cast))
            self.turnout.setText(f"{turnout:.1f}%")
            
            # Clear old candidate rows
            for i in reversed(range(self.candidates_layout.count())):
                w = self.candidates_layout.itemAt(i).widget()
                if w:
                    w.deleteLater()
            
            if election:
                cur.execute('''
                    SELECT c.name, COUNT(v.id) as votes
                    FROM candidates c
                    LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id = ?
                    WHERE c.election_id = ?
                    GROUP BY c.id
                    ORDER BY votes DESC
                ''', (election['id'], election['id']))
                results = cur.fetchall()
                for r in results:
                    name_label = QLabel(r['name'])
                    # Show vote count (total ballots) but also compute percentage of voters who voted for this candidate
                    # Percentage based on distinct voters (votes_cast) – each voter may vote for multiple candidates,
                    # so percentages may sum to >100%, which is acceptable for this display.
                    votes = r['votes']
                    percent = (votes / votes_cast * 100) if votes_cast > 0 else 0
                    votes_label = QLabel(f"{votes} votes ({percent:.1f}%)")
                    self.candidates_layout.addRow(name_label, votes_label)
            else:
                self.candidates_layout.addRow(QLabel("No active election"))