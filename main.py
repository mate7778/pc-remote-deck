import json
import os
import socket
import threading
import time

from kivy.app import App
from kivy.core.text import LabelBase
from kivy.config import Config
if os.path.exists("tahoma.ttf"):
    Config.set("kivy", "default_font", ["Tahoma", "tahoma.ttf", "tahoma.ttf", "tahoma.ttf", "tahoma.ttf"])
    LabelBase.register(name="Roboto", fn_regular="tahoma.ttf", fn_bold="tahoma.ttf")

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.textinput import TextInput

TCP_PORT = 50505
UDP_PORT = 50506

C_CHASSIS = (0.045, 0.050, 0.065, 1)
C_PANEL = (0.075, 0.085, 0.110, 1)
C_KEY_FACE = (0.095, 0.108, 0.140, 1)
C_KEY_DOWN = (0.055, 0.065, 0.085, 1)
C_TEXT_MAIN = (0.95, 0.97, 1.00, 1)
C_TEXT_DIM = (0.56, 0.62, 0.72, 1)

GLOW_COLORS = {
    "cyan": (0.00, 0.78, 1.00, 1),
    "green": (0.10, 0.85, 0.48, 1),
    "amber": (1.00, 0.62, 0.10, 1),
    "violet": (0.68, 0.36, 1.00, 1),
    "crimson": (0.96, 0.24, 0.32, 1),
    "steel": (0.34, 0.40, 0.50, 1),
}

DEFAULT_MACROS = [
    {"label": "VOL -", "sub": "ลดเสียง", "glow": "cyan", "cmd": {"action": "key", "key": "volumedown"}},
    {"label": "MUTE", "sub": "ปิด/เปิดเสียง", "glow": "amber", "cmd": {"action": "key", "key": "volumemute"}},
    {"label": "VOL +", "sub": "เพิ่มเสียง", "glow": "cyan", "cmd": {"action": "key", "key": "volumeup"}},
    {"label": "PREV", "sub": "เพลงก่อนหน้า", "glow": "steel", "cmd": {"action": "key", "key": "prevtrack"}},
    {"label": "PLAY / PAUSE", "sub": "เล่น/หยุดสื่อ", "glow": "green", "cmd": {"action": "key", "key": "playpause"}},
    {"label": "NEXT", "sub": "เพลงถัดไป", "glow": "steel", "cmd": {"action": "key", "key": "nexttrack"}},
    {"label": "ALT + TAB", "sub": "สลับหน้าต่าง", "glow": "violet", "cmd": {"action": "hotkey", "keys": ["alt", "tab"]}},
    {"label": "DESKTOP", "sub": "Win + D", "glow": "violet", "cmd": {"action": "hotkey", "keys": ["win", "d"]}},
    {"label": "TASK MGR", "sub": "จัดการงาน", "glow": "amber", "cmd": {"action": "hotkey", "keys": ["ctrl", "shift", "esc"]}},
    {"label": "CHROME", "sub": "เปิดเบราว์เซอร์", "glow": "green", "cmd": {"action": "launch", "target": "start chrome"}},
    {"label": "TERMINAL", "sub": "PowerShell", "glow": "cyan", "cmd": {"action": "launch", "target": "start powershell"}},
    {"label": "LOCK PC", "sub": "ล็อกหน้าจอ", "glow": "crimson", "cmd": {"action": "system", "mode": "lock"}},
]


def paint_rounded_panel(widget, bg_rgba, border_rgba=None, radius=12):
    with widget.canvas.before:
        Color(*bg_rgba)
        bg_rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(radius)])
        if border_rgba:
            Color(*border_rgba)
            border_line = Line(rounded_rectangle=(widget.x, widget.y, widget.width, widget.height, dp(radius)), width=dp(1.2))
        else:
            border_line = None

    def _sync(inst, *_):
        bg_rect.pos = inst.pos
        bg_rect.size = inst.size
        if border_line is not None:
            border_line.rounded_rectangle = (inst.x, inst.y, inst.width, inst.height, dp(radius))

    widget.bind(pos=_sync, size=_sync)


class StreamDeckKey(ButtonBehavior, BoxLayout):
    def __init__(self, title_txt, sub_txt="", glow_key="cyan", on_press_cb=None, **kwargs):
        super().__init__(orientation="vertical", padding=[dp(6), dp(8), dp(6), dp(8)], spacing=dp(2), **kwargs)
        self.glow_rgba = GLOW_COLORS.get(glow_key, GLOW_COLORS["cyan"])
        self.on_press_cb = on_press_cb

        with self.canvas.before:
            self.c_rim = Color(self.glow_rgba[0], self.glow_rgba[1], self.glow_rgba[2], 0.55)
            self.r_rim = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            self.c_face = Color(*C_KEY_FACE)
            self.r_face = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
            self.c_gloss = Color(1, 1, 1, 0.05)
            self.r_gloss = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
            self.c_bar = Color(*self.glow_rgba)
            self.r_bar = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(2)])

        self.bind(pos=self._update_gfx, size=self._update_gfx)

        self.lbl_title = Label(
            text=title_txt, font_size=dp(13), bold=True, color=C_TEXT_MAIN,
            halign="center", valign="middle"
        )
        self.lbl_title.bind(size=self.lbl_title.setter("text_size"))
        self.add_widget(self.lbl_title)

        if sub_txt:
            self.lbl_sub = Label(
                text=sub_txt, font_size=dp(10), color=self.glow_rgba,
                halign="center", valign="middle", size_hint_y=None, height=dp(16)
            )
            self.lbl_sub.bind(size=self.lbl_sub.setter("text_size"))
            self.add_widget(self.lbl_sub)

    def _update_gfx(self, *_):
        pad = dp(1.8)
        self.r_rim.pos = self.pos
        self.r_rim.size = self.size

        self.r_face.pos = (self.x + pad, self.y + pad)
        self.r_face.size = (max(0, self.width - pad * 2), max(0, self.height - pad * 2))

        self.r_gloss.pos = (self.x + dp(4), self.y + self.height * 0.52)
        self.r_gloss.size = (max(0, self.width - dp(8)), max(0, self.height * 0.43))

        bar_w = self.width * 0.42
        self.r_bar.pos = (self.x + (self.width - bar_w) / 2.0, self.y + dp(4.5))
        self.r_bar.size = (max(0, bar_w), dp(3))

    def on_press(self):
        self.c_face.rgba = C_KEY_DOWN
        self.c_rim.rgba = (self.glow_rgba[0], self.glow_rgba[1], self.glow_rgba[2], 1.0)

    def on_release(self):
        self.c_face.rgba = C_KEY_FACE
        self.c_rim.rgba = (self.glow_rgba[0], self.glow_rgba[1], self.glow_rgba[2], 0.55)
        if self.on_press_cb:
            self.on_press_cb()


def flat_action_btn(text, bg=C_KEY_FACE, fg=C_TEXT_MAIN, font_size=13, **kwargs):
    return Button(
        text=text,
        background_normal="",
        background_color=bg,
        color=fg,
        font_size=dp(font_size),
        bold=True,
        halign="center",
        valign="middle",
        **kwargs
    )


class TouchpadArea(BoxLayout):
    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref
        self.last_pos = None
        self.touch_start_time = 0.0
        self.moved_dist = 0.0
        paint_rounded_panel(self, (0.065, 0.075, 0.098, 1), (0.00, 0.78, 1.00, 0.35), radius=14)

        with self.canvas.after:
            Color(0.00, 0.78, 1.00, 0.12)
            self.grid_lines = [Line(points=[0, 0, 0, 0], width=dp(1)) for _ in range(4)]

        self.bind(pos=self._draw_crosshair, size=self._draw_crosshair)
        self.hint_lbl = Label(
            text="OLED TRACKPAD\nลาก 1 นิ้ว = เลื่อนเมาส์  |  แตะ 1 ครั้ง = คลิกซ้าย",
            font_size=dp(12), color=C_TEXT_DIM, halign="center"
        )
        self.add_widget(self.hint_lbl)

    def _draw_crosshair(self, *_):
        cx, cy = self.center
        self.grid_lines[0].points = [self.x + dp(16), cy, self.right - dp(16), cy]
        self.grid_lines[1].points = [cx, self.y + dp(16), cx, self.top - dp(16)]
        self.grid_lines[2].points = [self.x + dp(16), self.y + self.height * 0.25, self.right - dp(16), self.y + self.height * 0.25]
        self.grid_lines[3].points = [self.x + dp(16), self.y + self.height * 0.75, self.right - dp(16), self.y + self.height * 0.75]

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        touch.grab(self)
        self.last_pos = touch.pos
        self.touch_start_time = time.time()
        self.moved_dist = 0.0
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_move(touch)
        if self.last_pos is not None:
            sens = self.app_ref.mouse_sensitivity
            dx = (touch.x - self.last_pos[0]) * sens
            dy = -(touch.y - self.last_pos[1]) * sens
            self.moved_dist += abs(dx) + abs(dy)
            if abs(dx) >= 1 or abs(dy) >= 1:
                self.app_ref.send_udp_move(int(dx), int(dy))
                self.last_pos = touch.pos
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        dt = time.time() - self.touch_start_time
        if dt < 0.25 and self.moved_dist < 12:
            self.app_ref.send_tcp_cmd({"action": "click", "button": "left"})
        self.last_pos = None
        return True


class PCRemoteApp(App):
    def build(self):
        self.title = "Stream Deck PC Remote"
        Window.clearcolor = C_CHASSIS
        self.cfg_path = os.path.join(self.user_data_dir, "pc_remote_cfg.json")
        self.cfg = self._load_config()
        self.pc_ip = self.cfg.get("pc_ip", "192.168.1.100")
        self.mouse_sensitivity = float(self.cfg.get("sensitivity", 1.6))
        self.macros = self.cfg.get("macros", DEFAULT_MACROS)
        self.edit_macro_mode = False
        self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        paint_rounded_panel(root, C_CHASSIS, radius=0)

        top_bezel = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(74), padding=[dp(8), dp(6)], spacing=dp(4))
        paint_rounded_panel(top_bezel, C_PANEL, (1, 1, 1, 0.08), radius=12)

        conn_bar = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(5))
        self.ip_in = TextInput(
            text=self.pc_ip, hint_text="IP คอมพิวเตอร์", multiline=False, font_size=dp(14),
            background_normal="", background_color=(0.13, 0.15, 0.20, 1), foreground_color=C_TEXT_MAIN,
            cursor_color=GLOW_COLORS["cyan"], padding=[dp(10), dp(8)]
        )
        scan_b = flat_action_btn("สแกน PC", bg=(0.14, 0.22, 0.34, 1), fg=GLOW_COLORS["cyan"], font_size=12, size_hint_x=None, width=dp(78))
        scan_b.bind(on_release=self.discover_pc_server)
        save_ip_b = flat_action_btn("เชื่อมต่อ", bg=(0.10, 0.30, 0.22, 1), fg=GLOW_COLORS["green"], font_size=12, size_hint_x=None, width=dp(78))
        save_ip_b.bind(on_release=self.test_and_save_ip)
        conn_bar.add_widget(self.ip_in)
        conn_bar.add_widget(scan_b)
        conn_bar.add_widget(save_ip_b)
        top_bezel.add_widget(conn_bar)

        self.status_lbl = Label(
            text=f"● READY | TARGET: {self.pc_ip}",
            font_size=dp(11), bold=True, color=GLOW_COLORS["cyan"], size_hint_y=None, height=dp(20)
        )
        top_bezel.add_widget(self.status_lbl)
        root.add_widget(top_bezel)

        self.sm = ScreenManager()
        self.sm.add_widget(self._build_macro_screen())
        self.sm.add_widget(self._build_touchpad_screen())
        self.sm.add_widget(self._build_text_screen())
        root.add_widget(self.sm)

        nav = GridLayout(cols=3, size_hint_y=None, height=dp(48), spacing=dp(6), padding=[dp(2), dp(2)])
        self.nav_btns = {}
        for label, name in [("STREAM DECK", "macro"), ("TRACKPAD", "pad"), ("TEXT / CLIP", "text")]:
            is_def = (name == "macro")
            b = flat_action_btn(
                label,
                bg=(0.12, 0.24, 0.36, 1) if is_def else C_PANEL,
                fg=GLOW_COLORS["cyan"] if is_def else C_TEXT_DIM,
                font_size=12
            )
            b.bind(on_release=lambda inst, n=name: self.switch_tab(n))
            nav.add_widget(b)
            self.nav_btns[name] = b
        root.add_widget(nav)
        return root

    def _load_config(self):
        if os.path.exists(self.cfg_path):
            try:
                with open(self.cfg_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_config(self):
        os.makedirs(self.user_data_dir, exist_ok=True)
        self.cfg["pc_ip"] = self.pc_ip
        self.cfg["sensitivity"] = self.mouse_sensitivity
        self.cfg["macros"] = self.macros
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, ensure_ascii=False, indent=2)

    def switch_tab(self, name):
        self.sm.current = name
        for k, b in self.nav_btns.items():
            if k == name:
                b.background_color = (0.12, 0.24, 0.36, 1)
                b.color = GLOW_COLORS["cyan"]
            else:
                b.background_color = C_PANEL
                b.color = C_TEXT_DIM

    def send_udp_move(self, dx: int, dy: int):
        try:
            ip = self.ip_in.text.strip() or self.pc_ip
            msg = f"M:{dx},{dy}".encode("utf-8")
            self.udp_sock.sendto(msg, (ip, UDP_PORT))
        except Exception:
            pass

    def send_tcp_cmd(self, cmd: dict, on_resp=None):
        ip = self.ip_in.text.strip() or self.pc_ip

        def worker():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(2.5)
                s.connect((ip, TCP_PORT))
                s.sendall((json.dumps(cmd) + "\n").encode("utf-8"))
                raw = s.recv(8192).decode("utf-8", errors="ignore").strip()
                s.close()
                if on_resp and raw:
                    data = json.loads(raw)
                    Clock.schedule_once(lambda dt: on_resp(data), 0)
            except Exception as e:
                Clock.schedule_once(lambda dt: self._set_status(f"● OFFLINE ({ip}): {e}", GLOW_COLORS["crimson"]), 0)

        threading.Thread(target=worker, daemon=True).start()

    def _set_status(self, text, color):
        self.status_lbl.text = text
        self.status_lbl.color = color

    def test_and_save_ip(self, *_):
        self.pc_ip = self.ip_in.text.strip()
        self._save_config()
        self._set_status(f"● CONNECTING TO {self.pc_ip}...", GLOW_COLORS["amber"])
        self.send_tcp_cmd(
            {"action": "get_clipboard"},
            on_resp=lambda res: self._set_status(f"● CONNECTED: {self.pc_ip}", GLOW_COLORS["green"])
        )

    def discover_pc_server(self, *_):
        self._set_status("● SCANNING LAN FOR PC SERVER...", GLOW_COLORS["amber"])

        def worker():
            found = None
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                s.settimeout(2.0)
                s.sendto(b"DISCOVER_PC_REMOTE", ("255.255.255.255", UDP_PORT))
                data, addr = s.recvfrom(1024)
                info = json.loads(data.decode("utf-8", errors="ignore"))
                if info.get("service") == "PC_REMOTE_SERVER":
                    found = (addr[0], info.get("hostname", "PC"))
                s.close()
            except Exception:
                pass

            def update_ui(dt):
                if found:
                    self.pc_ip = found[0]
                    self.ip_in.text = found[0]
                    self._save_config()
                    self._set_status(f"● ONLINE: {found[1]} ({found[0]})", GLOW_COLORS["green"])
                else:
                    self._set_status("● NOT FOUND — กรอก IP คอมพิวเตอร์ด้วยตนเอง", GLOW_COLORS["crimson"])

            Clock.schedule_once(update_ui, 0)

        threading.Thread(target=worker, daemon=True).start()

    def _build_macro_screen(self):
        scr = Screen(name="macro")
        box = BoxLayout(orientation="vertical", spacing=dp(6))

        self.macro_grid = GridLayout(cols=3, spacing=dp(7), padding=[dp(2), dp(2)])
        self.refresh_macro_grid()
        box.add_widget(self.macro_grid)

        ctrl_row = GridLayout(cols=4, size_hint_y=None, height=dp(40), spacing=dp(5))
        self.edit_mode_b = flat_action_btn("แก้ไขปุ่ม: ปิด", bg=C_PANEL, fg=C_TEXT_DIM, font_size=11)
        self.edit_mode_b.bind(on_release=self._toggle_edit_macro_mode)

        sleep_b = flat_action_btn("SLEEP", bg=(0.26, 0.18, 0.08, 1), fg=GLOW_COLORS["amber"], font_size=11)
        sleep_b.bind(on_release=lambda *_: self.send_tcp_cmd({"action": "system", "mode": "sleep"}))

        shut_b = flat_action_btn("SHUTDOWN", bg=(0.28, 0.10, 0.12, 1), fg=GLOW_COLORS["crimson"], font_size=11)
        shut_b.bind(on_release=lambda *_: self.send_tcp_cmd({"action": "system", "mode": "shutdown"}))

        abort_b = flat_action_btn("ABORT", bg=(0.10, 0.26, 0.18, 1), fg=GLOW_COLORS["green"], font_size=11)
        abort_b.bind(on_release=lambda *_: self.send_tcp_cmd({"action": "system", "mode": "abort_shutdown"}))

        ctrl_row.add_widget(self.edit_mode_b)
        ctrl_row.add_widget(sleep_b)
        ctrl_row.add_widget(shut_b)
        ctrl_row.add_widget(abort_b)
        box.add_widget(ctrl_row)

        scr.add_widget(box)
        return scr

    def _toggle_edit_macro_mode(self, *_):
        self.edit_macro_mode = not self.edit_macro_mode
        if self.edit_macro_mode:
            self.edit_mode_b.text = "แก้ไขปุ่ม: เปิด"
            self.edit_mode_b.background_color = (0.28, 0.18, 0.08, 1)
            self.edit_mode_b.color = GLOW_COLORS["amber"]
            self._set_status("● EDIT MODE — แตะที่ปุ่มใดก็ได้เพื่อตั้งค่า", GLOW_COLORS["amber"])
        else:
            self.edit_mode_b.text = "แก้ไขปุ่ม: ปิด"
            self.edit_mode_b.background_color = C_PANEL
            self.edit_mode_b.color = C_TEXT_DIM
            self._set_status(f"● READY | TARGET: {self.pc_ip}", GLOW_COLORS["cyan"])

    def refresh_macro_grid(self):
        self.macro_grid.clear_widgets()
        for idx, m in enumerate(self.macros):
            glow = m.get("glow", "cyan")
            sub = m.get("sub", "")

            def make_cb(i=idx, item=m):
                def _cb():
                    if self.edit_macro_mode:
                        self.open_edit_macro_popup(i)
                    else:
                        self.send_tcp_cmd(item["cmd"])
                        self._set_status(f"● EXEC: {item['label']} ({sub})", GLOW_COLORS.get(glow, GLOW_COLORS["cyan"]))
                return _cb

            key_btn = StreamDeckKey(m["label"], sub, glow_key=glow, on_press_cb=make_cb())
            self.macro_grid.add_widget(key_btn)

    def open_edit_macro_popup(self, idx: int):
        item = self.macros[idx]
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        paint_rounded_panel(box, C_PANEL, radius=10)

        lbl_in = TextInput(text=item.get("label", ""), hint_text="ชื่อบนปุ่ม เช่น DISCORD", multiline=False, font_size=dp(14), size_hint_y=None, height=dp(40))
        sub_in = TextInput(text=item.get("sub", ""), hint_text="คำอธิบายย่อย เช่น เปิดแอปแชต", multiline=False, font_size=dp(13), size_hint_y=None, height=dp(38))

        cur_cmd = item.get("cmd", {})
        cmd_str = ""
        if cur_cmd.get("action") == "launch":
            cmd_str = cur_cmd.get("target", "")
        elif cur_cmd.get("action") == "hotkey":
            cmd_str = "+".join(cur_cmd.get("keys", []))
        elif cur_cmd.get("action") == "key":
            cmd_str = cur_cmd.get("key", "")

        cmd_in = TextInput(
            text=cmd_str,
            hint_text="คำสั่ง: เช่น ctrl+c หรือ start calc หรือ volumedown",
            multiline=False, font_size=dp(13), size_hint_y=None, height=dp(40)
        )

        selected_glow = [item.get("glow", "cyan")]
        color_row = GridLayout(cols=6, size_hint_y=None, height=dp(36), spacing=dp(4))
        for cname, crgba in GLOW_COLORS.items():
            cb = flat_action_btn("●", bg=C_KEY_FACE, fg=crgba, font_size=18)
            cb.bind(on_release=lambda inst, cn=cname: selected_glow.__setitem__(0, cn))
            color_row.add_widget(cb)

        box.add_widget(Label(text="ชื่อปุ่ม & คำอธิบาย:", font_size=dp(12), color=C_TEXT_DIM, size_hint_y=None, height=dp(20)))
        box.add_widget(lbl_in)
        box.add_widget(sub_in)
        box.add_widget(Label(text="คำสั่ง (คีย์ลัดใส่ + เช่น alt+f4 หรือคำสั่งรันโปรแกรม):", font_size=dp(11), color=C_TEXT_DIM, size_hint_y=None, height=dp(20)))
        box.add_widget(cmd_in)
        box.add_widget(Label(text="เลือกสีไฟขอบปุ่ม OLED:", font_size=dp(11), color=C_TEXT_DIM, size_hint_y=None, height=dp(20)))
        box.add_widget(color_row)

        pop = Popup(title=f"ตั้งค่าปุ่ม Stream Deck #{idx+1}", content=box, size_hint=(0.90, 0.76))

        def save_key(*_):
            raw_c = cmd_in.text.strip()
            if "+" in raw_c:
                keys = [k.strip().lower() for k in raw_c.split("+") if k.strip()]
                new_cmd = {"action": "hotkey", "keys": keys}
            elif " " in raw_c or "." in raw_c or "\\" in raw_c or "/" in raw_c:
                new_cmd = {"action": "launch", "target": raw_c}
            elif raw_c:
                new_cmd = {"action": "key", "key": raw_c.lower()}
            else:
                new_cmd = cur_cmd

            self.macros[idx] = {
                "label": lbl_in.text.strip() or f"KEY {idx+1}",
                "sub": sub_in.text.strip(),
                "glow": selected_glow[0],
                "cmd": new_cmd,
            }
            self._save_config()
            self.refresh_macro_grid()
            pop.dismiss()

        act_row = GridLayout(cols=2, size_hint_y=None, height=dp(42), spacing=dp(6))
        ok_b = flat_action_btn("บันทึกปุ่ม", bg=(0.10, 0.30, 0.22, 1), fg=GLOW_COLORS["green"])
        ok_b.bind(on_release=save_key)
        cancel_b = flat_action_btn("ยกเลิก", bg=(0.28, 0.10, 0.12, 1), fg=GLOW_COLORS["crimson"])
        cancel_b.bind(on_release=pop.dismiss)
        act_row.add_widget(ok_b)
        act_row.add_widget(cancel_b)
        box.add_widget(act_row)
        pop.open()

    def _build_touchpad_screen(self):
        scr = Screen(name="pad")
        box = BoxLayout(orientation="vertical", spacing=dp(6))

        pad_row = BoxLayout(spacing=dp(6))
        pad_row.add_widget(TouchpadArea(self))

        scroll_col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(58), spacing=dp(6))
        up_b = StreamDeckKey("▲", "ขึ้น", glow_key="cyan", on_press_cb=lambda: self.send_tcp_cmd({"action": "scroll", "dy": 320}))
        dn_b = StreamDeckKey("▼", "ลง", glow_key="cyan", on_press_cb=lambda: self.send_tcp_cmd({"action": "scroll", "dy": -320}))
        scroll_col.add_widget(up_b)
        scroll_col.add_widget(dn_b)
        pad_row.add_widget(scroll_col)
        box.add_widget(pad_row)

        mouse_btns = GridLayout(cols=3, size_hint_y=None, height=dp(58), spacing=dp(6))
        mouse_btns.add_widget(StreamDeckKey("L-CLICK", "คลิกซ้าย", glow_key="cyan", on_press_cb=lambda: self.send_tcp_cmd({"action": "click", "button": "left"})))
        mouse_btns.add_widget(StreamDeckKey("DOUBLE", "ดับเบิลคลิก", glow_key="violet", on_press_cb=lambda: self.send_tcp_cmd({"action": "double_click"})))
        mouse_btns.add_widget(StreamDeckKey("R-CLICK", "คลิกขวา", glow_key="amber", on_press_cb=lambda: self.send_tcp_cmd({"action": "click", "button": "right"})))
        box.add_widget(mouse_btns)

        nav_keys = GridLayout(cols=4, size_hint_y=None, height=dp(42), spacing=dp(5))
        for k_lbl, k_name in [("ESC", "esc"), ("ENTER", "enter"), ("BKSP", "backspace"), ("SPACE", "space")]:
            kb = flat_action_btn(k_lbl, bg=C_PANEL, fg=C_TEXT_MAIN, font_size=12)
            kb.bind(on_release=lambda inst, kn=k_name: self.send_tcp_cmd({"action": "key", "key": kn}))
            nav_keys.add_widget(kb)
        box.add_widget(nav_keys)

        scr.add_widget(box)
        return scr

    def _build_text_screen(self):
        scr = Screen(name="text")
        box = BoxLayout(orientation="vertical", spacing=dp(6))

        self.txt_box = TextInput(
            hint_text="พิมพ์ข้อความภาษาไทย/อังกฤษ หรือคำสั่ง Terminal เพื่อส่งเข้า PC...",
            font_size=dp(15), background_normal="", background_color=(0.11, 0.13, 0.17, 1),
            foreground_color=C_TEXT_MAIN, cursor_color=GLOW_COLORS["cyan"], padding=[dp(10), dp(10)]
        )
        box.add_widget(self.txt_box)

        row1 = GridLayout(cols=2, size_hint_y=None, height=dp(58), spacing=dp(6))
        row1.add_widget(StreamDeckKey("TYPE TO PC", "พิมพ์ลงจอทันที", glow_key="green", on_press_cb=self.send_type_text))
        row1.add_widget(StreamDeckKey("PUSH CLIP", "ส่งเข้า Clipboard PC", glow_key="cyan", on_press_cb=self.send_to_pc_clipboard))
        box.add_widget(row1)

        row2 = GridLayout(cols=2, size_hint_y=None, height=dp(58), spacing=dp(6))
        row2.add_widget(StreamDeckKey("PULL CLIP", "ดึงจาก PC เข้ามือถือ", glow_key="amber", on_press_cb=self.pull_from_pc_clipboard))
        row2.add_widget(StreamDeckKey("CLEAR", "ล้างข้อความ", glow_key="crimson", on_press_cb=lambda: setattr(self.txt_box, "text", "")))
        box.add_widget(row2)

        scr.add_widget(box)
        return scr

    def send_type_text(self):
        txt = self.txt_box.text
        if txt:
            self.send_tcp_cmd({"action": "type_text", "text": txt})
            self._set_status("● SENT TEXT TO PC", GLOW_COLORS["green"])

    def send_to_pc_clipboard(self):
        txt = self.txt_box.text
        if txt:
            self.send_tcp_cmd({"action": "set_clipboard", "text": txt})
            self._set_status("● COPIED TO PC CLIPBOARD", GLOW_COLORS["cyan"])

    def pull_from_pc_clipboard(self):
        def on_got(data):
            clip = data.get("clipboard", "")
            self.txt_box.text = clip
            if clip:
                Clipboard.copy(clip)
            self._set_status("● PULLED CLIPBOARD FROM PC", GLOW_COLORS["amber"])

        self.send_tcp_cmd({"action": "get_clipboard"}, on_resp=on_got)


if __name__ == "__main__":
    PCRemoteApp().run()