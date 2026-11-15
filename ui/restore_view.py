"""Restore: 3-step cards — source, target, confirm/execute with tabbed output."""
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from ui import theme as T

_LOCAL_TAB = "📂 Browse Local File"
_HISTORY_TAB = "🗂️ Pick from Backup History"


# class RestoreView(ctk.CTkFrame):
#     def __init__(self, master, app):
#         super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
#         self.app = app
#         self._running = False
#         self._mode = "determinate"
#         self._history_map = {}
#         self._profile_map = {}
#         self.grid_columnconfigure(0, weight=1)
#         self.grid_rowconfigure(3, weight=1)
#
#         header = ctk.CTkFrame(self, fg_color="transparent")
#         header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
#         T.title(header, "📥 Restore").grid(row=0, column=0, sticky="w")
#         T.muted(header, "Upload a backup over SFTP and apply it with pg_restore or psql"
#                 ).grid(row=1, column=0, sticky="w")
#
#         # ---------------------------------------------------- step 1: source
#         step1 = T.card(self)
#         step1.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
#         step1.grid_columnconfigure(0, weight=1)
#         T.section(step1, " ❶ Select Backup Source").grid(row=0, column=0,
#                                                         sticky="w", padx=16, pady=(12, 4))
#         self.source_tabs = T.tabview(step1, command=self._update_source_label)
#         self.source_tabs.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
#
#         local_tab = self.source_tabs.add(_LOCAL_TAB)
#         local_tab.grid_columnconfigure(0, weight=1)
#         self.local_entry = T.entry(local_tab, placeholder="/path/to/backup.dump or .sql")
#         self.local_entry.grid(row=0, column=0, sticky="ew", padx=6, pady=8)
#         self.local_entry.bind("<KeyRelease>", lambda _e: self._update_source_label())
#         T.secondary_button(local_tab, "📂 Browse…", width=110,
#                            command=self._browse_local).grid(row=0, column=1, padx=6)
#
#         history_tab = self.source_tabs.add(_HISTORY_TAB)
#         history_tab.grid_columnconfigure(0, weight=1)
#         self.history_menu = T.option_menu(history_tab, values=["No backups recorded"],
#                                           command=lambda _v: self._update_source_label())
#         self.history_menu.grid(row=0, column=0, sticky="ew", padx=6, pady=8)
#         T.secondary_button(history_tab, "↻", width=44,
#                            command=self._refresh_history).grid(row=0, column=1, padx=6)
#
#         self.source_label = T.muted(step1, "Selected source: —")
#         self.source_label.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 12))
#
#         # ---------------------------------------------------- step 2: target
#         step2 = T.card(self)
#         step2.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
#         step2.grid_columnconfigure(1, weight=1)
#         T.section(step2, " ❷ Target Connection & Database").grid(
#             row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 6))
#         T.muted(step2, "Connection profile").grid(row=1, column=0, sticky="w",
#                                                   padx=(16, 18), pady=5)
#         self.profile_menu = T.option_menu(step2, values=["No profiles saved"],
#                                           command=self._on_profile_changed)
#         self.profile_menu.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=5)
#         T.muted(step2, "Target database").grid(row=2, column=0, sticky="w",
#                                                padx=(16, 18), pady=5)
#         self.db_entry = T.entry(step2, placeholder="database to restore into")
#         self.db_entry.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=5)
#         T.muted(step2, "The backup is applied to this database on the selected server."
#                 ).grid(row=3, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 12))
#
#         # --------------------------------------------------- step 3: execute
#         step3 = T.card(self)
#         step3.grid(row=3, column=0, sticky="nsew", padx=20, pady=(4, 16))
#         step3.grid_columnconfigure(0, weight=1)
#         step3.grid_rowconfigure(4, weight=1)
#         T.section(step3, " ❸ Confirm & Execute").grid(row=0, column=0,
#                                                      sticky="w", padx=16, pady=(12, 6))
#
#         banner = ctk.CTkFrame(step3, fg_color=T.WARN_BG, corner_radius=8)
#         banner.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
#         ctk.CTkLabel(banner, text=("⚠️  Destructive operation: pg_restore runs with "
#                                    "--clean --if-exists and psql with ON_ERROR_STOP. "
#                                    "Existing objects in the target database may be "
#                                    "dropped and overwritten."),
#                      font=T.F_SMALL, text_color=T.WARN_FG, justify="left",
#                      wraplength=920).grid(row=0, column=0, sticky="w", padx=12, pady=8)
#
#         self.confirm_cb = T.checkbox(step3, text=("I understand existing objects in the "
#                                                   "target database may be dropped/overwritten."),
#                                      command=self._toggle_execute)
#         self.confirm_cb.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 8))
#
#         controls = ctk.CTkFrame(step3, fg_color="transparent")
#         controls.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 8))
#         controls.grid_columnconfigure(2, weight=1)
#         self.restore_btn = T.primary_button(controls, "📥 Restore Database",
#                                             command=self._execute)
#         self.restore_btn.configure(state="disabled")
#         self.restore_btn.grid(row=0, column=0, padx=(0, 8))
#         self.cancel_btn = T.danger_button(controls, "⏹️ Cancel", command=self._cancel)
#         self.cancel_btn.configure(state="disabled")
#         self.cancel_btn.grid(row=0, column=1, padx=(0, 14))
#         self.progress_bar = T.progress(controls, height=14)
#         self.progress_bar.grid(row=0, column=2, sticky="ew", padx=(0, 14))
#         self.progress_bar.set(0)
#         self.status_label = ctk.CTkLabel(controls, text="Idle", font=T.F_MONO,
#                                          text_color=T.MUTED, width=220, anchor="e")
#         self.status_label.grid(row=0, column=3)
#
#         output_tabs = T.tabview(step3)
#         output_tabs.grid(row=4, column=0, sticky="nsew", padx=12, pady=(0, 12))
#         output_tab = output_tabs.add("📟 Restore Output")
#         output_tab.grid_rowconfigure(0, weight=1)
#         output_tab.grid_columnconfigure(0, weight=1)
#         self.console = T.log_box(output_tab, height=130)
#         self.console.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
#         T.append_log(self.console, "Restore console ready.")
#         plan_tab = output_tabs.add("🧾 Execution Plan")
#         plan_tab.grid_rowconfigure(0, weight=1)
#         plan_tab.grid_columnconfigure(0, weight=1)
#         self.plan_box = T.log_box(plan_tab, height=130)
#         self.plan_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
#         T.set_text(self.plan_box, "The execution plan appears here when a restore starts.")

class RestoreView(ctk.CTkFrame):
    def __init__(self, master, app):
            super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
            self.app = app
            self._running = False
            self._mode = "determinate"
            self._history_map = {}
            self._profile_map = {}
            self.grid_columnconfigure(0, weight=1)
            self.grid_rowconfigure(2, weight=1)

            header = ctk.CTkFrame(self, fg_color="transparent")
            header.grid(row=0, column=0, sticky="ew", padx=20, pady=(12, 6))
            T.title(header, "📥 Restore").grid(row=0, column=0, sticky="w")
            T.muted(header, "Upload a backup over SFTP and apply it with pg_restore or psql"
                    ).grid(row=1, column=0, sticky="w")

            # ---------------------------------------- top row: step 1 & step 2 side-by-side
            top_row = ctk.CTkFrame(self, fg_color="transparent")
            top_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
            top_row.grid_columnconfigure(0, weight=1, uniform="restore_top")
            top_row.grid_columnconfigure(1, weight=1, uniform="restore_top")

            # ---------------------------------------------------- step 1: source
            step1 = T.card(top_row)
            step1.grid(row=0, column=0, sticky="nsew", padx=6)
            step1.grid_columnconfigure(0, weight=1)
            T.section(step1, " ❶ Select Backup Source").grid(
                row=0, column=0, sticky="w", padx=14, pady=(10, 2))

            # Explicit compact height prevents CTkTabview from hogging vertical space
            self.source_tabs = T.tabview(step1, height=95, command=self._update_source_label)
            self.source_tabs.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 2))

            local_tab = self.source_tabs.add(_LOCAL_TAB)
            local_tab.grid_columnconfigure(0, weight=1)
            self.local_entry = T.entry(local_tab, placeholder="/path/to/backup.dump or .sql")
            self.local_entry.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
            self.local_entry.bind("<KeyRelease>", lambda _e: self._update_source_label())
            T.secondary_button(local_tab, "📂 Browse…", width=96,
                               command=self._browse_local).grid(row=0, column=1, padx=4)

            history_tab = self.source_tabs.add(_HISTORY_TAB)
            history_tab.grid_columnconfigure(0, weight=1)
            self.history_menu = T.option_menu(history_tab, values=["No backups recorded"],
                                              command=lambda _v: self._update_source_label())
            self.history_menu.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
            T.secondary_button(history_tab, "↻", width=38,
                               command=self._refresh_history).grid(row=0, column=1, padx=4)

            self.source_label = T.muted(step1, "Selected source: —")
            self.source_label.grid(row=2, column=0, sticky="w", padx=14, pady=(2, 10))

            # ---------------------------------------------------- step 2: target
            step2 = T.card(top_row)
            step2.grid(row=0, column=1, sticky="nsew", padx=6)
            step2.grid_columnconfigure(1, weight=1)
            T.section(step2, " ❷ Target Connection & Database").grid(
                row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 6))
            T.muted(step2, "Profile").grid(row=1, column=0, sticky="w",
                                           padx=(14, 12), pady=4)
            self.profile_menu = T.option_menu(step2, values=["No profiles saved"],
                                              command=self._on_profile_changed)
            self.profile_menu.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=4)
            T.muted(step2, "Database").grid(row=2, column=0, sticky="w",
                                            padx=(14, 12), pady=4)
            self.db_entry = T.entry(step2, placeholder="database to restore into")
            self.db_entry.grid(row=2, column=1, sticky="ew", padx=(0, 14), pady=4)
            T.muted(step2, "Applied directly to this database on the selected server."
                    ).grid(row=3, column=0, columnspan=2, sticky="w", padx=14, pady=(4, 10))

            # --------------------------------------------------- step 3: execute
            step3 = T.card(self)
            step3.grid(row=2, column=0, sticky="nsew", padx=20, pady=(4, 14))
            step3.grid_columnconfigure(0, weight=1)
            step3.grid_rowconfigure(4, weight=1)
            T.section(step3, " ❸ Confirm & Execute").grid(
                row=0, column=0, sticky="w", padx=14, pady=(10, 4))

            banner = ctk.CTkFrame(step3, fg_color=T.WARN_BG, corner_radius=8)
            banner.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
            banner.grid_columnconfigure(0, weight=1)
            warn_lbl = ctk.CTkLabel(
                banner,
                text=("⚠️  Destructive operation: pg_restore runs with --clean --if-exists "
                      "and psql with ON_ERROR_STOP. Existing objects may be overwritten."),
                font=T.F_SMALL, text_color=T.WARN_FG, justify="left", wraplength=620)
            warn_lbl.grid(row=0, column=0, sticky="ew", padx=10, pady=6)
            # Dynamically adjust wraplength on resize so text never clips or forces overflow
            banner.bind("<Configure>", lambda e: warn_lbl.configure(wraplength=max(300, e.width - 24)))

            self.confirm_cb = T.checkbox(
                step3,
                text="I understand existing objects in the target database may be dropped/overwritten.",
                command=self._toggle_execute)
            self.confirm_cb.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 6))

            controls = ctk.CTkFrame(step3, fg_color="transparent")
            controls.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 6))
            controls.grid_columnconfigure(2, weight=1)
            self.restore_btn = T.primary_button(controls, "📥 Restore Database",
                                                command=self._execute)
            self.restore_btn.configure(state="disabled")
            self.restore_btn.grid(row=0, column=0, padx=(0, 8))
            self.cancel_btn = T.danger_button(controls, "⏹️ Cancel", command=self._cancel)
            self.cancel_btn.configure(state="disabled")
            self.cancel_btn.grid(row=0, column=1, padx=(0, 12))
            self.progress_bar = T.progress(controls, height=14)
            self.progress_bar.grid(row=0, column=2, sticky="ew", padx=(0, 12))
            self.progress_bar.set(0)
            self.status_label = ctk.CTkLabel(controls, text="Idle", font=T.F_MONO,
                                             text_color=T.MUTED, width=180, anchor="e")
            self.status_label.grid(row=0, column=3)

            output_tabs = T.tabview(step3)
            output_tabs.grid(row=4, column=0, sticky="nsew", padx=10, pady=(0, 10))
            output_tab = output_tabs.add("📟 Restore Output")
            output_tab.grid_rowconfigure(0, weight=1)
            output_tab.grid_columnconfigure(0, weight=1)
            self.console = T.log_box(output_tab)
            self.console.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
            T.append_log(self.console, "Restore console ready.")

            plan_tab = output_tabs.add("🧾 Execution Plan")
            plan_tab.grid_rowconfigure(0, weight=1)
            plan_tab.grid_columnconfigure(0, weight=1)
            self.plan_box = T.log_box(plan_tab)
            self.plan_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
            T.set_text(self.plan_box, "The execution plan appears here when a restore starts.")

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

    # ----------------------------------------------------------------- helpers
    def _browse_local(self):
        path = filedialog.askopenfilename(
            parent=self, title="Select backup file",
            filetypes=[("PostgreSQL backups", "*.dump *.sql *.tar"),
                       ("All files", "*.*")])
        if path:
            self.local_entry.delete(0, "end")
            self.local_entry.insert(0, path)
            self._update_source_label()

    def _current_source(self):
        if self.source_tabs.get() == _LOCAL_TAB:
            return self.local_entry.get().strip()
        backup = self._history_map.get(self.history_menu.get())
        return backup["local_path"] if backup else ""

    def _update_source_label(self):
        source = self._current_source()
        # self.source_label.configure(text=f"Selected source: {source or '—'}")
        if not source:
            self.source_label.configure(text="Selected source: —", text_color=T.MUTED)
        elif os.path.isfile(source):
            size = T.human_size(os.path.getsize(source))
            self.source_label.configure(
                text=f"✔ Ready: {os.path.basename(source)} ({size})",
                text_color=T.OK_FG
            )
        else:
            self.source_label.configure(
                text=f"✖ File not found: {source}",
                text_color=T.ERR_FG
            )

    def _on_profile_changed(self, name):
        profile = self._profile_map.get(name)
        if profile:
            self.db_entry.delete(0, "end")
            self.db_entry.insert(0, profile["db_name"])

    def _toggle_execute(self):
        enabled = bool(self.confirm_cb.get()) and not self._running
        self.restore_btn.configure(state="normal" if enabled else "disabled")

    def _selected_profile(self):
        return self._profile_map.get(self.profile_menu.get())

    def preselect_backup(self, backup_id):
        self._refresh_history()
        for display, backup in self._history_map.items():
            if backup["id"] == backup_id:
                self.history_menu.set(display)
                self.source_tabs.set(_HISTORY_TAB)
                self._update_source_label()
                return

    # ----------------------------------------------------------------- execute
    def _execute(self):
        source = self._current_source()
        if not source or not os.path.isfile(source):
            messagebox.showwarning("Missing source",
                                   "Select an existing backup file first.", parent=self)
            return
        profile = self._selected_profile()
        if not profile:
            messagebox.showwarning("Missing profile",
                                   "Select a target connection profile.", parent=self)
            return
        target_db = self.db_entry.get().strip()
        if not target_db:
            messagebox.showwarning("Missing database",
                                   "Enter the target database name.", parent=self)
            return
        if not self.confirm_cb.get():
            messagebox.showwarning("Confirmation required",
                                   "Tick the confirmation checkbox to proceed.",
                                   parent=self)
            return
        if not messagebox.askyesno(
                "Confirm destructive restore",
                f"Restore '{os.path.basename(source)}' into '{target_db}' on "
                f"{profile['ssh_host']}?\n\nExisting objects may be dropped.",
                parent=self):
            return
        self.app.engine.start_restore(profile, self.app.secrets_for(profile["id"]),
                                      self.app.settings, source, target_db)

    def _cancel(self):
        self.app.engine.cancel_restore()

    # ----------------------------------------------------------------- refresh
    def refresh(self):
        profiles = self.app.repo.list_profiles()
        self._profile_map = {p["name"]: p for p in profiles}
        current = self.profile_menu.get()
        if profiles:
            names = list(self._profile_map)
            self.profile_menu.configure(values=names, state="normal")
            if current not in names:
                active = self.app.active_profile()
                chosen = active["name"] if active else names[0]
                self.profile_menu.set(chosen)
                if not self.db_entry.get().strip():
                    self._on_profile_changed(chosen)
        else:
            self.profile_menu.configure(values=["No profiles saved"], state="disabled")
            self.profile_menu.set("No profiles saved")
        self._refresh_history()

    def _refresh_history(self):
        backups = self.app.repo.list_backups()
        current = self.history_menu.get()
        self._history_map = {}
        for backup in backups:
            display = (f"#{backup['id']} · {backup['filename']} · "
                       f"{T.human_size(backup['size_bytes'])} · {backup['created_at']}")
            self._history_map[display] = backup
        if self._history_map:
            values = list(self._history_map)
            self.history_menu.configure(values=values, state="normal")
            if current not in values:
                self.history_menu.set(values[0])
        else:
            self.history_menu.configure(values=["No backups recorded"], state="disabled")
            self.history_menu.set("No backups recorded")
        self._update_source_label()

    # ------------------------------------------------------------------ events
    def handle_event(self, event):
        etype = event.get("type")
        if etype == "backup_done":
            self._refresh_history()
        elif etype == "restore_started":
            self._running = True
            self.restore_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
            self.status_label.configure(text="Starting…", text_color=T.MUTED)
            self._set_indeterminate()
            T.set_text(self.plan_box, event.get("plan", ""))
            T.append_log(self.console, f"──── Restore job · {T.stamp()} ────")
        elif etype == "restore_log":
            T.append_log(self.console, event["line"])
        elif etype == "restore_progress":
            if event["stage"] == "upload":
                percent = event.get("percent") or 0.0
                self._set_determinate(percent)
                self.status_label.configure(
                    text=(f"Uploading {percent:.0%} "
                          f"({T.human_size(event['bytes'])}/{T.human_size(event['total'])})"),
                    text_color=T.TEXT)
            else:
                self._set_indeterminate()
                self.status_label.configure(text="Applying restore…", text_color=T.MUTED)
        elif etype == "restore_done":
            self._running = False
            self.cancel_btn.configure(state="disabled")
            self._toggle_execute()
            if event.get("success"):
                self._set_determinate(1.0)
                self.status_label.configure(text="✔ Restore complete", text_color=T.OK_FG)
                messagebox.showinfo("Restore complete",
                                    f"Database '{event.get('target_db', '')}' was "
                                    "restored successfully.", parent=self)
            elif event.get("cancelled"):
                self._set_determinate(0.0)
                self.status_label.configure(text="⏹ Cancelled", text_color=T.WARN_FG)
            else:
                self._set_determinate(0.0)
                self.status_label.configure(text="✖ Failed", text_color=T.ERR_FG)
                messagebox.showerror("Restore failed", event.get("error", ""), parent=self)