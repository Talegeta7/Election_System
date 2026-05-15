from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtCore import QUrl

class WebControlWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout()
        
        # Navigation bar
        nav_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setText("http://127.0.0.1:5000")
        go_btn = QPushButton("Go")
        go_btn.clicked.connect(self.navigate)
        home_btn = QPushButton("Home")
        home_btn.clicked.connect(lambda: self.navigate_to("http://127.0.0.1:5000"))
        vote_btn = QPushButton("Voting Page")
        vote_btn.clicked.connect(lambda: self.navigate_to("http://127.0.0.1:5000/vote/login"))
        results_btn = QPushButton("Live Results")
        results_btn.clicked.connect(lambda: self.navigate_to("http://127.0.0.1:5000/live"))
        admin_btn = QPushButton("Admin Login")
        admin_btn.clicked.connect(lambda: self.navigate_to("http://127.0.0.1:5000/admin/login"))
        register_btn = QPushButton("Register")
        register_btn.clicked.connect(lambda: self.navigate_to("http://127.0.0.1:5000/register"))
        
        nav_layout.addWidget(self.url_input)
        nav_layout.addWidget(go_btn)
        nav_layout.addWidget(home_btn)
        nav_layout.addWidget(vote_btn)
        nav_layout.addWidget(results_btn)
        nav_layout.addWidget(admin_btn)
        nav_layout.addWidget(register_btn)
        
        # Web view
        self.web_view = QWebEngineView()
        self.web_view.setUrl(QUrl(self.url_input.text()))
        
        layout.addLayout(nav_layout)
        layout.addWidget(self.web_view)
        self.setLayout(layout)
        
        # Update URL bar when page changes
        self.web_view.urlChanged.connect(lambda url: self.url_input.setText(url.toString()))

    def navigate(self):
        self.web_view.setUrl(QUrl(self.url_input.text()))

    def navigate_to(self, url):
        self.url_input.setText(url)
        self.web_view.setUrl(QUrl(url))