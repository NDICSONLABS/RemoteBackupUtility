"""Dashboard: 4-card overview grid + tabbed activity/configuration card."""
import customtkinter as ctk

from ui import theme as T

_LEVEL_ICONS = {"info": "•", "success": "✔", "warn": "⚠", "error": "✖"}

_CONFIG_ROWS = [
    ("Profile", "profile"),
    ("SSH endpoint", "ssh"),
    ("Authentication", "auth"),
    ("Database", "db"),
    ("Dump format", "format"),
    ("Remote staging", "staging"),
    ("Local directory", "local"),
    ("Cleanup rule", "cleanup"),
]


class DashboardView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        T.title(header, "📊 Dashboard").grid(row=0, column=0, sticky="w")
        T.muted(header, "Fleet overview of your remote PostgreSQL backup operations"
                ).grid(row=1, column=0, sticky="w")

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        for column in range(4):
            stats.grid_columnconfigure(column, weight=1, uniform="stats")
        self._stat_ssh = self._stat_card(stats, 0, "🔌 SSH Connection")
        self._stat_db = self._stat_card(stats, 1, "🗄️ Target Database")
        self._stat_last = self._stat_card(stats, 2, "🕒 Last Backup")
        self._stat_total = self._stat_card(stats, 3, "📦 Total Backups")

        bottom = T.card(self)
        bottom.grid(row=2, column=0, sticky="nsew", padx=20, pady=(4, 16))
        bottom.grid_rowconfigure(0, weight=1)
        bottom.grid_columnconfigure(0, weight=1)
        tabs = T.tabview(bottom)
        tabs.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

        activity_tab = tabs.add("📜 Recent Activity")
        activity_tab.grid_rowconfigure(0, weight=1)
        activity_tab.grid_columnconfigure(0, weight=1)
        self.activity_box = T.log_box(activity_tab)
        self.activity_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

        config_tab = tabs.add("🎯 Active Configuration")
        config_tab.grid_columnconfigure(1, weight=1)
        self._config_values = {}
        for index, (label, key) in enumerate(_CONFIG_ROWS):
            T.muted(config_tab, label).grid(row=index, column=0, sticky="w",
                                            padx=(8, 20), pady=5)
            value = T.body(config_tab, "—", anchor="w")
            value.grid(row=index, column=1, sticky="w", pady=5)
            self._config_values[key] = value

    def _stat_card(self, parent, column, caption):
        card = T.card(parent)
        card.grid(row=0, column=column, sticky="nsew", padx=6)
        card.grid_columnconfigure(0, weight=1)
        T.muted(card, caption).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        value = ctk.CTkLabel(card, text="—", font=T.F_BIG, text_color=T.TEXT)
        value.grid(row=1, column=0, sticky="w", padx=14)
        sub = ctk.CTkLabel(card, text="", font=T.F_SMALL, text_color=T.MUTED)
        sub.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 12))
        return value, sub

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        profile = self.app.active_profile()
        connected = bool(profile
                         and self.app.connection_state == "connected"
                         and self.app.connected_profile_id == profile["id"])

        value, sub = self._stat_ssh
        value.configure(text="Connected" if connected else "Disconnected",
                        text_color=T.OK_FG if connected else T.ERR_FG)
        sub.configure(text=(f"{profile['ssh_user']}@{profile['ssh_host']}"
                            if profile else "No profile selected"))

        value, sub = self._stat_db
        value.configure(text=profile["db_name"] if profile else "—")
        sub.configure(text=(f"{profile['db_user']}@{profile['db_host']}:{profile['db_port']}"
                            if profile else "Configure a connection"))

        stats = self.app.repo.backup_stats()
        last = stats["last"]
        value, sub = self._stat_last
        value.configure(text=last["created_at"][5:16] if last else "Never")
        sub.configure(text=(f"{T.human_size(last['size_bytes'])} · {last['db_name']}"
                            if last else "Run your first backup"))

        value, sub = self._stat_total
        value.configure(text=str(stats["count"]))
        sub.configure(text=f"{T.human_size(stats['total_size'])} stored locally")

        events = self.app.repo.recent_activity(8)
        lines = [f"{event['ts']}  {_LEVEL_ICONS.get(event['level'], '•')}  "
                 f"{event['message']}" for event in events]
        T.set_text(self.activity_box, "\n".join(lines) if lines
                   else "No activity recorded yet.")

        settings = self.app.settings
        try:
            keep = int(settings.get("retention_keep", "10"))
        except ValueError:
            keep = 10
        cleanup = (f"Delete remote copy: {'yes' if settings.get('delete_remote') == '1' else 'no'}"
                   f"  ·  Local retention: {'keep all' if keep <= 0 else f'keep last {keep}'}")
        values = {
            "profile": profile["name"] if profile else "—",
            "ssh": (f"{profile['ssh_user']}@{profile['ssh_host']}:{profile['ssh_port']}"
                    if profile else "—"),
            "auth": ("Private key" if profile and profile["auth_method"] == "key"
                     else "Password") if profile else "—",
            "db": (f"{profile['db_name']} as {profile['db_user']}" if profile else "—"),
            "format": settings.get("default_format", "custom"),
            "staging": settings.get("remote_staging_dir", ""),
            "local": settings.get("local_backup_dir", ""),
            "cleanup": cleanup,
        }
        for key, label in self._config_values.items():
            label.configure(text=values[key])

    def handle_event(self, event):
        if event.get("type") in ("connection", "backup_done", "restore_done", "activity"):
            self.refresh()