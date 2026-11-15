"""Backups: target summary, persistent action row, tabbed console/history card."""
import customtkinter as ctk
from tkinter import messagebox

from ui import theme as T


# Change class signature and grid config at the top of BackupsView:
class BackupsView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
        self.app = app
        self._mode = "determinate"
        self._history_signature = None
        self._search_after_id = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        # ... (rest of __init__ remains identical, except replace the search_entry bind:)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        T.title(header, "🔄 Backups").grid(row=0, column=0, sticky="w")
        T.muted(header, "Dump remotely with pg_dump, then pull the artifact home over SFTP"
                ).grid(row=1, column=0, sticky="w")

        # ------------------------------------------------------- target summary
        summary = T.card(self)
        summary.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
        summary.grid_columnconfigure(1, weight=1)
        self._summary_labels = {}
        rows = [("Profile", "profile"), ("SSH endpoint", "ssh"),
                ("Database", "db"), ("Dump format", "format"),
                ("Local directory", "local")]
        for index, (caption, key) in enumerate(rows):
            T.muted(summary, caption).grid(row=index, column=0, sticky="w",
                                           padx=(16, 18), pady=3)
            label = T.body(summary, "—", anchor="w")
            label.grid(row=index, column=1, sticky="w", pady=3)
            self._summary_labels[key] = label
        self.summary_pill = T.pill(summary, "🔴 Disconnected", "err")
        self.summary_pill.grid(row=0, column=2, rowspan=2, padx=16, pady=8, sticky="ne")

        # ---------------------------------------------------------- action row
        actions = T.card(self)
        actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        actions.grid_columnconfigure(2, weight=1)
        self.create_btn = T.primary_button(actions, "➕ Create Backup",
                                           command=self._create_backup)
        self.create_btn.grid(row=0, column=0, padx=(16, 8), pady=14)
        self.cancel_btn = T.danger_button(actions, "⏹️ Cancel Backup",
                                          command=self._cancel_backup)
        self.cancel_btn.configure(state="disabled")
        self.cancel_btn.grid(row=0, column=1, padx=(0, 14), pady=14)
        self.progress_bar = T.progress(actions, height=14)
        self.progress_bar.grid(row=0, column=2, sticky="ew", padx=(0, 14), pady=14)
        self.progress_bar.set(0)
        self.status_label = ctk.CTkLabel(actions, text="Idle", font=T.F_MONO,
                                         text_color=T.MUTED, width=280, anchor="e")
        self.status_label.grid(row=0, column=3, padx=(0, 16), pady=14)

        # ------------------------------------------------- console / history
        bottom = T.card(self)
        bottom.grid(row=3, column=0, sticky="nsew", padx=20, pady=(4, 16))
        bottom.grid_rowconfigure(0, weight=1)
        bottom.grid_columnconfigure(0, weight=1)
        tabs = T.tabview(bottom)
        tabs.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

        console_tab = tabs.add("📟 Live Console Log")
        console_tab.grid_rowconfigure(0, weight=1)
        console_tab.grid_columnconfigure(0, weight=1)
        self.console = T.log_box(console_tab)
        self.console.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        T.append_log(self.console, "Console ready. Start a backup to stream pg_dump output.")

        history_tab = tabs.add("📦 Saved Backups")
        history_tab.grid_rowconfigure(1, weight=1)
        history_tab.grid_columnconfigure(0, weight=1)
        search_row = ctk.CTkFrame(history_tab, fg_color="transparent")
        search_row.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 6))
        search_row.grid_columnconfigure(0, weight=1)
        self.search_entry = T.entry(search_row, placeholder="🔍 Search filename, database or profile…")
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        # self.search_entry.bind("<KeyRelease>", lambda _event: self._refresh_history())

        self.search_entry.bind("<KeyRelease>", self._on_search_key)

        T.secondary_button(search_row, "↻ Refresh", width=100,
                           command=self._refresh_history).grid(row=0, column=1)
        self.history_list = T.scroll(history_tab)
        self.history_list.grid(row=1, column=0, sticky="nsew", padx=4, pady=(0, 4))
        self.history_list.grid_columnconfigure(0, weight=1)

    # ------------------------------------------------------------ progress util
    def _set_indeterminate(self):
        if self._mode != "indeterminate":
            self.progress_bar.stop()
            self.progress_bar.configure(mode="indeterminate")
            self.progress_bar.start()
            self._mode = "indeterminate"

    def _set_determinate(self, value):
        if self._mode != "determinate":
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate")
            self._mode = "determinate"
        self.progress_bar.set(value)

    # ----------------------------------------------------------------- actions
    def _create_backup(self):
        profile = self.app.active_profile()
        if not profile:
            messagebox.showwarning("No profile",
                                   "Create and select a connection profile first.",
                                   parent=self)
            return
        self.app.engine.start_backup(profile, self.app.secrets_for(profile["id"]),
                                     self.app.settings)

    def _cancel_backup(self):
        self.app.engine.cancel_backup()

    def _goto_restore(self, backup_id):
        self.app.views["restore"].preselect_backup(backup_id)
        self.app.show_page("restore")

    # ----------------------------------------------------------------- refresh
    def refresh(self):
        self._refresh_summary()
        self._refresh_history()

    def _refresh_summary(self):
        profile = self.app.active_profile()
        settings = self.app.settings
        values = {
            "profile": profile["name"] if profile else "—",
            "ssh": (f"{profile['ssh_user']}@{profile['ssh_host']}:{profile['ssh_port']}"
                    if profile else "—"),
            "db": (f"{profile['db_name']} ({profile['db_user']}@"
                   f"{profile['db_host']}:{profile['db_port']})") if profile else "—",
            "format": settings.get("default_format", "custom"),
            "local": settings.get("local_backup_dir", ""),
        }
        for key, label in self._summary_labels.items():
            label.configure(text=values[key])
        connected = bool(profile
                         and self.app.connection_state == "connected"
                         and self.app.connected_profile_id == profile["id"])
        T.set_pill(self.summary_pill,
                   "🟢 Connected" if connected else "🔴 Disconnected",
                   "ok" if connected else "err")

    # def _refresh_history(self):
    #     for child in self.history_list.winfo_children():
    #         child.destroy()
    #     backups = self.app.repo.list_backups(self.search_entry.get().strip())
    #     if not backups:
    #         T.muted(self.history_list, "No backups recorded yet.").grid(
    #             row=0, column=0, sticky="w", padx=8, pady=8)
    #         return
    #     for index, backup in enumerate(backups):
    #         row = ctk.CTkFrame(self.history_list, fg_color=T.SURFACE,
    #                            corner_radius=8, border_width=1, border_color=T.BORDER)
    #         row.grid(row=index, column=0, sticky="ew", pady=3)
    #         row.grid_columnconfigure(0, weight=1)
    #         info = ctk.CTkFrame(row, fg_color="transparent")
    #         info.grid(row=0, column=0, sticky="ew", padx=12, pady=8)
    #         ctk.CTkLabel(info, text=backup["filename"], font=(T.FONT, 13, "bold"),
    #                      text_color=T.TEXT, anchor="w").grid(row=0, column=0, sticky="w")
    #         ctk.CTkLabel(info, text=(f"{backup['db_name']} · {backup['profile_name']} · "
    #                                  f"{backup['created_at']} · "
    #                                  f"{T.human_size(backup['size_bytes'])}"),
    #                      font=T.F_SMALL, text_color=T.MUTED,
    #                      anchor="w").grid(row=1, column=0, sticky="w")
    #         T.pill(row, "✔ success", "ok").grid(row=0, column=1, padx=8)
    #         T.secondary_button(row, "Restore →", width=96,
    #                            command=lambda bid=backup["id"]: self._goto_restore(bid)
    #                            ).grid(row=0, column=2, padx=(0, 12))

    def _on_search_key(self, _event):
        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
        self._search_after_id = self.after(150, self._refresh_history)

    def _refresh_history(self):
        self._search_after_id = None
        backups = self.app.repo.list_backups(self.search_entry.get().strip())
        signature = tuple((b["id"], b["filename"], b["size_bytes"]) for b in backups)
        if signature == self._history_signature:
            return
        self._history_signature = signature

        for child in self.history_list.winfo_children():
            child.destroy()

        if not backups:
            T.muted(self.history_list, "No backups recorded yet.").grid(
                row=0, column=0, sticky="w", padx=8, pady=8)
            return

        for index, backup in enumerate(backups):
            row = ctk.CTkFrame(self.history_list, fg_color=T.SURFACE,
                               corner_radius=8, border_width=1, border_color=T.BORDER)
            row.grid(row=index, column=0, sticky="ew", pady=3)
            row.grid_columnconfigure(0, weight=1)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.grid(row=0, column=0, sticky="ew", padx=12, pady=8)
            ctk.CTkLabel(info, text=backup["filename"], font=(T.FONT, 13, "bold"),
                         text_color=T.TEXT, anchor="w").grid(row=0, column=0, sticky="w")
            ctk.CTkLabel(info, text=(f"{backup['db_name']} · {backup['profile_name']} · "
                                     f"{backup['created_at']} · "
                                     f"{T.human_size(backup['size_bytes'])}"),
                         font=T.F_SMALL, text_color=T.MUTED,
                         anchor="w").grid(row=1, column=0, sticky="w")
            T.pill(row, "✔ success", "ok").grid(row=0, column=1, padx=8)
            T.secondary_button(row, "Restore →", width=96,
                               command=lambda bid=backup["id"]: self._goto_restore(bid)
                               ).grid(row=0, column=2, padx=(0, 12))

    # ------------------------------------------------------------------ events
    def handle_event(self, event):
        etype = event.get("type")
        if etype == "connection":
            self._refresh_summary()
        elif etype == "backup_started":
            self.create_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
            self.status_label.configure(text="Starting…", text_color=T.MUTED)
            self._set_indeterminate()
            T.append_log(self.console, f"──── Backup job · {T.stamp()} ────")
        elif etype == "backup_log":
            T.append_log(self.console, event["line"])
        elif etype == "backup_progress":
            if event["stage"] == "dump":
                self._set_indeterminate()
                self.status_label.configure(
                    text=f"Dumping… {T.human_size(event['bytes'])}",
                    text_color=T.MUTED)
            else:
                percent = event.get("percent") or 0.0
                self._set_determinate(percent)
                self.status_label.configure(
                    text=(f"Downloading {percent:.0%} "
                          f"({T.human_size(event['bytes'])}/{T.human_size(event['total'])})"),
                    text_color=T.TEXT)
        elif etype == "backup_done":
            self.create_btn.configure(state="normal")
            self.cancel_btn.configure(state="disabled")
            if event.get("success"):
                self._set_determinate(1.0)
                self.status_label.configure(text="✔ Backup complete", text_color=T.OK_FG)
            elif event.get("cancelled"):
                self._set_determinate(0.0)
                self.status_label.configure(text="⏹ Cancelled", text_color=T.WARN_FG)
            else:
                self._set_determinate(0.0)
                self.status_label.configure(text="✖ Failed", text_color=T.ERR_FG)
                messagebox.showerror("Backup failed", event.get("error", ""), parent=self)
            self._refresh_history()
            self._refresh_summary()