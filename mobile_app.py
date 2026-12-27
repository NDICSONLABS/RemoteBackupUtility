import asyncio
import queue
import flet as ft

from core import security
from core.ssh_engine import SSHEngine
from data.repository import Repository

# Midnight Slate Theme Palette (matching ui/theme.py)
CANVAS = "#0b1120"
SURFACE = "#0f172a"
CARD = "#111827"
BORDER = "#1e293b"
ACCENT = "#2563eb"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
OK_BG, OK_FG = "#064e3b", "#34d399"
ERR_BG, ERR_FG = "#450a0a", "#f87171"
WARN_BG, WARN_FG = "#451a03", "#fbbf24"


def human_size(value):
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{int(size)} B" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


class MobilePGBackupApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.page.title = "PG Backup Manager"
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.bgcolor = CANVAS
        self.page.padding = 0

        # Wire directly into your existing backend
        self.events = queue.Queue()
        self.repo = Repository()
        self.engine = SSHEngine(self.events)
        self.settings = self.repo.get_settings()

        self.connection_state = "disconnected"
        self.connected_profile_id = None
        self.active_profile_id = None
        self.editing_profile_id = None

        profiles = self.repo.list_profiles()
        saved = self.settings.get("active_profile_id", "")
        if saved.isdigit() and any(p["id"] == int(saved) for p in profiles):
            self.active_profile_id = int(saved)
        elif profiles:
            self.active_profile_id = profiles[0]["id"]

        self._build_ui()
        self._refresh_all()

        # Start async queue pump matching App._pump_events
        self.page.run_task(self._pump_events)

    # ------------------------------------------------------------------ Helpers
    def active_profile(self):
        if self.active_profile_id is None:
            return None
        return self.repo.get_profile(self.active_profile_id)

    def secrets_for(self, profile_id):
        return {k: security.get_secret(profile_id, k) for k in security.SECRET_KINDS}

    def log_activity(self, level, message):
        self.repo.add_activity(level, message)
        self._refresh_dashboard()

    def _snack(self, message, color=ACCENT):
        self.page.show_dialog(ft.SnackBar(ft.Text(message, color=TEXT), bgcolor=color))

    def _card(self, content, padding=14):
        return ft.Container(
            content=content,
            bgcolor=CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=12,
            padding=padding,
        )

    # ------------------------------------------------------------------ UI Shell
    def _build_ui(self):
        self.profile_dropdown = ft.Dropdown(
            dense=True,
            text_size=13,
            bgcolor=CANVAS,
            expand=True,
            on_select=self._on_active_profile_changed,
        )
        self.status_pill = ft.Container(
            content=ft.Text("Disconnected", size=11, weight=ft.FontWeight.BOLD, color=ERR_FG),
            bgcolor=ERR_BG,
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            border_radius=12,
        )

        self.header = ft.Container(
            bgcolor=SURFACE,
            padding=ft.Padding.only(left=16, right=16, top=36, bottom=12),
            border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
            content=ft.Column(
                spacing=8,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text("🐘 PostgreSQL Backup", size=18, weight=ft.FontWeight.BOLD, color=TEXT),
                            self.status_pill,
                        ],
                    ),
                    self.profile_dropdown,
                ],
            ),
        )

        # Build the 4 primary mobile views
        self.dashboard_view = self._build_dashboard_view()
        self.backups_view = self._build_backups_view()
        self.restore_view = self._build_restore_view()
        self.connections_view = self._build_connections_view()

        self.views = [
            self.dashboard_view,
            self.backups_view,
            self.restore_view,
            self.connections_view,
        ]

        self.body_container = ft.Container(
            content=self.dashboard_view,
            expand=True,
            padding=14,
        )

        self.nav_bar = ft.NavigationBar(
            bgcolor=SURFACE,
            indicator_color=ACCENT,
            selected_index=0,
            on_change=self._on_nav_change,
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.DASHBOARD_OUTLINED, selected_icon=ft.Icons.DASHBOARD,
                                            label="Dashboard"),
                ft.NavigationBarDestination(icon=ft.Icons.BACKUP_OUTLINED, selected_icon=ft.Icons.BACKUP,
                                            label="Backups"),
                ft.NavigationBarDestination(icon=ft.Icons.RESTORE_OUTLINED, selected_icon=ft.Icons.RESTORE,
                                            label="Restore"),
                ft.NavigationBarDestination(icon=ft.Icons.SETTINGS_ETHERNET, selected_icon=ft.Icons.SETTINGS_ETHERNET,
                                            label="Profiles"),
            ],
        )

        # Flet 1.0 FilePicker is a service (no overlay needed)
        self.file_picker = ft.FilePicker()

        self.page.add(
            ft.Column(
                spacing=0,
                expand=True,
                controls=[self.header, self.body_container, self.nav_bar],
            )
        )

    def _on_nav_change(self, e):
        idx = e.control.selected_index
        self.body_container.content = self.views[idx]
        self._refresh_all()

    # ------------------------------------------------------------------ 1. Dashboard View
    def _build_dashboard_view(self):
        self.stat_ssh = ft.Text("Disconnected", size=16, weight=ft.FontWeight.BOLD, color=ERR_FG)
        self.stat_ssh_sub = ft.Text("No profile", size=12, color=MUTED)
        self.stat_db = ft.Text("—", size=16, weight=ft.FontWeight.BOLD, color=TEXT)
        self.stat_db_sub = ft.Text("—", size=12, color=MUTED)
        self.stat_total = ft.Text("0", size=16, weight=ft.FontWeight.BOLD, color=TEXT)
        self.stat_total_sub = ft.Text("0 B stored", size=12, color=MUTED)
        self.activity_column = ft.Column(spacing=6)

        return ft.ListView(
            spacing=12,
            controls=[
                ft.Row(
                    spacing=10,
                    controls=[
                        ft.Container(expand=True, content=self._card(ft.Column([
                            ft.Text("SSH Status", size=12, color=MUTED),
                            self.stat_ssh,
                            self.stat_ssh_sub,
                        ], spacing=2))),
                        ft.Container(expand=True, content=self._card(ft.Column([
                            ft.Text("Target DB", size=12, color=MUTED),
                            self.stat_db,
                            self.stat_db_sub,
                        ], spacing=2))),
                    ],
                ),
                self._card(ft.Row([
                    ft.Column([
                        ft.Text("Total Backups", size=12, color=MUTED),
                        self.stat_total,
                        self.stat_total_sub,
                    ], spacing=2, expand=True),
                    ft.Button(
                        content="Connect Now",
                        bgcolor=ACCENT,
                        color=TEXT,
                        on_click=self._connect_active_profile,
                    ),
                ])),
                ft.Text("Recent Activity", size=15, weight=ft.FontWeight.BOLD, color=TEXT),
                self._card(self.activity_column),
            ],
        )

    # ------------------------------------------------------------------ 2. Backups View
    def _build_backups_view(self):
        self.backup_btn = ft.Button(
            content="Create Backup",
            icon=ft.Icons.PLAY_ARROW,
            bgcolor=ACCENT,
            color=TEXT,
            expand=True,
            on_click=self._start_backup,
        )
        self.cancel_backup_btn = ft.OutlinedButton(
            content="Cancel",
            icon=ft.Icons.STOP,
            disabled=True,
            on_click=lambda _: self.engine.cancel_backup(),
        )
        self.backup_progress = ft.ProgressBar(value=0, color=ACCENT, bgcolor=BORDER)
        self.backup_status = ft.Text("Idle", size=12, color=MUTED, font_family="monospace")
        self.backup_log_view = ft.ListView(height=150, spacing=2, auto_scroll=True)
        self.backup_history_col = ft.Column(spacing=8)

        return ft.ListView(
            spacing=12,
            controls=[
                self._card(ft.Column(
                    spacing=10,
                    controls=[
                        ft.Row([self.backup_btn, self.cancel_backup_btn]),
                        self.backup_progress,
                        self.backup_status,
                    ],
                )),
                ft.Text("Live Console", size=14, weight=ft.FontWeight.BOLD, color=TEXT),
                ft.Container(
                    bgcolor=CANVAS,
                    border=ft.Border.all(1, BORDER),
                    border_radius=8,
                    padding=8,
                    content=self.backup_log_view,
                ),
                ft.Text("Saved Backups", size=14, weight=ft.FontWeight.BOLD, color=TEXT),
                self.backup_history_col,
            ],
        )

    # ------------------------------------------------------------------ 3. Restore View
    def _build_restore_view(self):
        self.restore_file_field = ft.TextField(
            label="Backup file (.dump / .sql / .tar)",
            dense=True,
            expand=True,
        )
        self.restore_db_field = ft.TextField(
            label="Target Database Name",
            dense=True,
        )
        self.restore_confirm_cb = ft.Checkbox(
            label="I understand existing objects may be overwritten.",
            value=False,
            on_change=self._toggle_restore_btn,
        )
        self.restore_btn = ft.Button(
            content="Restore Database",
            icon=ft.Icons.RESTORE,
            bgcolor=ACCENT,
            color=TEXT,
            disabled=True,
            on_click=self._start_restore,
        )
        self.restore_progress = ft.ProgressBar(value=0, color=ACCENT, bgcolor=BORDER)
        self.restore_status = ft.Text("Idle", size=12, color=MUTED, font_family="monospace")
        self.restore_log_view = ft.ListView(height=140, spacing=2, auto_scroll=True)

        return ft.ListView(
            spacing=12,
            controls=[
                self._card(ft.Column(
                    spacing=10,
                    controls=[
                        ft.Text("1. Source & Target", size=14, weight=ft.FontWeight.BOLD, color=TEXT),
                        ft.Row([
                            self.restore_file_field,
                            ft.IconButton(
                                icon=ft.Icons.FOLDER_OPEN,
                                on_click=self._pick_restore_file,
                            ),
                        ]),
                        self.restore_db_field,
                    ],
                )),
                self._card(ft.Column(
                    spacing=8,
                    controls=[
                        ft.Container(
                            bgcolor=WARN_BG,
                            padding=8,
                            border_radius=8,
                            content=ft.Text(
                                "⚠️ Destructive: pg_restore runs with --clean --if-exists.",
                                size=12,
                                color=WARN_FG,
                            ),
                        ),
                        self.restore_confirm_cb,
                        self.restore_btn,
                        self.restore_progress,
                        self.restore_status,
                    ],
                )),
                ft.Container(
                    bgcolor=CANVAS,
                    border=ft.Border.all(1, BORDER),
                    border_radius=8,
                    padding=8,
                    content=self.restore_log_view,
                ),
            ],
        )

    # ------------------------------------------------------------------ 4. Connections View
    def _build_connections_view(self):
        self.profiles_list_col = ft.Column(spacing=8)
        self.ed_name = ft.TextField(label="Profile Name", dense=True)
        self.ed_ssh_host = ft.TextField(label="SSH Host", dense=True)
        self.ed_ssh_port = ft.TextField(label="SSH Port", value="22", dense=True, width=100)
        self.ed_ssh_user = ft.TextField(label="SSH User", dense=True)
        self.ed_ssh_pass = ft.TextField(label="SSH Password", password=True, can_reveal_password=True, dense=True)
        self.ed_db_name = ft.TextField(label="DB Name", dense=True)
        self.ed_db_user = ft.TextField(label="DB User", value="postgres", dense=True)
        self.ed_db_pass = ft.TextField(label="DB Password", password=True, can_reveal_password=True, dense=True)

        return ft.ListView(
            spacing=12,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Saved Profiles", size=15, weight=ft.FontWeight.BOLD, color=TEXT),
                        ft.TextButton(content="+ New", on_click=lambda _: self._load_editor(None)),
                    ],
                ),
                self.profiles_list_col,
                self._card(ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text("Profile Editor", size=14, weight=ft.FontWeight.BOLD, color=TEXT),
                        self.ed_name,
                        ft.Row([ft.Container(content=self.ed_ssh_host, expand=True), self.ed_ssh_port]),
                        self.ed_ssh_user,
                        self.ed_ssh_pass,
                        self.ed_db_name,
                        self.ed_db_user,
                        self.ed_db_pass,
                        ft.Row([
                            ft.Button(content="Save", bgcolor=ACCENT, color=TEXT, expand=True,
                                      on_click=self._save_profile),
                            ft.OutlinedButton(content="Connect", expand=True, on_click=self._connect_active_profile),
                        ]),
                    ],
                )),
            ],
        )

    # ------------------------------------------------------------------ Actions
    def _on_active_profile_changed(self, e):
        if e.control.value:
            self.active_profile_id = int(e.control.value)
            self.repo.save_settings({"active_profile_id": str(self.active_profile_id)})
            self._refresh_all()

    def _connect_active_profile(self, _):
        profile = self.active_profile()
        if not profile:
            self._snack("Create and select a profile first.", ERR_BG)
            return
        self.engine.connect(profile, self.secrets_for(profile["id"]))

    def _start_backup(self, _):
        profile = self.active_profile()
        if not profile:
            self._snack("Select a profile first.", ERR_BG)
            return
        self.engine.start_backup(profile, self.secrets_for(profile["id"]), self.settings)

    def _toggle_restore_btn(self, _):
        self.restore_btn.disabled = not bool(self.restore_confirm_cb.value)

    def _start_restore(self, _):
        profile = self.active_profile()
        path = (self.restore_file_field.value or "").strip()
        target_db = (self.restore_db_field.value or "").strip()
        if not profile or not path or not target_db:
            self._snack("Profile, backup file, and target DB are required.", ERR_BG)
            return
        self.engine.start_restore(profile, self.secrets_for(profile["id"]), self.settings, path, target_db)

    async def _pick_restore_file(self, _):
        files = await self.file_picker.pick_files(allow_multiple=False)
        if files:
            self.restore_file_field.value = files[0].path

    def _load_editor(self, profile):
        self.editing_profile_id = profile["id"] if profile else None
        self.ed_name.value = profile["name"] if profile else ""
        self.ed_ssh_host.value = profile["ssh_host"] if profile else ""
        self.ed_ssh_port.value = str(profile["ssh_port"]) if profile else "22"
        self.ed_ssh_user.value = profile["ssh_user"] if profile else ""
        self.ed_db_name.value = profile["db_name"] if profile else ""
        self.ed_db_user.value = profile["db_user"] if profile else "postgres"
        if profile:
            self.ed_ssh_pass.value = security.get_secret(profile["id"], "ssh_password")
            self.ed_db_pass.value = security.get_secret(profile["id"], "db_password")
        else:
            self.ed_ssh_pass.value = ""
            self.ed_db_pass.value = ""

    def _save_profile(self, _):
        try:
            payload = {
                "name": self.ed_name.value.strip(),
                "ssh_host": self.ed_ssh_host.value.strip(),
                "ssh_port": int(self.ed_ssh_port.value or 22),
                "ssh_user": self.ed_ssh_user.value.strip(),
                "auth_method": "password",
                "key_path": "",
                "db_name": self.ed_db_name.value.strip(),
                "db_user": self.ed_db_user.value.strip(),
                "db_host": "127.0.0.1",
                "db_port": 5432,
            }
            if not (payload["name"] and payload["ssh_host"] and payload["db_name"]):
                self._snack("Name, SSH host, and DB name are required.", ERR_BG)
                return
            pid = self.repo.save_profile(payload, self.editing_profile_id)
            security.set_secret(pid, "ssh_password", self.ed_ssh_pass.value or "")
            security.set_secret(pid, "db_password", self.ed_db_pass.value or "")
            self.editing_profile_id = pid
            if self.active_profile_id is None:
                self.active_profile_id = pid
            self._snack(f"Saved profile '{payload['name']}'", OK_BG)
            self._refresh_all()
        except Exception as exc:
            self._snack(str(exc), ERR_BG)

    # ------------------------------------------------------------------ Refresh UI
    def _refresh_all(self):
        profiles = self.repo.list_profiles()
        self.profile_dropdown.options = [
            ft.dropdown.Option(key=str(p["id"]), text=f"{p['name']} ({p['ssh_host']})")
            for p in profiles
        ]
        if self.active_profile_id:
            self.profile_dropdown.value = str(self.active_profile_id)

        if self.connection_state == "connecting":
            self.status_pill.bgcolor = WARN_BG
            self.status_pill.content.value = "Connecting…"
            self.status_pill.content.color = WARN_FG
        elif self.connection_state == "connected":
            self.status_pill.bgcolor = OK_BG
            self.status_pill.content.value = "Connected"
            self.status_pill.content.color = OK_FG
        else:
            self.status_pill.bgcolor = ERR_BG
            self.status_pill.content.value = "Disconnected"
            self.status_pill.content.color = ERR_FG

        self._refresh_dashboard()
        self._refresh_backups_list()
        self._refresh_profiles_list(profiles)

    def _refresh_dashboard(self):
        profile = self.active_profile()
        connected = (
                profile
                and self.connection_state == "connected"
                and self.connected_profile_id == profile["id"]
        )
        self.stat_ssh.value = "Connected" if connected else "Disconnected"
        self.stat_ssh.color = OK_FG if connected else ERR_FG
        self.stat_ssh_sub.value = f"{profile['ssh_user']}@{profile['ssh_host']}" if profile else "No profile"
        self.stat_db.value = profile["db_name"] if profile else "—"
        self.stat_db_sub.value = profile["db_user"] if profile else "—"
        stats = self.repo.backup_stats()
        self.stat_total.value = str(stats["count"])
        self.stat_total_sub.value = f"{human_size(stats['total_size'])} stored"
        events = self.repo.recent_activity(6)
        self.activity_column.controls = [
                                            ft.Text(f"{ev['ts'][11:]} • {ev['message']}", size=12, color=MUTED)
                                            for ev in events
                                        ] or [ft.Text("No activity yet.", size=12, color=MUTED)]

    def _refresh_backups_list(self):
        backups = self.repo.list_backups(limit=15)
        self.backup_history_col.controls = [
                                               self._card(
                                                   ft.Row(
                                                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                                       controls=[
                                                           ft.Column(
                                                               expand=True,
                                                               spacing=2,
                                                               controls=[
                                                                   ft.Text(b["filename"], size=13,
                                                                           weight=ft.FontWeight.BOLD, color=TEXT),
                                                                   ft.Text(
                                                                       f"{b['db_name']} • {human_size(b['size_bytes'])}",
                                                                       size=11, color=MUTED),
                                                               ],
                                                           ),
                                                           ft.TextButton(
                                                               content="Restore",
                                                               on_click=lambda _, path=b["local_path"],
                                                                               db=b["db_name"]: self._prefill_restore(
                                                                   path, db),
                                                           ),
                                                       ],
                                                   ),
                                                   padding=10,
                                               )
                                               for b in backups
                                           ] or [ft.Text("No backups yet.", size=12, color=MUTED)]

    def _prefill_restore(self, local_path, db_name):
        self.restore_file_field.value = local_path
        self.restore_db_field.value = db_name
        self.nav_bar.selected_index = 2
        self.body_container.content = self.restore_view

    def _refresh_profiles_list(self, profiles):
        self.profiles_list_col.controls = [
            self._card(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Column(
                            expand=True,
                            spacing=2,
                            controls=[
                                ft.Text(p["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT),
                                ft.Text(f"{p['ssh_user']}@{p['ssh_host']} → {p['db_name']}", size=11, color=MUTED),
                            ],
                        ),
                        ft.IconButton(
                            icon=ft.Icons.EDIT,
                            on_click=lambda _, prof=p: self._load_editor(prof),
                        ),
                    ],
                ),
                padding=10,
            )
            for p in profiles
        ]

    # ------------------------------------------------------------------ Event Pump
    async def _pump_events(self):
        while True:
            updated = False
            try:
                for _ in range(100):
                    ev = self.events.get_nowait()
                    self._handle_event(ev)
                    updated = True
            except queue.Empty:
                pass
            if updated:
                self.page.update()
            await asyncio.sleep(0.1)

    def _handle_event(self, event):
        etype = event.get("type")
        if etype == "connection":
            state = event.get("state")
            self.connection_state = state if state in ("connected", "connecting") else "disconnected"
            self.connected_profile_id = event.get("profile_id") if state == "connected" else None
            if event.get("message"):
                self.log_activity("error" if state == "error" else "info", event["message"])
            self._refresh_all()
        elif etype == "host_key_verify":
            self._show_host_key_dialog(event)
        elif etype == "backup_started":
            self.backup_btn.disabled = True
            self.cancel_backup_btn.disabled = False
            self.backup_progress.value = None
            self.backup_status.value = "Starting pg_dump…"
        elif etype == "backup_log":
            self.backup_log_view.controls.append(ft.Text(event["line"], size=11, font_family="monospace", color=TEXT))
        elif etype == "backup_progress":
            if event["stage"] == "dump":
                self.backup_progress.value = None
                self.backup_status.value = f"Dumping… {human_size(event['bytes'])}"
            else:
                pct = event.get("percent") or 0.0
                self.backup_progress.value = pct
                self.backup_status.value = f"Downloading {pct:.0%}"
        elif etype == "backup_done":
            self.backup_btn.disabled = False
            self.cancel_backup_btn.disabled = True
            self.backup_progress.value = 1.0 if event.get("success") else 0.0
            if event.get("success"):
                meta = event["meta"]
                self.repo.add_backup(meta)
                self.backup_status.value = "✔ Backup complete"
                self.log_activity("success", f"Backup '{meta['filename']}' saved.")
            else:
                self.backup_status.value = f"✖ {event.get('error', 'Stopped')}"
            self._refresh_all()
        elif etype == "restore_started":
            self.restore_btn.disabled = True
            self.restore_progress.value = None
            self.restore_status.value = "Uploading backup…"
        elif etype == "restore_log":
            self.restore_log_view.controls.append(ft.Text(event["line"], size=11, font_family="monospace", color=TEXT))
        elif etype == "restore_progress":
            if event["stage"] == "upload":
                pct = event.get("percent") or 0.0
                self.restore_progress.value = pct
                self.restore_status.value = f"Uploading {pct:.0%}"
            else:
                self.restore_progress.value = None
                self.restore_status.value = "Applying restore…"
        elif etype == "restore_done":
            self._toggle_restore_btn(None)
            self.restore_progress.value = 1.0 if event.get("success") else 0.0
            self.restore_status.value = "✔ Restore complete" if event.get("success") else f"✖ {event.get('error')}"
            self._refresh_all()

    def _show_host_key_dialog(self, event):
        def trust():
            security.trust_host_key(event["host"], int(event["port"]), event["key_type"], event["key_b64"])
            self.page.pop_dialog()
            profile = self.repo.get_profile(event["profile_id"])
            if profile:
                self.engine.connect(profile, self.secrets_for(profile["id"]))

        dlg = ft.AlertDialog(
            title=ft.Text("Verify SSH Host Key"),
            content=ft.Text(
                f"Host {event['host']}:{event['port']} is unknown.\n\n"
                f"{event['key_type']} fingerprint:\n{event['fingerprint']}\n\n"
                "Trust this host key and connect?"
            ),
            actions=[
                ft.TextButton(content="Cancel", on_click=lambda _: self.page.pop_dialog()),
                ft.Button(content="Trust & Connect", bgcolor=ACCENT, color=TEXT, on_click=trust),
            ],
        )
        self.page.show_dialog(dlg)


def main(page: ft.Page):
    MobilePGBackupApp(page)


if __name__ == "__main__":
    ft.run(main)