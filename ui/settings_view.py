"""Settings: directories/behavior cards + tabbed security/retention card."""
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core import security
from ui import theme as T

_FORMAT_HINTS = {
    "custom": "pg_dump -Fc  →  pg_restore  (recommended, compressed)",
    "plain": "pg_dump -Fp  →  psql -f  (plain SQL script)",
    "tar": "pg_dump -Ft  →  pg_restore  (tar archive)",
}


class SettingsView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        T.title(header, "⚙️ Settings").grid(row=0, column=0, sticky="w")
        T.muted(header, "Storage locations, dump behavior, keyring hygiene and retention"
                ).grid(row=1, column=0, sticky="w")

        # ------------------------------------------------------ top card grid
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        top.grid_columnconfigure(0, weight=1, uniform="settings")
        top.grid_columnconfigure(1, weight=1, uniform="settings")

        directories = T.card(top)
        directories.grid(row=0, column=0, sticky="nsew", padx=6)
        directories.grid_columnconfigure(0, weight=1)
        T.section(directories, "📁 Directories").grid(row=0, column=0, sticky="w",
                                                      padx=16, pady=(12, 6))
        T.muted(directories, "Remote Staging Folder").grid(row=1, column=0,
                                                           sticky="w", padx=16)
        self.staging_entry = T.entry(directories, placeholder="~/.pg_backups_staging")
        self.staging_entry.grid(row=2, column=0, sticky="ew", padx=16, pady=(2, 8))
        T.muted(directories, "Local Save Directory").grid(row=3, column=0,
                                                          sticky="w", padx=16)
        local_row = ctk.CTkFrame(directories, fg_color="transparent")
        local_row.grid(row=4, column=0, sticky="ew", padx=16, pady=(2, 14))
        local_row.grid_columnconfigure(0, weight=1)
        self.local_entry = T.entry(local_row, placeholder="~/PostgresBackups")
        self.local_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        T.secondary_button(local_row, "📂 Browse…", width=110,
                           command=self._browse_local_dir).grid(row=0, column=1)

        behavior = T.card(top)
        behavior.grid(row=0, column=1, sticky="nsew", padx=6)
        behavior.grid_columnconfigure(0, weight=1)
        T.section(behavior, "🧰 Backup Behavior").grid(row=0, column=0, sticky="w",
                                                       padx=16, pady=(12, 6))
        T.muted(behavior, "Default Dump Format").grid(row=1, column=0,
                                                      sticky="w", padx=16)
        self.format_menu = T.option_menu(behavior, values=["custom", "plain", "tar"],
                                         command=self._update_format_hint, width=200)
        self.format_menu.grid(row=2, column=0, sticky="w", padx=16, pady=(2, 4))
        self.format_hint = T.muted(behavior, "")
        self.format_hint.grid(row=3, column=0, sticky="w", padx=16, pady=(0, 8))
        self.delete_remote_switch = T.switch(behavior,
                                             "Delete remote copy after download")
        self.delete_remote_switch.grid(row=4, column=0, sticky="w",
                                       padx=16, pady=(0, 14))

        # --------------------------------------------- security / retention
        bottom = T.card(self)
        bottom.grid(row=2, column=0, sticky="nsew", padx=20, pady=(4, 8))
        bottom.grid_rowconfigure(0, weight=1)
        bottom.grid_columnconfigure(0, weight=1)
        tabs = T.tabview(bottom)
        tabs.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)

        security_tab = tabs.add("🛡️ Security & Keyring")
        security_tab.grid_columnconfigure(0, weight=1)
        self.keyring_pill = T.pill(security_tab, "Checking…", "muted")
        self.keyring_pill.grid(row=0, column=0, sticky="w", padx=8, pady=(8, 6))
        self.keyring_detail = T.muted(security_tab, "", wraplength=760, justify="left")
        self.keyring_detail.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))
        T.muted(security_tab,
                "SSH passwords, DB passwords and key passphrases are stored per profile "
                "in the OS credential store — never in SQLite. Host keys are verified "
                "against known_hosts with a strict RejectPolicy.",
                wraplength=760, justify="left").grid(row=2, column=0, sticky="w",
                                                     padx=8, pady=(0, 10))
        T.danger_button(security_tab, "🧹 Clear All Stored Passwords",
                        command=self._clear_passwords).grid(row=3, column=0,
                                                            sticky="w", padx=8, pady=(0, 8))

        retention_tab = tabs.add("🗑️ Retention Policy")
        retention_tab.grid_columnconfigure(1, weight=1)
        T.muted(retention_tab, "Keep last N local backups").grid(
            row=0, column=0, sticky="w", padx=(8, 18), pady=8)
        self.retention_entry = T.entry(retention_tab, placeholder="10", width=100)
        self.retention_entry.grid(row=0, column=1, sticky="w", pady=8)
        T.muted(retention_tab,
                "After each successful backup, older local files beyond this limit are "
                "deleted (0 disables cleanup).",
                wraplength=760, justify="left").grid(row=1, column=0, columnspan=2,
                                                     sticky="w", padx=8, pady=(0, 10))
        T.secondary_button(retention_tab, "🧹 Apply Cleanup Now",
                           command=self._apply_cleanup).grid(row=2, column=0,
                                                             columnspan=2, sticky="w",
                                                             padx=8, pady=(0, 8))

        # -------------------------------------------------------- action bar
        action_bar = ctk.CTkFrame(self, fg_color="transparent")
        action_bar.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 16))
        T.primary_button(action_bar, "💾 Save Changes", command=self._save).grid(
            row=0, column=0, padx=(0, 8))
        T.secondary_button(action_bar, "↩️ Discard", command=self._discard).grid(
            row=0, column=1, padx=(0, 14))
        self.status_label = T.muted(action_bar, "")
        self.status_label.grid(row=0, column=2, sticky="w")

    # ----------------------------------------------------------------- helpers
    def _browse_local_dir(self):
        path = filedialog.askdirectory(parent=self, title="Select local save directory")
        if path:
            self.local_entry.delete(0, "end")
            self.local_entry.insert(0, path)

    def _update_format_hint(self, value):
        self.format_hint.configure(text=_FORMAT_HINTS.get(value, ""))

    def _parse_retention(self):
        try:
            keep = int(self.retention_entry.get().strip() or "0")
            if keep < 0:
                raise ValueError
            return keep
        except ValueError:
            messagebox.showwarning("Invalid retention",
                                   "Retention must be an integer ≥ 0.", parent=self)
            return None

    # ----------------------------------------------------------------- actions
    def _save(self):
        staging = self.staging_entry.get().strip()
        local = self.local_entry.get().strip()
        if not staging or not local:
            messagebox.showwarning("Missing directories",
                                   "Both staging and local directories are required.",
                                   parent=self)
            return
        keep = self._parse_retention()
        if keep is None:
            return
        self.app.repo.save_settings({
            "remote_staging_dir": staging,
            "local_backup_dir": local,
            "default_format": self.format_menu.get(),
            "delete_remote": "1" if self.delete_remote_switch.get() else "0",
            "retention_keep": str(keep),
        })
        self.app.reload_settings()
        self.app.log("success", "Settings saved.")
        self.app.refresh_views()
        self.status_label.configure(text="✔ Saved", text_color=T.OK_FG)

    def _discard(self):
        self.refresh()
        self.status_label.configure(text="↩️ Reverted to saved values", text_color=T.MUTED)

    def _clear_passwords(self):
        if not messagebox.askyesno(
                "Clear stored passwords",
                "Remove every SSH/DB password and key passphrase from the OS "
                "keyring for all profiles?", parent=self):
            return
        ids = [p["id"] for p in self.app.repo.list_profiles()]
        cleared = security.clear_all_secrets(ids)
        self.app.log("warn", f"Cleared {cleared} stored credential(s) from the keyring.")
        messagebox.showinfo("Keyring cleared",
                            f"{cleared} credential(s) removed.", parent=self)

    def _apply_cleanup(self):
        keep = self._parse_retention()
        if keep is None:
            return
        if keep <= 0:
            messagebox.showinfo("Retention disabled",
                                "A limit of 0 disables cleanup.", parent=self)
            return
        removed = self.app.repo.enforce_retention(keep)
        for row in removed:
            try:
                path = row.get("local_path")
                if path and os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
        self.app.log("info", f"Manual retention cleanup removed {len(removed)} backup(s).")
        self.app.refresh_views()
        messagebox.showinfo("Cleanup complete",
                            f"Removed {len(removed)} old backup(s).", parent=self)

    # ----------------------------------------------------------------- refresh
    def refresh(self):
        settings = self.app.settings
        self.staging_entry.delete(0, "end")
        self.staging_entry.insert(0, settings.get("remote_staging_dir", ""))
        self.local_entry.delete(0, "end")
        self.local_entry.insert(0, settings.get("local_backup_dir", ""))
        self.format_menu.set(settings.get("default_format", "custom"))
        self._update_format_hint(self.format_menu.get())
        if settings.get("delete_remote") == "1":
            self.delete_remote_switch.select()
        else:
            self.delete_remote_switch.deselect()
        self.retention_entry.delete(0, "end")
        self.retention_entry.insert(0, settings.get("retention_keep", "10"))
        available, detail = security.keyring_status()
        T.set_pill(self.keyring_pill,
                   "🟢 Keyring available" if available else "🔴 Keyring unavailable",
                   "ok" if available else "err")
        self.keyring_detail.configure(text=detail)

    def handle_event(self, event):
        # The settings page is event-independent; it refreshes on explicit
        # saves/profile changes so unsaved edits are never clobbered.
        return