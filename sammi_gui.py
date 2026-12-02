"""
sammi_gui.py -- SAMMI Milestone 11 (2026-11-25): the DESKTOP APP (GUI, system tray, Windows startup).

How to run (from this folder):
    pythonw sammi_gui.py              the desktop window (no console window; recommended)
    python sammi_gui.py               the same, attached to the current terminal (diagnostics appear there)
    python sammi_gui.py --startup-setup on | off | status     start with Windows (needs an exact typed YES)
    python sammi_gui.py --quit        ask a running SAMMI desktop app to quit
The terminal program (python main.py) and the M10 console runtime (python sammi_runtime.py) are unchanged.

What it is (D11-1 .. D11-15, see PROGRESS.md "M11"):
  * PySide6 + Qt Quick. The window is the approved M11 mockup (gui/qml, Concept B "Reactor" with Concept A's
    conversation section); fonts are bundled in gui/fonts; the window makes no network request.
  * It HOSTS the unchanged SammiRuntime (sammi_runtime.py) on a worker thread through the GUI bridge
    (sammi_gui_bridge.py): same state model, same single-instance lock (so the console runtime and the desktop app
    never run at the same time), same bounded microphone retries, same shutdown order, same diagnostics log.
  * The close button hides the window to the tray (D11-12). A second start brings the running window to the front
    (D11-15). Quit from the tray menu, from Settings, by typing exit, or with --quit.
  * Screen lock pauses listening and unlock resumes it, only if the lock paused it (D11-8).
  * Windows startup: one HKCU Run value written only after a typed YES (sammi_startup.py, D11-4); at sign-in the app
    starts hidden in the tray and starts listening after about 20 s.
  * Taskbar (Dexter plan Phase A, 2026-11-27): the app sets SAMMI's own identity "SAMMI.Desktop" (sammi_shortcut.py),
    the same one carried by the SAMMI.lnk shortcut, so the taskbar shows SAMMI (not Python) and a pin keeps working.
  * "This PC" monitoring: built-in Windows functions, every 2 s only while the window is visible (sammi_sysmon.py).
Console note: the accepted wake listener refuses to start without an interactive console (wake.py, unchanged). When
started without one (pythonw, Windows startup), this script restarts itself once with python.exe and a HIDDEN console
(CREATE_NO_WINDOW), so wake listening works and no console window ever appears. Its stop key is the window's Mute
button (the interface's stop check), not the hidden console.
"""

import argparse
import ctypes
import os
import random
import signal
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
QML_MAIN = APP_DIR / "gui" / "qml" / "Main.qml"
FONT_DIR = APP_DIR / "gui" / "fonts"
GUI_MUTEX = "Local\\SAMMI.Desktop.SingleInstance.v1"
STARTUP_DELAY_SECONDS = 20
QUIT_WAIT_SECONDS = 10.0
CHILD_FLAG = "--hidden-console-child"

WM_QUERYENDSESSION, WM_ENDSESSION, WM_WTSSESSION_CHANGE = 0x0011, 0x0016, 0x02B1
WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 0x7, 0x8
ENDSESSION_LOGOFF = 0x80000000

TRAY_COLORS = {"listening": (59, 227, 255), "speaking": (120, 246, 255), "working": (180, 145, 255),
               "muted": (128, 140, 168), "recovering": (255, 190, 92)}


def parse_args(argv):
    p = argparse.ArgumentParser(prog="sammi_gui.py", description="SAMMI desktop app")
    p.add_argument("--startup", action="store_true", help="started by Windows at sign-in (tray only, delayed start)")
    p.add_argument("--startup-setup", nargs="?", const="status", choices=["on", "off", "status"],
                   help="start SAMMI with Windows: on | off | status (a change needs a typed YES)")
    p.add_argument("--quit", action="store_true", help="ask a running SAMMI desktop app to quit")
    p.add_argument(CHILD_FLAG, action="store_true", help=argparse.SUPPRESS)
    return p.parse_args(argv)


def _console_python():
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return candidate
    return exe


def _needs_hidden_console(args):
    if sys.platform != "win32" or getattr(args, "hidden_console_child", False):
        return False
    try:
        return not (sys.stdin and sys.stdin.isatty())
    except Exception:  # noqa: BLE001
        return True


def _relaunch_with_hidden_console(argv):
    """Start this script again with python.exe and a hidden console (wake listening needs a console; no window)."""
    cmd = [str(_console_python()), str(Path(__file__).resolve()), *argv, CHILD_FLAG]
    subprocess.Popen(cmd, cwd=str(APP_DIR), creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
    return 0


def _session_id():
    try:
        sid = ctypes.c_uint32()
        if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
            return int(sid.value)
    except Exception:  # noqa: BLE001
        pass
    return 0


def server_name():
    return f"SAMMI.Desktop.v1.s{_session_id()}"


# ---------------------------------------------------------------------------------------------------- the app
def run_app(args):
    from PySide6.QtCore import (QAbstractNativeEventFilter, QObject, Property, Qt, QTimer, QUrl, Signal, Slot)
    from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QImage, QPainter, QPixmap,
                               QRadialGradient, QWindow)
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickImageProvider
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    import time
    import webbrowser

    import dexter_gui
    import dexter_state
    import gmail_send
    import local_tts
    import sammi_gui_bridge as gb
    import sammi_runtime as rt
    import sammi_shortcut
    import sammi_startup
    import sammi_sysmon
    import wake

    # Dexter plan Phase A: SAMMI's own taskbar identity (icon, name, a pin that works), before any window exists
    sammi_shortcut.set_process_app_id()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SAMMI")
    app.setApplicationDisplayName("SAMMI")
    app.setQuitOnLastWindowClosed(False)

    # ---- single instance: a second start brings the running window to the front (D11-15) --------------------------
    gui_lock = rt.InstanceLock(name=GUI_MUTEX)
    try:
        owned = gui_lock.acquire()
    except rt.LockError:
        owned = True  # cannot check: the runtime's own lock still prevents two runtimes
    if not owned:
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(ctypes.c_uint32(0xFFFFFFFF).value)  # ASFW_ANY
        except Exception:  # noqa: BLE001
            pass
        sock = QLocalSocket()
        command = b"QUIT\n" if args.quit else b"SHOW\n"
        for _ in range(25):
            sock.connectToServer(server_name())
            if sock.waitForConnected(200):
                sock.write(command)
                sock.flush()
                sock.waitForBytesWritten(1000)
                sock.disconnectFromServer()
                print("SAMMI is already running: " + ("asked it to quit." if args.quit else "brought it to the front."))
                return 0
        print("SAMMI seems to be starting or stopping; try again in a few seconds.")
        return 0
    if args.quit:
        gui_lock.release()
        print("SAMMI is not running.")
        return 0

    # ---- fonts (bundled; no network) -------------------------------------------------------------------------------
    for font_file in sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(font_file))
    app.setFont(QFont("Manrope", 10))

    bridge = gb.GuiBridge()
    host = gb.RuntimeHost(bridge)
    prefs = gb.GuiPrefs()
    monitor = sammi_sysmon.SystemMonitor()

    class GrainProvider(QQuickImageProvider):
        """The mockup's film grain, generated in memory (no file, no network)."""

        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Image)
            rnd = random.Random(7)
            self._img = QImage(180, 180, QImage.Format.Format_ARGB32)
            for y in range(180):
                for x in range(180):
                    v = rnd.randint(0, 255)
                    self._img.setPixel(x, y, (0xFF << 24) | (v << 16) | (v << 8) | v)

        def requestImage(self, image_id, size, requested_size):  # noqa: N802 (Qt API name)
            return self._img

    def orb_icon(visual):
        r, g, b = TRAY_COLORS.get(visual, TRAY_COLORS["muted"])
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        glow = QRadialGradient(32, 32, 32)
        glow.setColorAt(0.55, QColor(r, g, b, 120))
        glow.setColorAt(1.0, QColor(r, g, b, 0))
        p.setBrush(glow)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(0, 0, 64, 64)
        body = QRadialGradient(24, 22, 30)
        body.setColorAt(0.0, QColor(255, 255, 255))
        body.setColorAt(0.32, QColor(r, g, b))
        body.setColorAt(0.85, QColor(26, 42, 106))
        p.setBrush(body)
        p.drawEllipse(10, 10, 44, 44)
        p.end()
        return QIcon(pm)

    icons = {v: orb_icon(v) for v in TRAY_COLORS}

    class Backend(QObject):
        viewChanged = Signal()
        sysChanged = Signal()
        voiceOnChanged = Signal()
        startupStateChanged = Signal()
        reducedMotionChanged = Signal()
        monitoringChanged = Signal()
        messageAdded = Signal("QVariantMap")
        activityAdded = Signal("QVariantMap")
        requestOpened = Signal("QVariantMap")
        requestClosed = Signal(int)
        decisionAdded = Signal("QVariantMap")
        showPage = Signal(str)
        focusInput = Signal()
        chipsChanged = Signal()
        dexterChanged = Signal()
        lastLinkChanged = Signal()
        _incoming = Signal(str, object)

        def __init__(self):
            super().__init__()
            self._view = bridge.view()
            self._sys = {}
            self._voice = True
            self._startup = "off"
            self._quitting = False
            self._hide_hint_shown = False
            self._ended_session = False
            self.window = None
            # Dexter plan Phase H (2026-11-27)
            self._chips = []
            self._dexter = {}
            self._last_link = ""
            self._gmail = {"value": False, "at": -1e9}
            self._incoming.connect(self._dispatch, Qt.ConnectionType.QueuedConnection)
            bridge.set_listener(lambda event, payload: self._incoming.emit(event, payload))
            self.refresh_startup()
            self.refresh_dexter()

        # -- properties for QML ----------------------------------------------------------------------------------
        def _get_view(self):
            return self._view

        def _get_sys(self):
            return self._sys

        def _get_voice(self):
            return self._voice

        def _get_startup(self):
            return self._startup

        def _get_reduced(self):
            return prefs.get("reduced_motion")

        def _get_monitoring(self):
            return prefs.get("monitoring")

        def _get_chips(self):
            return self._chips

        def _get_dexter(self):
            return self._dexter

        def _get_last_link(self):
            return self._last_link

        def _get_chat_mode(self):
            return bool(self._dexter.get("chat_mode"))

        chips = Property("QVariantList", _get_chips, notify=chipsChanged)
        dexter = Property("QVariantMap", _get_dexter, notify=dexterChanged)
        lastLink = Property(str, _get_last_link, notify=lastLinkChanged)
        chatMode = Property(bool, _get_chat_mode, notify=dexterChanged)
        view = Property("QVariantMap", _get_view, notify=viewChanged)
        sys = Property("QVariantMap", _get_sys, notify=sysChanged)
        voiceOn = Property(bool, _get_voice, notify=voiceOnChanged)
        startupState = Property(str, _get_startup, notify=startupStateChanged)
        reducedMotion = Property(bool, _get_reduced, notify=reducedMotionChanged)
        monitoring = Property(bool, _get_monitoring, notify=monitoringChanged)

        # -- bridge events (always on the GUI thread here) ---------------------------------------------------------
        @Slot(str, object)
        def _dispatch(self, event, payload):
            if event == "view":
                self._view = dict(payload)
                self.viewChanged.emit()
                self.refresh_voice()
                tray_update()
                self.refresh_chips()
            elif event == "message":
                message = dict(payload)
                self.messageAdded.emit(message)
                self.refresh_voice()
                if message.get("role") == "sammi" and message.get("tag") == "screen":
                    link = dexter_gui.link_in(message.get("text"))  # only SAMMI's own Source / YouTube lines
                    if link and link != self._last_link:
                        self._last_link = link
                        self.lastLinkChanged.emit()
                text = str(message.get("text") or "")
                if message.get("role") == "sammi" and (text.startswith("Reminder: ") or text.startswith("Time's up!")
                                                        or text.startswith("While I was off")):
                    if not win.isVisible() and tray.isVisible():  # Phase G: a Windows notification when hidden
                        tray.showMessage("SAMMI reminder", text[:200], icons.get("listening"), 8000)
                if message.get("role") == "sammi" and text.startswith(("Okay, style", "Okay, tips", "Okay, I will give",
                                                                       "Okay, no morning", "Got it. Your city")):
                    self.refresh_dexter()
            elif event == "activity":
                self.activityAdded.emit(dict(payload))
            elif event == "decision":
                self.decisionAdded.emit(dict(payload))
            elif event == "request":
                card = dict(payload)
                self.requestOpened.emit(card)
                if card.get("card") != "command":
                    show_window()  # a question needs Umer: never leave it hidden in the tray
                    if self.window is not None:
                        app.alert(self.window, 0)
            elif event == "request_closed":
                self.requestClosed.emit(int(payload.get("id", 0)))
            elif event == "finished":
                runtime_finished(payload.get("exit_code"), payload.get("reason"))

        def refresh_voice(self):
            core = sys.modules.get("sammi_core")
            voice = bool(getattr(core, "voice_on", True)) if core is not None else True
            if voice != self._voice:
                self._voice = voice
                self.voiceOnChanged.emit()

        def refresh_dexter(self):
            try:
                self._dexter = dexter_gui.dexter_settings(dexter_state.DexterState())
            except Exception:  # noqa: BLE001
                self._dexter = {}
            bridge.resume_after_typing = not self._dexter.get("chat_mode")  # Chat mode: listening stays off
            self.dexterChanged.emit()

        def refresh_chips(self):
            now = time.monotonic()
            if now - self._gmail["at"] > 60:  # Credential Manager is read at most once a minute
                try:
                    self._gmail["value"] = bool(gmail_send.is_connected())
                except Exception:  # noqa: BLE001
                    self._gmail["value"] = False
                self._gmail["at"] = now
            try:
                voice = ("Jenny" if local_tts.ready() else "Edge") if self._voice else ""
            except Exception:  # noqa: BLE001
                voice = "Edge" if self._voice else ""
            word = self._sys.get("internet") if isinstance(self._sys, dict) else None
            internet = True if word == "Online" else False if word in ("Offline", "Local only", "Limited") else None
            chips = dexter_gui.status_chips(self._view, bool(os.getenv("GEMINI_API_KEY")), self._gmail["value"], voice,
                                            internet)
            if chips != self._chips:
                self._chips = chips
                self.chipsChanged.emit()

        def refresh_startup(self):
            try:
                state = sammi_startup.status()[0]
            except sammi_startup.StartupError:
                state = "unavailable"
            if state != self._startup:
                self._startup = state
                self.startupStateChanged.emit()

        # -- slots for QML ------------------------------------------------------------------------------------------
        @Slot(str, result=bool)
        def submit(self, text):
            accepted, _note = bridge.submit_text(text)
            return accepted or _note == "mic"

        @Slot()
        def typingStarted(self):
            bridge.pause_for_typing()  # HANDOFF 49: listening comes back by itself after the typed command

        @Slot()
        def mute(self):
            bridge.request_mute()

        @Slot()
        def listen(self):
            bridge.request_listen()

        @Slot()
        def stopReply(self):
            """2026-12-02: the Stop button / Esc: SAMMI stops speaking at once and skips the rest of this command
            (the same flag as a spoken "stop"; nothing is undone, the text already shown stays)."""
            import barge_in
            barge_in.request()

        @Slot(int, result=bool)
        def markShown(self, request_id):
            return bridge.mark_shown(request_id)

        @Slot(int, str, result=bool)
        def answerChoice(self, request_id, choice):
            return bridge.answer_choice(request_id, choice)

        @Slot(int, str, result=bool)
        def answerTyped(self, request_id, text):
            return bridge.answer_typed(request_id, text)

        @Slot(int, result=bool)
        def cancelRequest(self, request_id):
            return bridge.cancel_request(request_id)

        @Slot(str)
        def quickAction(self, name):
            command = {"screenshot": "/screenshot", "volume": "/volume", "drafts": "/drafts"}.get(name)
            if command:
                bridge.submit_text(command)

        # -- Dexter plan Phase H (2026-11-27) --------------------------------------------------------------------------
        @Slot()
        def tapToTalk(self):
            """Speak a command without "Hey SAMMI": wake's own follow-up window (6 s) is armed, then listening starts
            the normal way (/wake on through the bridge, typed-only rule unchanged). The core then says "Go ahead"."""
            wake._follow_up["at"] = time.monotonic()
            wake._follow_up["talk"] = True
            state = self._view.get("rt") or bridge.state
            if state in ("LISTENING", "RECOVERING"):
                bridge.request_mute()
                tries = {"n": 0}

                def again():
                    tries["n"] += 1
                    if not bridge.request_listen() and tries["n"] < 30:
                        QTimer.singleShot(100, again)
                QTimer.singleShot(100, again)
            elif not bridge.request_listen():
                wake._follow_up.pop("talk", None)

        @Slot(bool)
        def setChatMode(self, on):
            """Chat mode = type only: SAMMI stops listening and speaking. Voice mode = listening + voice back on."""
            dexter_state.DexterState().set("chat_mode", bool(on))
            self.refresh_dexter()
            bridge.resume_after_typing = not on
            # HANDOFF 49: an exact /voice off|on, never the /voice toggle: two quick clicks (Chat, then Voice) once left
            # "Voice replies OFF" in Voice mode, because the toggle queued by the first click ran after the second check.
            if on:
                bridge.request_mute()
                bridge.submit_text("/voice off", internal=True)
            else:
                bridge.submit_text("/voice on", internal=True)
                if not bridge.keep_listening():
                    bridge.request_listen()

        @Slot(result=bool)
        def openLastLink(self):
            """Open the last link SAMMI itself showed (a news source or a YouTube page), after checking it again."""
            link = dexter_gui.link_in(f"  Source: x  {self._last_link}") if self._last_link else None
            if not link:
                return False
            try:
                return bool(webbrowser.open(link))
            except Exception:  # noqa: BLE001
                return False

        @Slot(str)
        def setStyle(self, name):
            command = dexter_gui.style_command(name)
            if command:
                bridge.submit_text(command)

        @Slot()
        def hideWindow(self):
            hide_window()

        @Slot()
        def quitApp(self):
            quit_app()

        @Slot(bool)
        def setMonitoring(self, on):
            prefs.set("monitoring", bool(on))
            self.monitoringChanged.emit()
            update_monitor_timer()

        @Slot(bool)
        def setReducedMotion(self, on):
            prefs.set("reduced_motion", bool(on))
            self.reducedMotionChanged.emit()

        @Slot(bool)
        def requestStartup(self, on):
            self.refresh_startup()
            if on:
                question = ("Start SAMMI when you sign in to Windows? It starts hidden in the tray and listens for "
                            "“Hey SAMMI” after about 20 seconds.")
                details = ("Adds ONE value for your Windows account only (no administrator rights):\n"
                           f"HKEY_CURRENT_USER\\{sammi_startup.RUN_KEY}\nvalue '{sammi_startup.VALUE_NAME}' = "
                           f"{sammi_startup.command_line()}")
            else:
                question = "Stop starting SAMMI when you sign in to Windows?"
                details = (f"Removes the value '{sammi_startup.VALUE_NAME}' from HKEY_CURRENT_USER\\"
                           f"{sammi_startup.RUN_KEY}. Nothing else changes.")

            def apply():
                try:
                    if on:
                        sammi_startup.enable()
                    else:
                        sammi_startup.disable()
                except sammi_startup.StartupError:
                    pass
                self.refresh_startup()
            bridge.open_local_confirm(question, apply, details)

    backend = Backend()

    engine = QQmlApplicationEngine()
    engine.addImageProvider("sammi", GrainProvider())
    engine.rootContext().setContextProperty("sammi", backend)
    engine.load(QUrl.fromLocalFile(str(QML_MAIN)))
    if not engine.rootObjects():
        print("SAMMI: the window could not be loaded (see the messages above).", file=sys.stderr)
        gui_lock.release()
        return 1
    win = engine.rootObjects()[0]
    backend.window = win
    win.setIcon(icons["listening"])

    screen = app.primaryScreen().availableGeometry()
    w = min(1440, int(screen.width() * 0.9))
    h = int(w * 900 / 1440)
    if h > screen.height() * 0.9:
        h = int(screen.height() * 0.9)
        w = int(h * 1440 / 900)
    win.resize(w, h)
    win.setPosition(screen.x() + (screen.width() - w) // 2, screen.y() + (screen.height() - h) // 2)

    def hwnd():
        try:
            return int(win.winId())
        except Exception:  # noqa: BLE001
            return 0

    def dark_title_bar():
        try:
            dwm = ctypes.windll.dwmapi
            on = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(hwnd(), 20, ctypes.byref(on), 4)  # DWMWA_USE_IMMERSIVE_DARK_MODE
            caption = ctypes.c_uint32(0x00110603)  # #030611 as COLORREF (0x00BBGGRR)
            dwm.DwmSetWindowAttribute(hwnd(), 35, ctypes.byref(caption), 4)  # DWMWA_CAPTION_COLOR (Windows 11)
        except Exception:  # noqa: BLE001
            pass

    # ---- tray (D11-12) -----------------------------------------------------------------------------------------
    tray = QSystemTrayIcon(icons["listening"])
    menu = QMenu()
    menu.setStyleSheet(
        "QMenu{background:#060D22;color:#EAF0FF;border:1px solid rgba(170,200,255,0.22);border-radius:10px;padding:6px;"
        "font-family:'Manrope';font-size:10pt}"
        "QMenu::item{padding:8px 26px 8px 14px;border-radius:7px}"
        "QMenu::item:selected{background:rgba(59,227,255,0.14);color:#FFFFFF}"
        "QMenu::item:disabled{color:#7E8AB0;font-family:'Chakra Petch';font-size:9pt}"
        "QMenu::separator{height:1px;background:rgba(170,200,255,0.13);margin:6px 8px}")
    act_state = menu.addAction("SAMMI")
    act_state.setEnabled(False)
    menu.addSeparator()
    act_show = menu.addAction("Show SAMMI")
    act_mute = menu.addAction("Mute")
    act_settings = menu.addAction("Settings")
    menu.addSeparator()
    act_quit = menu.addAction("Quit SAMMI")
    tray.setContextMenu(menu)

    def tray_update():
        view = backend._view
        visual = view.get("visual", "muted")
        tray.setIcon(icons.get(visual, icons["muted"]))
        win.setIcon(icons.get(visual, icons["muted"]))
        label = view.get("label", "")
        tray.setToolTip(f"SAMMI — {label.title()}\n{view.get('hint', '')}")
        act_state.setText(f"SAMMI · {label}")
        mode = view.get("mute_mode")
        act_mute.setText("Listen" if mode == "listen" else "Mute")
        act_mute.setEnabled(mode in ("mute", "listen"))

    def on_tray_mute():
        if backend._view.get("mute_mode") == "listen":
            bridge.request_listen()
        else:
            bridge.request_mute()

    act_show.triggered.connect(lambda: show_window())
    act_mute.triggered.connect(on_tray_mute)
    act_settings.triggered.connect(lambda: (show_window(), backend.showPage.emit("settings")))
    act_quit.triggered.connect(lambda: quit_app())
    tray.activated.connect(lambda reason: show_window() if reason in (
        QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)

    # ---- window show / hide ------------------------------------------------------------------------------------
    def show_window():
        if backend._quitting:
            return
        if win.visibility() == QWindow.Visibility.Minimized:
            win.showNormal()
        else:
            win.show()
        win.raise_()
        win.requestActivate()
        try:
            ctypes.windll.user32.SetForegroundWindow(hwnd())
        except Exception:  # noqa: BLE001
            pass
        update_monitor_timer()

    def hide_window():
        bridge.cancel_open_question()  # closing means CANCEL: a question is never left behind a hidden window
        win.hide()
        update_monitor_timer()
        if not backend._hide_hint_shown and tray.isVisible():
            backend._hide_hint_shown = True
            tray.showMessage("SAMMI is still running", "SAMMI keeps listening from the tray. Right-click the orb for "
                             "the menu, or Quit there.", icons.get(backend._view.get("visual", "muted")), 4000)

    # ---- This PC monitoring: every 2 s, only while the window is visible ----------------------------------------
    sys_timer = QTimer()
    sys_timer.setInterval(2000)

    def sample():
        backend._sys = monitor.sample()
        backend.sysChanged.emit()

    sys_timer.timeout.connect(sample)

    def update_monitor_timer(*_args):
        visible = win.isVisible() and win.visibility() not in (QWindow.Visibility.Minimized, QWindow.Visibility.Hidden)
        if visible and prefs.get("monitoring") and not backend._quitting:
            if not sys_timer.isActive():
                sample()
                sys_timer.start()
        else:
            sys_timer.stop()

    win.visibilityChanged.connect(update_monitor_timer)

    # ---- screen lock (D11-8) and Windows session end ------------------------------------------------------------
    class NativeFilter(QAbstractNativeEventFilter):
        def nativeEventFilter(self, event_type, message):  # noqa: N802 (Qt API name)
            try:
                if bytes(event_type) != b"windows_generic_MSG":
                    return False, 0
                from ctypes import wintypes
                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_WTSSESSION_CHANGE:
                    if msg.wParam == WTS_SESSION_LOCK:
                        bridge.on_session_lock()
                    elif msg.wParam == WTS_SESSION_UNLOCK:
                        bridge.on_session_unlock()
                elif msg.message in (WM_QUERYENDSESSION, WM_ENDSESSION) and not backend._ended_session:
                    if msg.message == WM_QUERYENDSESSION or msg.wParam:
                        backend._ended_session = True
                        host.session_ending("LOGOFF" if (msg.lParam or 0) & ENDSESSION_LOGOFF else "SHUTDOWN")
            except Exception:  # noqa: BLE001  a native message is never allowed to break the window
                pass
            return False, 0

    native_filter = NativeFilter()
    app.installNativeEventFilter(native_filter)
    wts_registered = False
    try:
        wts_registered = bool(ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd(), 0))  # this session
    except Exception:  # noqa: BLE001
        wts_registered = False

    # ---- quitting -------------------------------------------------------------------------------------------------
    def quit_app():
        if backend._quitting:
            return
        backend._quitting = True
        sys_timer.stop()
        bridge.cancel_open_question()
        win.hide()
        tray.hide()
        host.stop(timeout=QUIT_WAIT_SECONDS)  # the runtime ends listening, closes the session, releases its lock
        finish()

    def finish():
        if wts_registered:
            try:
                ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(hwnd())
            except Exception:  # noqa: BLE001
                pass
        server.close()
        gui_lock.release()
        app.quit()

    def runtime_finished(exit_code, reason):
        if backend._quitting:
            return
        if reason == "USER_EXIT":  # Umer typed exit: the whole app closes, like the terminal program
            backend._quitting = True
            sys_timer.stop()
            win.hide()
            tray.hide()
            finish()
            return
        show_window()  # the runtime stopped for another reason (for example already running): show why

    # ---- the local control channel (second start, --quit); this Windows user only ----------------------------------
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    QLocalServer.removeServer(server_name())
    server.listen(server_name())

    def on_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is None:
                return
            # the command is a few bytes that may already have arrived: read them now (a readyRead connected later
            # would never fire for data that is already buffered)
            if conn.bytesAvailable() == 0:
                conn.waitForReadyRead(1000)
            data = bytes(conn.read(16)).strip().upper()
            conn.disconnectFromServer()
            conn.deleteLater()
            if data == b"SHOW":
                show_window()
            elif data == b"QUIT":
                QTimer.singleShot(0, quit_app)

    server.newConnection.connect(on_connection)

    # Ctrl+C in a terminal quits cleanly (Python sees the signal while this timer runs)
    signal.signal(signal.SIGINT, lambda *_a: QTimer.singleShot(0, quit_app))
    tick = QTimer()
    tick.start(250)
    tick.timeout.connect(lambda: None)

    tray.show()
    tray_update()
    dark_title_bar()
    # Dexter plan Phase H: the status chips refresh every 3 s (cheap: no network; Gmail state at most once a minute)
    chips_timer = QTimer()
    chips_timer.setInterval(3000)
    chips_timer.timeout.connect(backend.refresh_chips)
    chips_timer.start()
    backend.refresh_chips()
    app._sammi_chips_timer = chips_timer  # keep a reference

    if args.startup:
        remaining = {"s": STARTUP_DELAY_SECONDS}
        bridge.set_starting_delay(remaining["s"])
        countdown = QTimer()
        countdown.setInterval(1000)

        def count():
            remaining["s"] -= 1
            if remaining["s"] <= 0:
                countdown.stop()
                bridge.set_starting_delay(0)
                host.start()
            else:
                bridge.set_starting_delay(remaining["s"])
        countdown.timeout.connect(count)
        countdown.start()
        app._sammi_countdown = countdown  # keep a reference
    else:
        show_window()
        host.start()

    code = app.exec()
    return code


def _fatal(text):
    """A start-up failure must never be silent: the hidden-console app has no visible console, so show a message box
    (and also print it for a terminal). The text is fixed wording plus an error TYPE name only."""
    print(f"SAMMI: {text}", file=sys.stderr)
    try:
        ctypes.windll.user32.MessageBoxW(None, text, "SAMMI", 0x10)  # MB_ICONERROR
    except Exception:  # noqa: BLE001
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parse_args(argv)
    if args.startup_setup:
        import sammi_startup
        return sammi_startup.setup_cli([args.startup_setup])
    if _needs_hidden_console(args):
        return _relaunch_with_hidden_console(argv)
    try:
        import PySide6  # noqa: F401
    except ImportError:
        _fatal("The SAMMI desktop window needs PySide6. In this folder run:  pip install -r requirements.txt\n"
               "The terminal program still works:  python main.py")
        return 1
    try:
        code = run_app(args)
    except Exception as e:  # noqa: BLE001
        _fatal(f"The SAMMI desktop window stopped because of an unexpected problem ({type(e).__name__}).\n"
               "The terminal program still works:  python main.py")
        raise
    if code == 1:
        _fatal("The SAMMI desktop window could not be loaded.\nThe terminal program still works:  python main.py")
    return code


if __name__ == "__main__":
    sys.exit(main())
