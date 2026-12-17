import json
import os
import socket
import subprocess
import threading
import time
import pyautogui
import pyperclip

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

TCP_PORT = 50505
UDP_PORT = 50506


def get_local_ips():
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            ip = info[4][0]
            if ":" not in ip and not ip.startswith("127."):
                if ip not in ips:
                    ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips or ["127.0.0.1"]


def execute_action(cmd: dict):
    act = cmd.get("action", "")
    if act == "click":
        btn = cmd.get("button", "left")
        pyautogui.click(button=btn)
    elif act == "double_click":
        pyautogui.doubleClick()
    elif act == "scroll":
        dy = int(cmd.get("dy", 0))
        pyautogui.scroll(dy)
    elif act == "key":
        k = cmd.get("key", "")
        if k:
            pyautogui.press(k)
    elif act == "hotkey":
        keys = cmd.get("keys", [])
        if keys:
            pyautogui.hotkey(*keys)
    elif act == "type_text":
        txt = cmd.get("text", "")
        if txt:
            old_clip = ""
            try:
                old_clip = pyperclip.paste()
            except Exception:
                pass
            pyperclip.copy(txt)
            time.sleep(0.05)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.05)
            try:
                pyperclip.copy(old_clip)
            except Exception:
                pass
    elif act == "set_clipboard":
        txt = cmd.get("text", "")
        pyperclip.copy(txt)
    elif act == "launch":
        target = cmd.get("target", "")
        if target:
            subprocess.Popen(target, shell=True)
    elif act == "system":
        mode = cmd.get("mode", "")
        if mode == "lock":
            subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
        elif mode == "sleep":
            subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
        elif mode == "shutdown":
            subprocess.Popen("shutdown /s /t 5", shell=True)
        elif mode == "abort_shutdown":
            subprocess.Popen("shutdown /a", shell=True)


def udp_worker():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", UDP_PORT))
    while True:
        try:
            data, addr = sock.recvfrom(1024)
            msg = data.decode("utf-8", errors="ignore").strip()
            if msg == "DISCOVER_PC_REMOTE":
                reply = json.dumps({
                    "service": "PC_REMOTE_SERVER",
                    "hostname": socket.gethostname(),
                    "tcp_port": TCP_PORT,
                }).encode("utf-8")
                sock.sendto(reply, addr)
            elif msg.startswith("M:"):
                parts = msg[2:].split(",")
                dx = int(float(parts[0]))
                dy = int(float(parts[1]))
                pyautogui.moveRel(dx, dy)
        except Exception:
            pass


def handle_tcp_client(conn, addr):
    buf = b""
    try:
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line_str = line.decode("utf-8", errors="ignore").strip()
                if not line_str:
                    continue
                cmd = json.loads(line_str)
                if cmd.get("action") == "get_clipboard":
                    try:
                        clip_txt = pyperclip.paste()
                    except Exception:
                        clip_txt = ""
                    resp = json.dumps({"ok": True, "clipboard": clip_txt}) + "\n"
                    conn.sendall(resp.encode("utf-8"))
                else:
                    execute_action(cmd)
                    conn.sendall(b'{"ok":true}\n')
    except Exception:
        pass
    finally:
        conn.close()


def tcp_worker():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", TCP_PORT))
    srv.listen(10)
    while True:
        conn, addr = srv.accept()
        threading.Thread(target=handle_tcp_client, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    ips = get_local_ips()
    print("=" * 52)
    print("  PC Remote & Macro Deck Server กำลังทำงาน...")
    print(f"  ชื่อเครื่อง: {socket.gethostname()}")
    print(f"  IP Address: {', '.join(ips)}")
    print(f"  Ports: TCP {TCP_PORT} / UDP {UDP_PORT}")
    print("=" * 52)
    threading.Thread(target=udp_worker, daemon=True).start()
    tcp_worker()