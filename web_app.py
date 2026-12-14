"""
web_app.py - simple web front end for the CRUD tool (no extra libraries).
Run:  python web_app.py     then open http://127.0.0.1:8000
It reuses the same menu and CRUD functions as main.py.
"""
import io
import ipaddress
import json
import os
import socket
import webbrowser
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import unquote

import crud_operations as ops
import main as m

PORT = 8000
KEYS = sorted(m.MENU)                       # "1".."4" = Read, Create, Update, Delete
CATS = [{"name": m.MENU[k][0],
         "actions": [{"label": a[0], "specs": a[2], "switch_only": a[3], "dangerous": a[4]}
                     for a in m.MENU[k][1]]} for k in KEYS]


def ssh_status():
    result = []
    for d in m.load_devices():
        try:
            socket.create_connection((d["host"], 22), timeout=2).close()
            up = True
        except OSError:
            up = False
        result.append({"name": d["name"], "ssh": up})
    return result


def run(body):
    """Run one action on the chosen devices and return everything it printed."""
    _, actions = m.MENU[KEYS[body["cat"]]]
    _, func, specs, switch_only, _ = actions[body["act"]]
    params = {}
    for name, _, kind in specs:
        value = str(body["params"].get(name, "")).strip()
        if not value:
            raise ValueError(f"'{name}' cannot be empty")
        if kind in ("int", "priv"):
            value = int(value)
        elif kind == "ip":
            ipaddress.IPv4Address(value)
        params[name] = value
    buf = io.StringIO()
    with redirect_stdout(buf):
        for dev in m.load_devices():
            if dev["name"] not in body["devices"]:
                continue
            print(f"=== {dev['name']} ({dev['host']}) ===")
            if switch_only and dev.get("role") != "switch":
                print("Skipped: this action only applies to switches.\n")
                continue
            conn = ops.connect(dev)
            if conn is None:
                continue
            try:
                func(conn, **params)
            except Exception as exc:        # never crash the page
                print(f"[!] {dev['name']}: operation failed: {exc}")
            finally:
                conn.disconnect()
            print()
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data, ctype="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?")[0]
        bdir = os.path.join(m.HERE, ops.BACKUP_DIR)
        if path == "/":
            with open(os.path.join(m.HERE, "index.html"), "rb") as fh:
                return self.reply(200, fh.read(), "text/html; charset=utf-8")
        if path == "/api/info":
            devs = [{k: d.get(k) for k in ("name", "role", "host", "device_type", "username")}
                    for d in m.load_devices()]
            return self.reply(200, {"cats": CATS, "devices": devs})
        if path == "/api/status":
            return self.reply(200, ssh_status())
        if path == "/api/backups":
            files = sorted(os.listdir(bdir), reverse=True) if os.path.isdir(bdir) else []
            return self.reply(200, files)
        if path.startswith("/api/backup/"):
            name = os.path.basename(unquote(path[len("/api/backup/"):]))
            try:
                with open(os.path.join(bdir, name), encoding="utf-8") as fh:
                    return self.reply(200, {"text": fh.read()})
            except OSError:
                return self.reply(404, {"error": "file not found"})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/run":
            return self.reply(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.reply(200, {"output": run(body)})
        except Exception as exc:
            self.reply(400, {"error": str(exc)})


if __name__ == "__main__":
    if getattr(m, "check_paramiko", lambda: True)():   # works with older main.py too
        os.chdir(m.HERE)
        url = f"http://127.0.0.1:{PORT}"
        print(f"Web front end running at {url}  (press Ctrl+C to stop)")
        webbrowser.open(url)
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
