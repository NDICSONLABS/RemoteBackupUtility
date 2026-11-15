"""Connections: master-detail profile list + tabbed credentials editor card."""
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core import security
from ui import theme as T


class ConnectionsView(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.CANVAS, corner_radius=0)
        self.app = app
        self.current_id = None
        self._profile_buttons = {}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(16, 8))
        T.title(header, "🔌 Connections").grid(row=0, column=0, sticky="w")
        T.muted(header, "Manage SSH + PostgreSQL profiles; secrets live in the OS keyring"
                ).grid(row=1, column=0, sticky="w")

        # ------------------------------------------------------- master list
        list_card = T.card(self, width=300)
        list_card.grid(row=1, column=0, sticky="nsew", padx=(20, 8), pady=(4, 16))
        list_card.grid_propagate(False)
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(1, weight=1)
        list_header = ctk.CTkFrame(list_card, fg_color="transparent")
        list_header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        list_header.grid_columnconfigure(0, weight=1)
        T.section(list_header, "Saved Profiles").grid(row=0, column=0, sticky="w")
        T.primary_button(list_header, "+ New", width=76,
                         command=self._new_profile).grid(row=0, column=1)
        self.profile_list = T.scroll(list_card)
        self.profile_list.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.profile_list.grid_columnconfigure(0, weight=1)
        T.danger_button(list_card, "🗑️ Delete Selected Profile",
                        command=self._delete_profile).grid(row=2, column=0,
                                                           sticky="ew", padx=12, pady=12)

        # ------------------------------------------------------ detail editor
        editor = T.card(self)
        editor.grid(row=1, column=1, sticky="nsew", padx=(8, 20), pady=(4, 16))
        editor.grid_columnconfigure(0, weight=1)
        editor.grid_rowconfigure(2, weight=1)

        editor_header = ctk.CTkFrame(editor, fg_color="transparent")
        editor_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
        editor_header.grid_columnconfigure(0, weight=1)
        T.section(editor_header, "Profile Editor").grid(row=0, column=0, sticky="w")
        self.editor_pill = T.pill(editor_header, "🔴 Disconnected", "err")
        self.editor_pill.grid(row=0, column=1)

        name_row = ctk.CTkFrame(editor, fg_color="transparent")
        name_row.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        name_row.grid_columnconfigure(1, weight=1)
        T.muted(name_row, "Profile name").grid(row=0, column=0, padx=(0, 14))
        self.name_entry = T.entry(name_row, placeholder="e.g. Production EU")
        self.name_entry.grid(row=0, column=1, sticky="ew")

        tabs = T.tabview(editor)
        tabs.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 6))

        # ---------------------------------------------------------- SSH tab
        ssh_tab = tabs.add("🔗 SSH Settings")
        ssh_tab.grid_columnconfigure(1, weight=1)
        T.muted(ssh_tab, "Host").grid(row=0, column=0, sticky="w", padx=(8, 18), pady=6)
        self.ssh_host_entry = T.entry(ssh_tab, placeholder="db.example.com")
        self.ssh_host_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=6)
        T.muted(ssh_tab, "Port").grid(row=1, column=0, sticky="w", padx=(8, 18), pady=6)
        self.ssh_port_entry = T.entry(ssh_tab, placeholder="22")
        self.ssh_port_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=6)
        T.muted(ssh_tab, "Username").grid(row=2, column=0, sticky="w", padx=(8, 18), pady=6)
        self.ssh_user_entry = T.entry(ssh_tab, placeholder="deploy")
        self.ssh_user_entry.grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=6)
        self.auth_switch = T.switch(ssh_tab, "Private key authentication",
                                    command=self._toggle_auth)
        self.auth_switch.grid(row=3, column=0, columnspan=2, sticky="w",
                              padx=8, pady=(8, 4))

        secret_holder = ctk.CTkFrame(ssh_tab, fg_color="transparent")
        secret_holder.grid(row=4, column=0, columnspan=2, sticky="ew", pady=4)
        secret_holder.grid_columnconfigure(0, weight=1)

        self.password_frame = ctk.CTkFrame(secret_holder, fg_color="transparent")
        self.password_frame.grid(row=0, column=0, sticky="ew")
        self.password_frame.grid_columnconfigure(1, weight=1)
        T.muted(self.password_frame, "SSH Password").grid(row=0, column=0,
                                                          sticky="w", padx=(8, 18), pady=6)
        self.ssh_password_entry = T.entry(self.password_frame,
                                          placeholder="stored in OS keyring", show="•")
        self.ssh_password_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=6)

        self.key_frame = ctk.CTkFrame(secret_holder, fg_color="transparent")
        self.key_frame.grid(row=0, column=0, sticky="ew")
        self.key_frame.grid_columnconfigure(1, weight=1)
        T.muted(self.key_frame, "Private Key File").grid(row=0, column=0,
                                                         sticky="w", padx=(8, 18), pady=6)
        self.key_path_entry = T.entry(self.key_frame, placeholder="~/.ssh/id_ed25519")
        self.key_path_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6), pady=6)
        T.secondary_button(self.key_frame, "📂", width=44,
                           command=self._browse_key).grid(row=0, column=2, padx=(0, 8))
        T.muted(self.key_frame, "Key Passphrase").grid(row=1, column=0,
                                                       sticky="w", padx=(8, 18), pady=6)
        self.key_passphrase_entry = T.entry(self.key_frame,
                                            placeholder="optional · OS keyring", show="•")
        self.key_passphrase_entry.grid(row=1, column=1, sticky="ew",
                                       padx=(0, 6), pady=6)

        self.hostkey_label = T.muted(ssh_tab, "")
        self.hostkey_label.grid(row=5, column=0, columnspan=2, sticky="w",
                                padx=8, pady=(6, 8))

        # ----------------------------------------------------- PostgreSQL tab
        pg_tab = tabs.add("🐘️ PostgreSQL Settings")
        pg_tab.grid_columnconfigure(1, weight=1)
        pg_fields = [
            ("Database Name", "db_name_entry", "app_production", None),
            ("DB Username", "db_user_entry", "postgres", None),
            ("DB Host", "db_host_entry", "127.0.0.1", None),
            ("DB Port", "db_port_entry", "5432", None),
            ("DB Password", "db_password_entry", "stored in OS keyring", "•"),
        ]
        for index, (caption, attribute, placeholder, show) in enumerate(pg_fields):
            T.muted(pg_tab, caption).grid(row=index, column=0, sticky="w",
                                          padx=(8, 18), pady=6)
            widget = T.entry(pg_tab, placeholder=placeholder, show=show)
            widget.grid(row=index, column=1, sticky="ew", padx=(0, 8), pady=6)
            setattr(self, attribute, widget)

        # ------------------------------------------------------ action row
        actions = ctk.CTkFrame(editor, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=16, pady=(4, 14))
        T.primary_button(actions, "🔗 Connect", command=self._connect).grid(
            row=0, column=0, padx=(0, 8))
        T.secondary_button(actions, "🔌 Disconnect",
                           command=self._disconnect).grid(row=0, column=1, padx=(0, 8))
        T.primary_button(actions, "💾 Save Profile", command=self._save_profile).grid(
            row=0, column=2)

        self._toggle_auth()
        self._new_profile()

    # ----------------------------------------------------------------- helpers
    def _toggle_auth(self):
        if self.auth_switch.get():
            self.password_frame.grid_remove()
            self.key_frame.grid()
        else:
            self.key_frame.grid_remove()
            self.password_frame.grid()

    def _browse_key(self):
        path = filedialog.askopenfilename(parent=self, title="Select private key",
                                          filetypes=[("All files", "*.*")])
        if path:
            self.key_path_entry.delete(0, "end")
            self.key_path_entry.insert(0, path)

    def _set_entry(self, widget, value):
        widget.delete(0, "end")
        widget.insert(0, value or "")

    def _update_hostkey_hint(self):
        host = self.ssh_host_entry.get().strip()
        try:
            port = int(self.ssh_port_entry.get().strip() or 22)
        except ValueError:
            port = 22
        if not host:
            self.hostkey_label.configure(text="")
        elif security.is_host_known(host, port):
            self.hostkey_label.configure(text="Host key: ✔ trusted (known_hosts)",
                                         text_color=T.OK_FG)
        else:
            self.hostkey_label.configure(
                text="Host key: ⚠ unknown — you will be asked to verify it on connect",
                text_color=T.WARN_FG)

    # ------------------------------------------------------------ master list
    def _refresh_list(self):
        for child in self.profile_list.winfo_children():
            child.destroy()
        self._profile_buttons = {}
        profiles = self.app.repo.list_profiles()
        if not profiles:
            T.muted(self.profile_list, "No profiles yet.\nClick '+ New' to add one.").grid(
                row=0, column=0, sticky="w", padx=8, pady=8)
            return
        for index, profile in enumerate(profiles):
            active = profile["id"] == self.current_id
            button = ctk.CTkButton(
                self.profile_list,
                text=f"🔌 {profile['name']}\n{profile['ssh_user']}@{profile['ssh_host']}",
                anchor="w", height=52, corner_radius=8, font=T.F_BODY,
                fg_color=T.ACCENT if active else T.SECONDARY,
                hover_color=T.ACCENT_HOVER if active else T.SECONDARY_HOVER,
                text_color=T.TEXT,
                command=lambda pid=profile["id"]: self._load_profile(pid))
            button.grid(row=index, column=0, sticky="ew", pady=3)
            self._profile_buttons[profile["id"]] = button

    def _load_profile(self, profile_id):
        profile = self.app.repo.get_profile(profile_id)
        if not profile:
            return
        self.current_id = profile_id
        self._set_entry(self.name_entry, profile["name"])
        self._set_entry(self.ssh_host_entry, profile["ssh_host"])
        self._set_entry(self.ssh_port_entry, str(profile["ssh_port"]))
        self._set_entry(self.ssh_user_entry, profile["ssh_user"])
        self._set_entry(self.db_name_entry, profile["db_name"])
        self._set_entry(self.db_user_entry, profile["db_user"])
        self._set_entry(self.db_host_entry, profile["db_host"])
        self._set_entry(self.db_port_entry, str(profile["db_port"]))
        self._set_entry(self.key_path_entry, profile["key_path"])
        self._set_entry(self.ssh_password_entry,
                        security.get_secret(profile_id, "ssh_password"))
        self._set_entry(self.db_password_entry,
                        security.get_secret(profile_id, "db_password"))
        self._set_entry(self.key_passphrase_entry,
                        security.get_secret(profile_id, "key_passphrase"))
        if profile["auth_method"] == "key":
            self.auth_switch.select()
        else:
            self.auth_switch.deselect()
        self._toggle_auth()
        self._update_hostkey_hint()
        T.set_pill(self.editor_pill, "🔴 Disconnected", "err")
        self._refresh_list()

    def _new_profile(self):
        self.current_id = None
        for widget, default in [
            (self.name_entry, ""), (self.ssh_host_entry, ""),
            (self.ssh_port_entry, "22"), (self.ssh_user_entry, ""),
            (self.db_name_entry, ""), (self.db_user_entry, "postgres"),
            (self.db_host_entry, "127.0.0.1"), (self.db_port_entry, "5432"),
            (self.key_path_entry, ""), (self.ssh_password_entry, ""),
            (self.db_password_entry, ""), (self.key_passphrase_entry, ""),
        ]:
            self._set_entry(widget, default)
        self.auth_switch.deselect()
        self._toggle_auth()
        self.hostkey_label.configure(text="")
        T.set_pill(self.editor_pill, "🔴 Disconnected", "err")
        self._refresh_list()
        self.name_entry.focus_set()

    # ----------------------------------------------------------------- actions
    def _save_profile(self, silent=False):
        name = self.name_entry.get().strip()
        host = self.ssh_host_entry.get().strip()
        user = self.ssh_user_entry.get().strip()
        db_name = self.db_name_entry.get().strip()
        db_user = self.db_user_entry.get().strip()
        if not (name and host and user and db_name and db_user):
            messagebox.showwarning(
                "Missing fields",
                "Profile name, SSH host, SSH username, database name and DB "
                "username are required.", parent=self)
            return None
        try:
            ssh_port = int(self.ssh_port_entry.get().strip() or 22)
            db_port = int(self.db_port_entry.get().strip() or 5432)
            if not (1 <= ssh_port <= 65535 and 1 <= db_port <= 65535):
                raise ValueError
        except ValueError:
            messagebox.showwarning("Invalid port",
                                   "Ports must be integers between 1 and 65535.",
                                   parent=self)
            return None
        payload = {
            "name": name, "ssh_host": host, "ssh_port": ssh_port,
            "ssh_user": user,
            "auth_method": "key" if self.auth_switch.get() else "password",
            "key_path": self.key_path_entry.get().strip(),
            "db_name": db_name, "db_user": db_user,
            "db_host": self.db_host_entry.get().strip() or "127.0.0.1",
            "db_port": db_port,
        }
        try:
            profile_id = self.app.repo.save_profile(payload, self.current_id)
        except ValueError as exc:
            messagebox.showerror("Cannot save profile", str(exc), parent=self)
            return None
        self.current_id = profile_id
        security.set_secret(profile_id, "ssh_password", self.ssh_password_entry.get())
        security.set_secret(profile_id, "db_password", self.db_password_entry.get())
        security.set_secret(profile_id, "key_passphrase",
                            self.key_passphrase_entry.get())
        self.app.log("success", f"Profile '{name}' saved.")
        if self.app.active_profile_id is None:
            self.app.set_active_profile(profile_id)
        else:
            self.app.refresh_views()
        self._update_hostkey_hint()
        if not silent:
            messagebox.showinfo("Profile saved",
                                f"Profile '{name}' was saved.\nPasswords are stored "
                                "in the OS keyring.", parent=self)
        return profile_id

    def _connect(self):
        profile_id = self._save_profile(silent=True)
        if profile_id is None:
            return
        profile = self.app.repo.get_profile(profile_id)
        self.app.engine.connect(profile, self.app.secrets_for(profile_id))

    def _disconnect(self):
        self.app.engine.disconnect()

    def _delete_profile(self):
        if self.current_id is None:
            messagebox.showwarning("No selection",
                                   "Select a profile to delete.", parent=self)
            return
        profile = self.app.repo.get_profile(self.current_id)
        if not profile:
            return
        if not messagebox.askyesno(
                "Delete profile",
                f"Delete profile '{profile['name']}' and its stored secrets?",
                parent=self):
            return
        deleted_id = self.current_id
        if self.app.connected_profile_id == deleted_id:
            self.app.engine.disconnect()
        self.app.repo.delete_profile(deleted_id)
        security.delete_profile_secrets(deleted_id)
        self.app.log("warn", f"Profile '{profile['name']}' deleted.")
        if self.app.active_profile_id == deleted_id:
            remaining = self.app.repo.list_profiles()
            self.app.set_active_profile(remaining[0]["id"] if remaining else None)
        else:
            self.app.refresh_views()
        self._new_profile()

    # ------------------------------------------------------------------ events
    def refresh(self):
        # Only the master list is rebuilt; editor inputs are never clobbered.
        self._refresh_list()

    def handle_event(self, event):
        if event.get("type") != "connection":
            return
        state = event.get("state")
        if state == "connecting":
            T.set_pill(self.editor_pill, "🟡 Connecting…", "warn")
        elif state == "connected":
            if event.get("profile_id") == self.current_id:
                T.set_pill(self.editor_pill, "🟢 Connected", "ok")
                self._update_hostkey_hint()
            else:
                T.set_pill(self.editor_pill, "🟡 Connected (other)", "warn")
        else:
            T.set_pill(self.editor_pill, "🔴 Disconnected", "err")