```markdown

# Group 1 Embedded System Internship INSA
```
# Offline Election System – Complete Guide

A complete offline election management system with a PyQt5 desktop dashboard for super‑admins and a Flask web interface for voters, admins, and live results.

    **No internet required** – all components run on a local network.

---

## Table of Contents

- [Offline Election System – Complete Guide](#offline-election-system--complete-guide)
  - [Table of Contents](#table-of-contents)
  - [System Overview](#system-overview)
  - [Requirements](#requirements)
    - [Election Server (one machine)](#election-server-one-machine)
    - [Voting Machines (any number)](#voting-machines-any-number)
  - [Installation](#installation)
    - [1. On the Election Server](#1-on-the-election-server)
    - [2. On Each Voting Machine (only the listener)](#2-on-each-voting-machine-only-the-listener)
  - [Configuration](#configuration)
    - [1. Set the election server IP address](#1-set-the-election-server-ip-address)
    - [2. Whitelist behaviour](#2-whitelist-behaviour)
    - [3. Encryption key](#3-encryption-key)
  - [Running the System](#running-the-system)
    - [On the election server](#on-the-election-server)
    - [On a voting machine](#on-a-voting-machine)
  - [First Time Setup (Super‑Admin)](#first-time-setup-superadmin)
  - [Web Interfaces](#web-interfaces)
  - [Workflow Summary](#workflow-summary)
  - [Admin Permissions (Granted by Super‑Admin)](#admin-permissions-granted-by-superadmin)
  - [Remote Kiosk Control](#remote-kiosk-control)
  - [Useful Features for Super‑Admin](#useful-features-for-superadmin)
    - [Manage multiple elections](#manage-multiple-elections)
    - [All Voters tab – batch actions](#all-voters-tab--batch-actions)
    - [Audit log](#audit-log)
    - [Elections tab – status tracking](#elections-tab--status-tracking)
  - [Stopping the System](#stopping-the-system)
  - [Troubleshooting](#troubleshooting)
  - [Default Credentials](#default-credentials)
  - [Support](#support)
  - [For further help, contact Us](#for-further-help-contact-us)
  - [**Thank you for using the Offline Election System!**](#thank-you-for-using-the-offline-election-system)

---

## System Overview

The system consists of:

**Election Server** (one machine) – runs both the Flask web server and the PyQt5 super‑admin dashboard.
**Voting Machines** (any number) – run a small listener script and a kiosk browser.

All communication happens over your **local area network (LAN)**. No internet is required.

---

## Requirements

### Election Server (one machine)
- Python **3.10 or higher**
- 2 GB RAM, 1 GB free disk space
- Windows, Linux, or macOS

### Voting Machines (any number)
- Python **3.10 or higher** (only to run the listener script)
- Any modern browser (Google Chrome recommended for kiosk mode)
- Local network connection to the election server

---

## Installation

### 1. On the Election Server

```bash
# Clone or copy the project folder
cd election_system

# (Optional) Create a virtual environment
python -m venv venv
venv\Scripts\activate           # Windows
# or
source venv/bin/activate        # Linux/macOS

# Install dependencies
pip install -r requirements.txt
```

**`requirements.txt`**:
```
Flask
bcrypt
PyQt5
PyQtWebEngine
qrcode
reportlab
cryptography
requests
psutil

```

### 2. On Each Voting Machine (only the listener)

```bash
pip install flask requests psutil
```

Copy only the file `remote_listener.py` to the voting machine.

---

## Configuration

### 1. Set the election server IP address

Edit `pyqt_dashboard/widgets/machines_widget.py` and replace the placeholder:

```python
election_server_ip = "172.20.72.50"   # your server's local IP
```

### 2. Whitelist behaviour

- The whitelist is enabled by default (`ENABLE_VOTING_MACHINE_WHITELIST = True` in `config.py`).  
- **If an election’s access type is set to `open`**, the whitelist is **automatically ignored** for that election – any computer on the same LAN can vote.  
- **If the election is `restricted`**, only IP addresses added in the **Voting Machines** tab can vote.

### 3. Encryption key

The first time you run the system, a `fernet.key` file is created in the `instance/` folder.  
**Do not delete it** – otherwise existing voter codes become unreadable.

---

## Running the System

### On the election server

```bash
python run.py
```

- The Flask server (using Waitress) starts on `http://0.0.0.0:5000`.
- The PyQt5 super‑admin dashboard opens automatically.

### On a voting machine

```bash
python remote_listener.py
```

Keep the terminal open. The listener prints:

```
* Running on all addresses (0.0.0.0)
* Running on http://<voting_machine_ip>:8080
```

---

## First Time Setup (Super‑Admin)

1. **Login** to the PyQt dashboard with:
   - Username: `superadmin`
   - Password: `super123`


2. **Create an election**:
   - Go to the **Elections** tab.
   - Fill in:
     - Title (e.g., “General Election 2018”)
     - Vote start / end date‑time
     - Registration start / end date‑time
     - **Access type**:
       - `restricted` = only whitelisted machines can vote (listener required)
       - `open` = any computer on the LAN can vote (no whitelist needed)
   - Click **Save & Activate Election**.

3. **Add candidates**:
   - Go to the **Candidates** tab.
   - Select the election from the dropdown.
   - Add candidate name and photo.

4. **Add voting machines** (only needed for `restricted` elections):
   - Go to the **Voting Machines** tab.
   - Click **Add Machine** and enter a name and the IP address of the voting computer.
   - Repeat for each voting machine.

5. **Launch a kiosk** (for `restricted` elections):
        - In the **Voting Machines** tab, click **Actions → Launch Kiosk**.
        - A full‑screen browser opens on the remote machine.

---

## Web Interfaces

| URL                                     | Description                           |
|-----------------------------------------|---------------------------------------|
| `http://<server_ip>:5000/`              | Public landing page                   |
| `/register`                             | Voter registration                    |
| `/vote/login`                           | Voter login (6‑digit code + ID)       |
| `/live`                                 | Live results page                     |
| `/admin/login`                          | Admin login                           |
| `/admin/dashboard`                      | Admin dashboard (read‑only)           |


## Workflow Summary

| Step | Actor | Action | Result |
|------|-------|--------|--------|
| 1 | Voter | Registers via web | `pending_admin` |
| 2 | Admin | Approves (first step) | `pending_superadmin` |
| 3 | Super‑Admin | Final approves (PyQt) | Generates 6‑digit code, prints card → `approved` |
| 4 | Voter | Votes on authorised machine | Vote recorded, code invalidated |
| 5 | Public | Views live results | Real‑time updates, final winner |

---

## Admin Permissions (Granted by Super‑Admin)

In the PyQt dashboard → **Permissions** tab, you can grant any admin:

- ✅ Final approval (generate voting codes)
- ✅ Manage candidates
- ✅ Register voters (via web)
- ✅ Print cards (via web)

---

## Remote Kiosk Control

- **Launch Kiosk**: Sends a command to the voting machine to open a full‑screen browser pointed to `/vote/login`. (Only available if the election is `restricted` and the machine is whitelisted.)
- **Close Kiosk**: Kills the browser process on the remote machine.

Both actions are available in the **Voting Machines** tab under the "Actions" dropdown.

---

## Useful Features for Super‑Admin

### Manage multiple elections

- Only one election can be active at a time.
- When an election ends (by date or after all voters have voted), it becomes inactive; you can create or activate another one.

### All Voters tab – batch actions

- Filter by election, voting status, or search.
- Select voters with checkboxes.
- Batch delete, change status, assign admin, set max votes, print cards, or move voters to another election.

### Audit log

- View all actions (with hash chain) in the **Audit Log** tab.
- Filter by action or user ID.

### Elections tab – status tracking

- The table shows “Active (ongoing)”, “Active (future)”, “Ended (date passed)”, “Ended (all voted)”, or “Inactive”.
- The status automatically updates when all approved voters have cast their votes.

---

## Stopping the System

- Close the PyQt dashboard window.
- Press `Ctrl+C` in the terminal where `python run.py` is running.
- On each voting machine, press `Ctrl+C` in the listener terminal.

---

## Troubleshooting

| Symptom | Likely solution |
|---------|------------------|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` again. |
| `Connection refused` when launching kiosk | Ensure listener is running and firewall allows port 8080. |
| “This computer is not authorized” | For a `restricted` election, add the voting machine IP to the whitelist (PyQt → Voting Machines tab).  
| | For an `open` election, set the election’s access type to `open` (the whitelist is ignored). |
| Registration always closed | Verify that an active election exists and its registration period includes the current date/time. |
| Decryption error on print card | The encryption key (`instance/fernet.key`) has been lost or changed. Restore a backup or delete `instance/election.db` and restart (⚠️ loses all data). |
| Page does not auto‑refresh | Clear browser cache or hard refresh (Ctrl+F5). |
| PyQt buttons cut off | Resize the window or adjust column widths in the table. |
| Election status shows “Active (ongoing)” but all voters have voted | The status will change to “Ended (all voted)” on the next auto‑refresh (every 20 seconds). |

---

## Default Credentials

| Role | Username | Password |
|------|----------|----------|
| Super‑admin (PyQt / web) | `superadmin` | `super123` |

---

## Support

This system is built for **offline local elections**. No internet connection is required.  
For further help, contact Us
---
**Thank you for using the Offline Election System!**
---
    ## This is developed by
        '''Talegeta
        '''Mekibib
        '''Elshaday
        '''Zekaryas

                    * For Amanuel.
    
```