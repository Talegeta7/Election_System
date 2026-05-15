#!/usr/bin/env python3
import subprocess
import platform
import signal
import os
import psutil
from flask import Flask, request

app = Flask(__name__)
browser_process = None

def launch_kiosk(url):
    global browser_process
    system = platform.system()
    try:
        if system == "Linux":
            browsers = ["google-chrome", "chromium-browser", "chromium"]
            for browser in browsers:
                try:
                    proc = subprocess.Popen([browser, "--kiosk", url])
                    browser_process = proc
                    return True
                except FileNotFoundError:
                    continue
            proc = subprocess.Popen(["firefox", "--kiosk", url])
            browser_process = proc
            return True
        elif system == "Windows":
            # Common paths for Chrome on Windows
            chrome_paths = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Users\%USERNAME%\AppData\Local\Google\Chrome\Application\chrome.exe",
                "chrome.exe"  # try from PATH
            ]
            for chrome in chrome_paths:
                try:
                    # Expand environment variables like %USERNAME%
                    expanded_path = os.path.expandvars(chrome)
                    proc = subprocess.Popen([expanded_path, "--kiosk", url])
                    browser_process = proc
                    return True
                except (FileNotFoundError, OSError):
                    continue
            # Fallback to Microsoft Edge (Chromium-based)
            try:
                proc = subprocess.Popen(["msedge.exe", "--kiosk", url])
                browser_process = proc
                return True
            except:
                pass
        elif system == "Darwin":
            proc = subprocess.Popen(["open", "-a", "Google Chrome", "--args", "--kiosk", url])
            browser_process = proc
            return True
    except Exception as e:
        print(f"Launch error: {e}")
    return False

def close_kiosk():
    global browser_process
    closed = False
    if browser_process:
        try:
            if platform.system() == "Windows":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(browser_process.pid)], check=False)
            else:
                os.killpg(os.getpgid(browser_process.pid), signal.SIGKILL)
            closed = True
        except:
            pass
        browser_process = None
    # Additional cleanup
    for proc in psutil.process_iter(['pid', 'cmdline']):
        try:
            cmdline = ' '.join(proc.info['cmdline'] or [])
            if '--kiosk' in cmdline and ('chrome' in cmdline.lower() or 'chromium' in cmdline.lower() or 'msedge' in cmdline.lower() or 'firefox' in cmdline.lower()):
                proc.kill()
                closed = True
        except:
            continue
    return closed

@app.route('/launch', methods=['POST'])
def launch():
    data = request.get_json()
    url = data.get('url', 'http://localhost:5000/vote/login')
    if launch_kiosk(url):
        return {"status": "ok", "message": "Kiosk launched"}, 200
    return {"status": "error", "message": "Browser not found"}, 500

@app.route('/close', methods=['POST'])
def close():
    closed = close_kiosk()
    return {"status": "ok", "message": "Kiosk closed" if closed else "No active kiosk"}, 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)