"""Application entry point: window shell, navigation, and the thread event pump."""
import os
import sys
import queue
import customtkinter as ctk
from tkinter import messagebox
# from PIL import Image

from core import security
from core.ssh_engine import SSHEngine
from data.repository import Repository
from ui import theme as T
from ui.dashboard_view import DashboardView
from ui.backups_view import BackupsView
from ui.restore_view import RestoreView
from ui.connections_view import ConnectionsView
from ui.settings_view import SettingsView
from ui.busy_spinner import BusySpinner

if getattr(sys, "frozen", False):
    import pyi_splash

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

NAV_ITEMS = [
    ("dashboard", "📊 Dashboard"),
    ("backups", "🔄 Backups"),
    ("restore", "📥 Restore"),
    ("connections", "🔌 Connections"),
    ("settings", "⚙️ Settings"),
]


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)



class App(ctk.CTk):
    """Root window, shared controller state, and the 100 ms queue pump."""

    def __init__(self):
        super().__init__(fg_color=T.CANVAS)
        # self.brand_icon_sm = ctk.CTkImage(Image.open("icon.png"))
        self.iconbitmap(resource_path("assets/app_icon.ico"))
        self.title("Remote PostgreSQL Backup & Restore Manager")
        # self.geometry("1152x864")
        self._center_window(1280, 600)
        self.minsize(640, 480)

        self.events = queue.Queue()
        self.repo = Repository()
        self.engine = SSHEngine(self.events)
        self.settings = self.repo.get_settings()

        self.connection_state = "disconnected"
        self.connected_profile_id = None
        self.active_profile_id = None

        self._build_shell()

        # Zero-flicker caching: every page is built once and stacked in (0, 0).
        self.views = {
            "dashboard": DashboardView(self.content, self),
            "backups": BackupsView(self.content, self),
            "restore": RestoreView(self.content, self),
            "connections": ConnectionsView(self.content, self),
            "settings": SettingsView(self.content, self),
        }
        for view in self.views.values():
            view.grid(row=0, column=0, sticky="nsew")

        self._current_page = None
        self._dirty_views = set(self.views.keys())

        profiles = self.repo.list_profiles()
        saved = self.settings.get("active_profile_id", "")
        if saved.isdigit() and any(p["id"] == int(saved) for p in profiles):
            self.active_profile_id = int(saved)
        elif profiles:
            self.active_profile_id = profiles[0]["id"]

        self._refresh_profile_menu()
        self._update_header_pill()
        self.show_page("dashboard")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._pump_events)
        self.log("info", "Application started.")

    # ------------------------------------------------------------- helper centers window
    def _center_window(self, width: int, height: int):
        self.update_idletasks()
        scale = self._get_window_scaling()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()

        x = int((screen_w - (width * scale)) // 2)
        y = int((screen_h - (height * scale)) // 2)
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    # ------------------------------------------------------------------ shell
    def _build_shell(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=T.SURFACE)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.grid_propagate(False)
        header.grid_columnconfigure(1, weight=1)

        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.grid(row=0, column=0, padx=20, pady=8, sticky="w")
        # ctk.CTkLabel(
        #     brand,
        #     image=self.brand_icon_sm,
        #     text="",
        # ).grid(row=0, column=0, rowspan=2, padx=(0, 10), sticky="w")
        # Placed in column=1 so it doesn't overlap the icon in column=0
        ctk.CTkLabel(brand, text="🐘 PostgreSQL Backup",
                     font=(T.FONT, 18, "bold"), text_color=T.TEXT).grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(brand, text="Remote Backup  •  SSH  •  pg_dump  •  SFTP",
                     font=(T.FONT, 11), text_color=T.MUTED).grid(row=1, column=1, sticky="w")

        right = ctk.CTkFrame(header, fg_color="transparent")
        right.grid(row=0, column=2, padx=20, sticky="e")
        ctk.CTkLabel(right, text="Active profile", font=T.F_SMALL,
                     text_color=T.MUTED).grid(row=0, column=0, padx=(0, 8))
        self.profile_menu = T.option_menu(right, values=["No profiles saved"],
                                          command=self._on_profile_selected, width=230)
        self.profile_menu.grid(row=0, column=1, padx=(0, 10))

        self.busy_spinner = BusySpinner(right)
        self.busy_spinner.grid(row=0, column=2, padx=(0, 6))

        self.header_pill = T.pill(right, "🔴 Disconnected", "err")
        self.header_pill.grid(row=0, column=3)

        sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=T.SURFACE)
        sidebar.grid(row=1, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        self._nav_buttons = {}
        for i, (key, label) in enumerate(NAV_ITEMS):
            btn = ctk.CTkButton(sidebar, text=label, anchor="w", height=42,
                                corner_radius=8, fg_color="transparent",
                                hover_color=T.SECONDARY, text_color=T.TEXT,
                                font=(T.FONT, 14),
                                command=lambda k=key: self.show_page(k))
            btn.grid(row=i, column=0, sticky="ew", padx=12,
                     pady=(14 if i == 0 else 4, 4))
            self._nav_buttons[key] = btn
        sidebar.grid_rowconfigure(len(NAV_ITEMS), weight=1)
        ctk.CTkLabel(sidebar, text="🛡️  Secure by design\nKeyring · RejectPolicy · SFTP",
                     font=(T.FONT, 11), text_color=T.MUTED,
                     justify="left").grid(row=len(NAV_ITEMS) + 1, column=0,
                                          sticky="sw", padx=16, pady=16)

        self.content = ctk.CTkFrame(self, fg_color=T.CANVAS, corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

    def show_page(self, key):
        if self._current_page == key:
            return
        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.configure(fg_color=T.ACCENT if active else "transparent",
                          hover_color=T.ACCENT_HOVER if active else T.SECONDARY)

        # Raise the already-gridded frame instead of grid_forget/grid
        self.views[key].tkraise()
        self._current_page = key

        # Only refresh this page if it was marked dirty
        if key in self._dirty_views:
            self.views[key].refresh()
            self._dirty_views.discard(key)

    # ------------------------------------------------------------- controller
    def active_profile(self):
        if self.active_profile_id is None:
            return None
        return self.repo.get_profile(self.active_profile_id)

    def secrets_for(self, profile_id):
        return {kind: security.get_secret(profile_id, kind)
                for kind in security.SECRET_KINDS}

    def set_active_profile(self, profile_id):
        self.active_profile_id = profile_id
        self.repo.save_settings({"active_profile_id": str(profile_id) if profile_id else ""})
        self.settings = self.repo.get_settings()
        self.refresh_views()

    def reload_settings(self):
        self.settings = self.repo.get_settings()

    def log(self, level, message):
        self.repo.add_activity(level, message)
        if hasattr(self, "views"):
            if self._current_page == "dashboard":
                self.views["dashboard"].refresh()
            else:
                self._dirty_views.add("dashboard")

    def refresh_views(self):
        self._refresh_profile_menu()
        self._update_header_pill()
        # Mark all views dirty, but only refresh the visible one right now
        self._dirty_views.update(self.views.keys())
        if self._current_page:
            self.views[self._current_page].refresh()
            self._dirty_views.discard(self._current_page)

    def _refresh_profile_menu(self):
        profiles = self.repo.list_profiles()
        if not profiles:
            self.profile_menu.configure(values=["No profiles saved"], state="disabled")
            self.profile_menu.set("No profiles saved")
            self.active_profile_id = None
            return
        ids = [p["id"] for p in profiles]
        if self.active_profile_id not in ids:
            self.active_profile_id = ids[0]
        names = [p["name"] for p in profiles]
        self.profile_menu.configure(values=names, state="normal")
        current = next(p["name"] for p in profiles if p["id"] == self.active_profile_id)
        self.profile_menu.set(current)

    def _on_profile_selected(self, name):
        for p in self.repo.list_profiles():
            if p["name"] == name:
                self.set_active_profile(p["id"])
                return

    def _update_header_pill(self):
        if self.connection_state == "connecting":
            T.set_pill(self.header_pill, "🟡 Connecting…", "warn")
        elif self.connection_state == "connected":
            if self.connected_profile_id == self.active_profile_id:
                T.set_pill(self.header_pill, "🟢 Connected", "ok")
            else:
                T.set_pill(self.header_pill, "🟡 Connected (other)", "warn")
        else:
            T.set_pill(self.header_pill, "🔴 Disconnected", "err")

    def _sync_spinner(self):
        if self.connection_state == "connecting" or self.engine.busy:
            self.busy_spinner.start()
        else:
            self.busy_spinner.stop()

    # -------------------------------------------------------------- event pump
    def _pump_events(self):
        try:
            for _ in range(300):
                self._handle_event(self.events.get_nowait())
        except queue.Empty:
            pass
        finally:
            self.after(100, self._pump_events)

    def _handle_event(self, event):
        etype = event.get("type")
        if etype == "connection":
            state = event.get("state")
            if state == "connected":
                self.connection_state = "connected"
                self.connected_profile_id = event.get("profile_id")
                self.log("success", event.get("message", "Connected."))
            elif state == "connecting":
                self.connection_state = "connecting"
            else:
                self.connection_state = "disconnected"
                self.connected_profile_id = None
                if state == "error":
                    self.log("error", event.get("message", "Connection error."))
                elif event.get("message"):
                    self.log("info", event["message"])
            self._update_header_pill()
            self._sync_spinner()
        elif etype in ("backup_started", "restore_started"):
            self._sync_spinner()
        elif etype == "activity":
            self.log(event.get("level", "info"), event.get("message", ""))
        elif etype == "backup_done":
            self._sync_spinner()
            if event.get("success"):
                meta = event["meta"]
                self.repo.add_backup(meta)
                self.log("success",
                         f"Backup '{meta['filename']}' saved "
                         f"({T.human_size(meta['size_bytes'])} in {meta['duration']}s).")
                self._apply_retention()
            elif event.get("cancelled"):
                self.log("warn", "Backup cancelled by user.")
            else:
                self.log("error", f"Backup failed: {event.get('error', '')}")
        elif etype == "restore_done":
            self._sync_spinner()
            target = event.get("target_db", "")
            if event.get("success"):
                self.log("success", f"Restore into '{target}' completed successfully.")
            elif event.get("cancelled"):
                self.log("warn", f"Restore into '{target}' cancelled by user.")
            else:
                self.log("error", f"Restore failed: {event.get('error', '')}")
        elif etype == "host_key_verify":
            self._verify_host_key(event)
        elif etype == "host_key_mismatch":
            messagebox.showerror("SSH host key mismatch",
                                 event.get("message", ""), parent=self)
        elif etype == "job_rejected":
            messagebox.showwarning("Operation not available",
                                   event.get("reason", ""), parent=self)

        for key, view in self.views.items():
            if key == self._current_page:
                view.handle_event(event)
            else:
                # Let active jobs stream logs to their consoles even in background
                if etype in ("backup_started", "backup_log", "backup_progress", "backup_done",
                             "restore_started", "restore_log", "restore_progress", "restore_done"):
                    view.handle_event(event)
                else:
                    self._dirty_views.add(key)

    def _apply_retention(self):
        try:
            keep = int(self.settings.get("retention_keep", "10"))
        except ValueError:
            keep = 10
        if keep <= 0:
            return
        removed = self.repo.enforce_retention(keep)
        for row in removed:
            try:
                path = row.get("local_path")
                if path and os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
        if removed:
            self.log("info", f"Retention policy removed {len(removed)} old backup(s).")

    def _verify_host_key(self, event):
        message = (
            f"The host key for {event['host']}:{event['port']} is not in your "
            f"known_hosts file.\n\n{event['key_type']} fingerprint:\n"
            f"{event['fingerprint']}\n\n"
            "Verify this fingerprint out-of-band, then trust it and connect?"
        )
        if messagebox.askyesno("Verify SSH host key", message, parent=self):
            security.trust_host_key(event["host"], int(event["port"]),
                                    event["key_type"], event["key_b64"])
            self.log("info", f"Trusted host key for {event['host']}:{event['port']}.")
            profile = self.repo.get_profile(event["profile_id"])
            if profile:
                self.engine.connect(profile, self.secrets_for(profile["id"]))
        else:
            self.log("warn", f"Host key for {event['host']} was not trusted; connection aborted.")

    def _on_close(self):
        if self.engine.busy:
            if not messagebox.askyesno(
                "Job in progress",
                "A backup/restore job is running. Cancel it and quit?",
                parent=self):
                return
        self.engine.shutdown()
        self.repo.close()
        self.destroy()


if __name__ == "__main__":
    app = App()
    if getattr(sys, "frozen", False):
        pyi_splash.close()
    app.mainloop()

# """Application entry point: window shell, navigation, and the thread event pump."""
# import os
# import queue
# import customtkinter as ctk
# from tkinter import messagebox
# from PIL import Image
#
# from core import security
# from core.ssh_engine import SSHEngine
# from data.repository import Repository
# from ui import theme as T
# from ui.dashboard_view import DashboardView
# from ui.backups_view import BackupsView
# from ui.restore_view import RestoreView
# from ui.connections_view import ConnectionsView
# from ui.settings_view import SettingsView
#
# ctk.set_appearance_mode("dark")
# ctk.set_default_color_theme("dark-blue")
#
# NAV_ITEMS = [
#     ("dashboard", "📊 Dashboard"),
#     ("backups", "🔄 Backups"),
#     ("restore", "📥 Restore"),
#     ("connections", "🔌 Connections"),
#     ("settings", "⚙️ Settings"),
# ]
#
#
# class App(ctk.CTk):
#     """Root window, shared controller state, and the 100 ms queue pump."""
#
#     def __init__(self):
#         super().__init__(fg_color=T.CANVAS)
#         self.brand_icon_sm = ctk.CTkImage(Image.open("icon.png"))
#         self.iconbitmap("app_icon.ico")
#         self.title("Remote PostgreSQL Backup & Restore Manager")
#         self.geometry("920x640")
#         self.minsize(640, 480)
#
#         self.events = queue.Queue()
#         self.repo = Repository()
#         self.engine = SSHEngine(self.events)
#         self.settings = self.repo.get_settings()
#
#         self.connection_state = "disconnected"
#         self.connected_profile_id = None
#         self.active_profile_id = None
#
#         self._build_shell()
#
#         # Zero-flicker caching: every page is built exactly once.
#         self.views = {
#             "dashboard": DashboardView(self.content, self),
#             "backups": BackupsView(self.content, self),
#             "restore": RestoreView(self.content, self),
#             "connections": ConnectionsView(self.content, self),
#             "settings": SettingsView(self.content, self),
#         }
#         for view in self.views.values():
#             view.grid(row=0, column=0, sticky="nsew")
#         self._current_page = None
#
#         profiles = self.repo.list_profiles()
#         saved = self.settings.get("active_profile_id", "")
#         if saved.isdigit() and any(p["id"] == int(saved) for p in profiles):
#             self.active_profile_id = int(saved)
#         elif profiles:
#             self.active_profile_id = profiles[0]["id"]
#
#         self.show_page("dashboard")
#         self.refresh_views()
#         self.protocol("WM_DELETE_WINDOW", self._on_close)
#         self.after(100, self._pump_events)
#         self.log("info", "Application started.")
#
#     # ------------------------------------------------------------------ shell
#     def _build_shell(self):
#         self.grid_columnconfigure(1, weight=1)
#         self.grid_rowconfigure(1, weight=1)
#
#         header = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=T.SURFACE)
#         header.grid(row=0, column=0, columnspan=2, sticky="ew")
#         header.grid_propagate(False)
#         header.grid_columnconfigure(1, weight=1)
#
#         brand = ctk.CTkFrame(header, fg_color="transparent")
#         brand.grid(row=0, column=0, padx=20, pady=8, sticky="w")
#         ctk.CTkLabel(
#             brand,
#             image=self.brand_icon_sm,
#             text="",
#         ).grid(row=0, column=0, rowspan=2, padx=(0, 10), sticky="w")
#         ctk.CTkLabel(brand, text="🐘 PostgreSQL Backup",
#                      font=(T.FONT, 18, "bold"), text_color=T.TEXT).grid(row=0, column=0, sticky="w")
#         ctk.CTkLabel(brand, text="Remote Backup  •  SSH  •  pg_dump  •  SFTP",
#                      font=(T.FONT, 11), text_color=T.MUTED).grid(row=1, column=0, sticky="w")
#
#         right = ctk.CTkFrame(header, fg_color="transparent")
#         right.grid(row=0, column=2, padx=20, sticky="e")
#         ctk.CTkLabel(right, text="Active profile", font=T.F_SMALL,
#                      text_color=T.MUTED).grid(row=0, column=0, padx=(0, 8))
#         self.profile_menu = T.option_menu(right, values=["No profiles saved"],
#                                           command=self._on_profile_selected, width=230)
#         self.profile_menu.grid(row=0, column=1, padx=(0, 12))
#         self.header_pill = T.pill(right, "🔴 Disconnected", "err")
#         self.header_pill.grid(row=0, column=2)
#
#         sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=T.SURFACE)
#         sidebar.grid(row=1, column=0, sticky="ns")
#         sidebar.grid_propagate(False)
#         sidebar.grid_columnconfigure(0, weight=1)
#         self._nav_buttons = {}
#         for i, (key, label) in enumerate(NAV_ITEMS):
#             btn = ctk.CTkButton(sidebar, text=label, anchor="w", height=42,
#                                 corner_radius=8, fg_color="transparent",
#                                 hover_color=T.SECONDARY, text_color=T.TEXT,
#                                 font=(T.FONT, 14),
#                                 command=lambda k=key: self.show_page(k))
#             btn.grid(row=i, column=0, sticky="ew", padx=12,
#                      pady=(14 if i == 0 else 4, 4))
#             self._nav_buttons[key] = btn
#         sidebar.grid_rowconfigure(len(NAV_ITEMS), weight=1)
#         ctk.CTkLabel(sidebar, text="🛡️  Secure by design\nKeyring · RejectPolicy · SFTP",
#                      font=(T.FONT, 11), text_color=T.MUTED,
#                      justify="left").grid(row=len(NAV_ITEMS) + 1, column=0,
#                                           sticky="sw", padx=16, pady=16)
#
#         self.content = ctk.CTkFrame(self, fg_color=T.CANVAS, corner_radius=0)
#         self.content.grid(row=1, column=1, sticky="nsew")
#         self.content.grid_rowconfigure(0, weight=1)
#         self.content.grid_columnconfigure(0, weight=1)
#
#     def show_page(self, key):
#         if self._current_page == key:
#             return
#         for k, btn in self._nav_buttons.items():
#             active = k == key
#             btn.configure(fg_color=T.ACCENT if active else "transparent",
#                           hover_color=T.ACCENT_HOVER if active else T.SECONDARY)
#         if self._current_page:
#             self.views[self._current_page].grid_forget()
#         self.views[key].grid(row=0, column=0, sticky="nsew")
#         self._current_page = key
#         self.refresh_views()
#
#     # ------------------------------------------------------------- controller
#     def active_profile(self):
#         if self.active_profile_id is None:
#             return None
#         return self.repo.get_profile(self.active_profile_id)
#
#     def secrets_for(self, profile_id):
#         return {kind: security.get_secret(profile_id, kind)
#                 for kind in security.SECRET_KINDS}
#
#     def set_active_profile(self, profile_id):
#         self.active_profile_id = profile_id
#         self.repo.save_settings({"active_profile_id": str(profile_id) if profile_id else ""})
#         self.settings = self.repo.get_settings()
#         self.refresh_views()
#
#     def reload_settings(self):
#         self.settings = self.repo.get_settings()
#
#     def log(self, level, message):
#         self.repo.add_activity(level, message)
#         if hasattr(self, "views"):
#             self.views["dashboard"].refresh()
#
#     def refresh_views(self):
#         self._refresh_profile_menu()
#         self._update_header_pill()
#         for view in self.views.values():
#             view.refresh()
#
#     def _refresh_profile_menu(self):
#         profiles = self.repo.list_profiles()
#         if not profiles:
#             self.profile_menu.configure(values=["No profiles saved"], state="disabled")
#             self.profile_menu.set("No profiles saved")
#             self.active_profile_id = None
#             return
#         ids = [p["id"] for p in profiles]
#         if self.active_profile_id not in ids:
#             self.active_profile_id = ids[0]
#         names = [p["name"] for p in profiles]
#         self.profile_menu.configure(values=names, state="normal")
#         current = next(p["name"] for p in profiles if p["id"] == self.active_profile_id)
#         self.profile_menu.set(current)
#
#     def _on_profile_selected(self, name):
#         for p in self.repo.list_profiles():
#             if p["name"] == name:
#                 self.set_active_profile(p["id"])
#                 return
#
#     def _update_header_pill(self):
#         if self.connection_state == "connecting":
#             T.set_pill(self.header_pill, "🟡 Connecting…", "warn")
#         elif self.connection_state == "connected":
#             if self.connected_profile_id == self.active_profile_id:
#                 T.set_pill(self.header_pill, "🟢 Connected", "ok")
#             else:
#                 T.set_pill(self.header_pill, "🟡 Connected (other)", "warn")
#         else:
#             T.set_pill(self.header_pill, "🔴 Disconnected", "err")
#
#     # -------------------------------------------------------------- event pump
#     def _pump_events(self):
#         try:
#             for _ in range(300):
#                 self._handle_event(self.events.get_nowait())
#         except queue.Empty:
#             pass
#         finally:
#             self.after(100, self._pump_events)
#
#     def _handle_event(self, event):
#         etype = event.get("type")
#
#         if etype == "connection":
#             state = event.get("state")
#             if state == "connected":
#                 self.connection_state = "connected"
#                 self.connected_profile_id = event.get("profile_id")
#                 self.log("success", event.get("message", "Connected."))
#             elif state == "connecting":
#                 self.connection_state = "connecting"
#             else:
#                 self.connection_state = "disconnected"
#                 self.connected_profile_id = None
#                 if state == "error":
#                     self.log("error", event.get("message", "Connection error."))
#                 elif event.get("message"):
#                     self.log("info", event["message"])
#             self._update_header_pill()
#
#         elif etype == "activity":
#             self.log(event.get("level", "info"), event.get("message", ""))
#
#         elif etype == "backup_done":
#             if event.get("success"):
#                 meta = event["meta"]
#                 self.repo.add_backup(meta)
#                 self.log("success",
#                          f"Backup '{meta['filename']}' saved "
#                          f"({T.human_size(meta['size_bytes'])} in {meta['duration']}s).")
#                 self._apply_retention()
#             elif event.get("cancelled"):
#                 self.log("warn", "Backup cancelled by user.")
#             else:
#                 self.log("error", f"Backup failed: {event.get('error', '')}")
#
#         elif etype == "restore_done":
#             target = event.get("target_db", "")
#             if event.get("success"):
#                 self.log("success", f"Restore into '{target}' completed successfully.")
#             elif event.get("cancelled"):
#                 self.log("warn", f"Restore into '{target}' cancelled by user.")
#             else:
#                 self.log("error", f"Restore failed: {event.get('error', '')}")
#
#         elif etype == "host_key_verify":
#             self._verify_host_key(event)
#
#         elif etype == "host_key_mismatch":
#             messagebox.showerror("SSH host key mismatch",
#                                  event.get("message", ""), parent=self)
#
#         elif etype == "job_rejected":
#             messagebox.showwarning("Operation not available",
#                                    event.get("reason", ""), parent=self)
#
#         for view in self.views.values():
#             view.handle_event(event)
#
#     def _apply_retention(self):
#         try:
#             keep = int(self.settings.get("retention_keep", "10"))
#         except ValueError:
#             keep = 10
#         if keep <= 0:
#             return
#         removed = self.repo.enforce_retention(keep)
#         for row in removed:
#             try:
#                 path = row.get("local_path")
#                 if path and os.path.exists(path):
#                     os.remove(path)
#             except OSError:
#                 pass
#         if removed:
#             self.log("info", f"Retention policy removed {len(removed)} old backup(s).")
#
#     def _verify_host_key(self, event):
#         message = (
#             f"The host key for {event['host']}:{event['port']} is not in your "
#             f"known_hosts file.\n\n{event['key_type']} fingerprint:\n"
#             f"{event['fingerprint']}\n\n"
#             "Verify this fingerprint out-of-band, then trust it and connect?"
#         )
#         if messagebox.askyesno("Verify SSH host key", message, parent=self):
#             security.trust_host_key(event["host"], int(event["port"]),
#                                     event["key_type"], event["key_b64"])
#             self.log("info", f"Trusted host key for {event['host']}:{event['port']}.")
#             profile = self.repo.get_profile(event["profile_id"])
#             if profile:
#                 self.engine.connect(profile, self.secrets_for(profile["id"]))
#         else:
#             self.log("warn", f"Host key for {event['host']} was not trusted; connection aborted.")
#
#     def _on_close(self):
#         if self.engine.busy:
#             if not messagebox.askyesno(
#                     "Job in progress",
#                     "A backup/restore job is running. Cancel it and quit?",
#                     parent=self):
#                 return
#         self.engine.shutdown()
#         self.repo.close()
#         self.destroy()
#
#
# if __name__ == "__main__":
#     App().mainloop()