"""Paramiko SSH/SFTP engine.

All network work runs on daemon threads and reports back exclusively through
a queue.Queue consumed by the UI thread. Cancellation is cooperative via
threading.Event, checked inside the exec loop (channel.status_event.wait) and
inside every SFTP progress callback. Partial artifacts are always cleaned up.
"""
import base64
import os
import posixpath
import queue
import re
import shlex
import threading
import time
from datetime import datetime

import paramiko

from core import security


class _Cancelled(Exception):
    """Internal signal: the user aborted the current job."""


class _UnknownHost(Exception):
    """Internal signal: host key missing from known_hosts (TOFU prompt)."""


def _ts():
    return datetime.now().strftime("%H:%M:%S")


def _sanitize(name):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "database"


class SSHEngine:
    def __init__(self, events: queue.Queue):
        self._events = events
        self._lock = threading.RLock()
        self._client = None
        self._home = None
        self.connected_profile = None
        self._busy = None  # None | "backup" | "restore"
        self._cancel_backup = threading.Event()
        self._cancel_restore = threading.Event()

    # ------------------------------------------------------------------ utils
    def _push(self, etype, **payload):
        self._events.put({"type": etype, **payload})

    def _spawn(self, target, *args):
        threading.Thread(target=target, args=args, daemon=True).start()

    @property
    def busy(self):
        with self._lock:
            return self._busy

    def is_connected(self, profile_id=None):
        with self._lock:
            transport = self._client.get_transport() if self._client else None
            alive = bool(transport and transport.is_active())
            if not alive:
                return False
            if profile_id is None:
                return True
            return bool(self.connected_profile
                        and self.connected_profile["id"] == profile_id)

    def _close_client(self):
        with self._lock:
            client, self._client = self._client, None
            self.connected_profile = None
            self._home = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    # ---------------------------------------------------------------- connect
    def connect(self, profile, secrets):
        with self._lock:
            if self._busy:
                self._push("job_rejected", job="connect",
                           reason="A backup/restore job is running. Cancel it first.")
                return
        self._spawn(self._connect_worker, dict(profile), dict(secrets))

    def _connect_worker(self, profile, secrets):
        try:
            self._connect_sync(profile, secrets)
        except paramiko.BadHostKeyException as exc:
            message = (f"HOST KEY MISMATCH for {exc.hostname}! The server key "
                       "changed — possible man-in-the-middle. Refusing to connect.")
            self._push("host_key_mismatch", host=exc.hostname, message=message)
            self._push("connection", state="error", message=message,
                       profile_id=profile["id"], profile_name=profile["name"])
        except _UnknownHost:
            self._push("connection", state="error",
                       message=f"Host key for {profile['ssh_host']} is not trusted yet.",
                       profile_id=profile["id"], profile_name=profile["name"])
            try:
                key_type, key_b64, fingerprint = self._fetch_host_key(
                    profile["ssh_host"], profile["ssh_port"])
                self._push("host_key_verify", profile_id=profile["id"],
                           host=profile["ssh_host"], port=int(profile["ssh_port"]),
                           key_type=key_type, key_b64=key_b64, fingerprint=fingerprint)
            except Exception as exc:
                self._push("connection", state="error",
                           message=f"Could not fetch host key: {exc}",
                           profile_id=profile["id"], profile_name=profile["name"])
        except paramiko.AuthenticationException:
            self._push("connection", state="error",
                       message="Authentication failed — check username/password/key.",
                       profile_id=profile["id"], profile_name=profile["name"])
        except Exception as exc:
            self._push("connection", state="error", message=str(exc),
                       profile_id=profile["id"], profile_name=profile["name"])

    def _connect_sync(self, profile, secrets):
        self._push("connection", state="connecting",
                   message=f"Connecting to {profile['name']}…",
                   profile_id=profile["id"], profile_name=profile["name"])
        self._close_client()

        client = paramiko.SSHClient()
        client.load_system_host_keys()
        user_known_hosts = security.known_hosts_path()
        if os.path.exists(user_known_hosts):
            try:
                client.load_host_keys(user_known_hosts)
            except Exception:
                pass
        client.set_missing_host_key_policy(paramiko.RejectPolicy())

        kwargs = dict(
            hostname=profile["ssh_host"],
            port=int(profile["ssh_port"]),
            username=profile["ssh_user"],
            timeout=15, banner_timeout=20, auth_timeout=20,
            compress=True, allow_agent=False, look_for_keys=False,
        )
        if profile.get("auth_method") == "key":
            kwargs["key_filename"] = profile.get("key_path") or None
            kwargs["passphrase"] = secrets.get("key_passphrase") or None
        else:
            kwargs["password"] = secrets.get("ssh_password") or ""

        try:
            client.connect(**kwargs)
        except paramiko.SSHException as exc:
            if isinstance(exc, paramiko.BadHostKeyException):
                raise
            if "not found in known_hosts" in str(exc):
                raise _UnknownHost(str(exc))
            raise

        home = self._read_home(client)
        if not home.startswith("/"):
            client.close()
            raise RuntimeError("Remote $HOME did not resolve to an absolute path; "
                               "refusing to stage or delete files.")

        with self._lock:
            self._client = client
            self._home = home
            self.connected_profile = dict(profile)
        self._push("connection", state="connected",
                   message=(f"SSH connected to {profile['name']} "
                            f"({profile['ssh_user']}@{profile['ssh_host']}:{profile['ssh_port']})."),
                   profile_id=profile["id"], profile_name=profile["name"])

    def _read_home(self, client):
        _, stdout, _ = client.exec_command('printf %s "$HOME"', timeout=10)
        return stdout.read().decode("utf-8", "replace").strip()

    def _fetch_host_key(self, host, port):
        transport = paramiko.Transport((host, int(port)))
        try:
            transport.start_client(timeout=15)
            key = transport.get_remote_server_key()
            return (key.get_name(),
                    base64.b64encode(key.asbytes()).decode("ascii"),
                    security.fingerprint_sha256(key))
        finally:
            transport.close()

    def _ensure_connected(self, profile, secrets):
        if self.is_connected(profile["id"]):
            return
        try:
            self._connect_sync(profile, secrets)
        except _UnknownHost:
            raise RuntimeError("Host key is not trusted yet. Connect from the "
                               "Connections page once to verify it.")

    def disconnect(self):
        with self._lock:
            if self._busy:
                self._push("job_rejected", job="disconnect",
                           reason="A job is in progress. Cancel it before disconnecting.")
                return
        self._spawn(self._disconnect_worker)

    def _disconnect_worker(self):
        name = self.connected_profile["name"] if self.connected_profile else "server"
        self._close_client()
        self._push("connection", state="disconnected",
                   message=f"Disconnected from {name}.",
                   profile_id=None, profile_name=name)

    def shutdown(self):
        self._cancel_backup.set()
        self._cancel_restore.set()
        self._close_client()

    # ------------------------------------------------------------ remote exec
    def _resolve_remote(self, path):
        with self._lock:
            home = self._home
        if not home or not home.startswith("/"):
            raise RuntimeError("Remote home directory is not resolved.")
        path = (path or "").strip()
        if path == "~":
            path = home
        elif path.startswith("~/"):
            path = home + path[1:]
        path = posixpath.normpath(path)
        if not path.startswith("/") or path == "/":
            raise RuntimeError(f"Unsafe remote path: {path!r}")
        return path

    def _mkdir_p(self, remote_dir, cancel):
        self._exec("mkdir -p " + shlex.quote(remote_dir), cancel=cancel)

    def _emit_lines(self, stream, buffer):
        lines = buffer.split("\n")
        for line in lines[:-1]:
            line = line.rstrip("\r")
            if line.strip():
                self._push(stream, line=line)
        return lines[-1]

    def _exec(self, command, cancel=None, stream=None, on_tick=None, check=True):
        """Run a remote command; stream output; honor cancellation every 250 ms."""
        transport = self._client.get_transport() if self._client else None
        if transport is None or not transport.is_active():
            raise RuntimeError("SSH transport is not active.")
        channel = transport.open_session(timeout=15)
        # A PTY guarantees SIGHUP reaches pg_dump/pg_restore/psql when we cancel.
        channel.get_pty(term="dumb", width=200, height=50)
        channel.exec_command(command)
        buffer, collected, last_tick = "", [], 0.0
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    raise _Cancelled()
                received = False
                while channel.recv_ready():
                    text = channel.recv(65536).decode("utf-8", "replace")
                    collected.append(text)
                    received = True
                    if stream:
                        buffer = self._emit_lines(stream, buffer + text)
                while channel.recv_stderr_ready():
                    text = channel.recv_stderr(65536).decode("utf-8", "replace")
                    collected.append(text)
                    received = True
                    if stream:
                        buffer = self._emit_lines(stream, buffer + text)
                if channel.exit_status_ready():
                    if not channel.recv_ready() and not channel.recv_stderr_ready():
                        channel.status_event.wait(0.05)  # grace for in-flight bytes
                        if not channel.recv_ready() and not channel.recv_stderr_ready():
                            break
                if on_tick and time.monotonic() - last_tick >= 1.0:
                    last_tick = time.monotonic()
                    try:
                        on_tick()
                    except Exception:
                        pass
                if not received:
                    channel.status_event.wait(0.25)
            if stream and buffer.strip():
                self._push(stream, line=buffer.rstrip("\r"))
            exit_code = channel.recv_exit_status()
            output = "".join(collected)
            if check and exit_code != 0:
                tail = "\n".join(output.strip().splitlines()[-6:])
                raise RuntimeError(f"Remote command failed (exit {exit_code}): {tail}")
            return output
        finally:
            channel.close()

    def _pg_base(self, tool, profile, secrets):
        return ["env", f"PGPASSWORD={secrets.get('db_password') or ''}", tool,
                "--no-password",
                "-h", str(profile["db_host"]),
                "-p", str(profile["db_port"]),
                "-U", str(profile["db_user"])]

    def _safe_remove(self, sftp, path):
        if not path or not path.startswith("/") or path in ("/", self._home):
            return
        try:
            sftp.remove(path)
        except Exception:
            pass

    def _cleanup_partial(self, sftp, remote_path, local_path):
        if local_path and os.path.exists(local_path):
            try:
                os.remove(local_path)
            except OSError:
                pass
        if remote_path:
            own_sftp = sftp
            if own_sftp is None and self._client is not None:
                try:
                    own_sftp = self._client.open_sftp()
                except Exception:
                    own_sftp = None
            if own_sftp is not None:
                self._safe_remove(own_sftp, remote_path)
                if sftp is None:
                    try:
                        own_sftp.close()
                    except Exception:
                        pass

    def _transfer_cb(self, cancel, etype, stage):
        last = [0.0]

        def callback(done, total):
            if cancel.is_set():
                raise _Cancelled()
            now = time.monotonic()
            if now - last[0] >= 0.1 or (total and done >= total):
                last[0] = now
                self._push(etype, stage=stage, bytes=done, total=total or 0,
                           percent=(done / total) if total else 0.0)
        return callback

    # ----------------------------------------------------------------- backup
    def start_backup(self, profile, secrets, settings):
        with self._lock:
            if self._busy:
                self._push("job_rejected", job="backup",
                           reason="Another job is already running.")
                return
            self._busy = "backup"
            self._cancel_backup.clear()
        self._spawn(self._backup_worker, dict(profile), dict(secrets), dict(settings))

    def cancel_backup(self):
        if self.busy == "backup":
            self._cancel_backup.set()
            self._push("backup_log", line=f"[{_ts()}] ⏹ Cancellation requested…")

    def _backup_worker(self, profile, secrets, settings):
        cancel = self._cancel_backup
        sftp, remote_path, local_path = None, None, None
        started = time.monotonic()
        self._push("backup_started")
        try:
            self._ensure_connected(profile, secrets)
            staging = self._resolve_remote(
                settings.get("remote_staging_dir") or "~/.pg_backups_staging")
            self._mkdir_p(staging, cancel)

            fmt = settings.get("default_format", "custom")
            if fmt not in ("custom", "plain", "tar"):
                fmt = "custom"
            ext = {"custom": ".dump", "plain": ".sql", "tar": ".tar"}[fmt]
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{_sanitize(profile['db_name'])}_{stamp}{ext}"
            remote_path = posixpath.join(staging, filename)

            local_dir = os.path.expanduser(
                settings.get("local_backup_dir") or "~/PostgresBackups")
            os.makedirs(local_dir, exist_ok=True)
            local_path = os.path.join(local_dir, filename)
            base, extension = os.path.splitext(filename)
            counter = 1
            while os.path.exists(local_path):
                local_path = os.path.join(local_dir, f"{base}_{counter}{extension}")
                counter += 1

            sftp = self._client.open_sftp()
            self._push("backup_log",
                       line=f"[{_ts()}] Starting pg_dump ({fmt}) of '{profile['db_name']}'…")
            command_parts = self._pg_base("pg_dump", profile, secrets) + [
                "--format=" + fmt, "--file=" + remote_path, profile["db_name"]]
            command = " ".join(shlex.quote(part) for part in command_parts)

            def tick():
                try:
                    size = sftp.stat(remote_path).st_size
                    self._push("backup_progress", stage="dump",
                               bytes=size, total=0, percent=None)
                except OSError:
                    pass

            self._exec(command, cancel=cancel, stream="backup_log", on_tick=tick)
            if cancel.is_set():
                raise _Cancelled()

            size = sftp.stat(remote_path).st_size
            self._push("backup_log",
                       line=f"[{_ts()}] Dump finished: {size:,} bytes. Downloading via SFTP…")
            sftp.get(remote_path, local_path,
                     callback=self._transfer_cb(cancel, "backup_progress", "download"))
            if cancel.is_set():
                raise _Cancelled()
            if os.path.getsize(local_path) != size:
                raise RuntimeError("Downloaded file size does not match remote dump.")

            if settings.get("delete_remote") == "1":
                self._safe_remove(sftp, remote_path)
                self._push("backup_log", line=f"[{_ts()}] Remote staging copy removed.")

            meta = {
                "profile_id": profile["id"],
                "profile_name": profile["name"],
                "db_name": profile["db_name"],
                "filename": os.path.basename(local_path),
                "local_path": local_path,
                "remote_path": remote_path,
                "format": fmt,
                "size_bytes": size,
                "status": "success",
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "duration": round(time.monotonic() - started, 1),
            }
            self._push("backup_log", line=f"[{_ts()}] ✔ Backup saved to {local_path}")
            self._push("backup_done", success=True, cancelled=False, error="", meta=meta)
        except _Cancelled:
            self._cleanup_partial(sftp, remote_path, local_path)
            self._push("backup_log",
                       line=f"[{_ts()}] ⏹ Backup cancelled — partial files removed.")
            self._push("backup_done", success=False, cancelled=True,
                       error="Cancelled by user.", meta=None)
        except Exception as exc:
            self._cleanup_partial(sftp, remote_path, local_path)
            self._push("backup_log", line=f"[{_ts()}] ✖ Backup failed: {exc}")
            self._push("backup_done", success=False, cancelled=False,
                       error=str(exc), meta=None)
        finally:
            if sftp is not None:
                try:
                    sftp.close()
                except Exception:
                    pass
            with self._lock:
                self._busy = None

    # ---------------------------------------------------------------- restore
    def start_restore(self, profile, secrets, settings, local_path, target_db):
        if not local_path or not os.path.isfile(local_path):
            self._push("job_rejected", job="restore",
                       reason="The selected backup file does not exist.")
            return
        ext = os.path.splitext(local_path)[1].lower()
        if ext not in (".dump", ".sql", ".tar"):
            self._push("job_rejected", job="restore",
                       reason="Unsupported file type. Use .dump, .tar or .sql.")
            return
        tool = ("psql -v ON_ERROR_STOP=1 --single-transaction -f"
                if ext == ".sql" else "pg_restore --clean --if-exists")
        plan = "\n".join([
            f"Source file : {local_path}",
            f"Target      : {profile['db_user']}@{profile['db_host']}:"
            f"{profile['db_port']}/{target_db}  (profile '{profile['name']}')",
            f"Tool        : {tool}",
            f"Staging     : {settings.get('remote_staging_dir', '~/.pg_backups_staging')}",
            "Cleanup     : remote staged file is removed after the run",
        ])
        with self._lock:
            if self._busy:
                self._push("job_rejected", job="restore",
                           reason="Another job is already running.")
                return
            self._busy = "restore"
            self._cancel_restore.clear()
        self._spawn(self._restore_worker, dict(profile), dict(secrets),
                    dict(settings), local_path, target_db, plan)

    def cancel_restore(self):
        if self.busy == "restore":
            self._cancel_restore.set()
            self._push("restore_log", line=f"[{_ts()}] ⏹ Cancellation requested…")

    def _restore_worker(self, profile, secrets, settings, local_path, target_db, plan):
        cancel = self._cancel_restore
        sftp, remote_path = None, None
        self._push("restore_started", plan=plan, target_db=target_db)
        try:
            self._ensure_connected(profile, secrets)
            staging = self._resolve_remote(
                settings.get("remote_staging_dir") or "~/.pg_backups_staging")
            self._mkdir_p(staging, cancel)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            remote_path = posixpath.join(
                staging, f"restore_{stamp}_{_sanitize(os.path.basename(local_path))}")

            sftp = self._client.open_sftp()
            size = os.path.getsize(local_path)
            self._push("restore_log",
                       line=f"[{_ts()}] Uploading {os.path.basename(local_path)} "
                            f"({size:,} bytes) via SFTP…")
            sftp.put(local_path, remote_path,
                     callback=self._transfer_cb(cancel, "restore_progress", "upload"))
            if cancel.is_set():
                raise _Cancelled()
            if sftp.stat(remote_path).st_size != size:
                raise RuntimeError("Uploaded file size does not match source.")

            self._push("restore_log", line=f"[{_ts()}] Upload complete. Applying restore…")
            self._push("restore_progress", stage="apply", bytes=0, total=0, percent=None)

            ext = os.path.splitext(local_path)[1].lower()
            if ext == ".sql":
                parts = self._pg_base("psql", profile, secrets) + [
                    "-v", "ON_ERROR_STOP=1", "--single-transaction",
                    "-d", target_db, "-f", remote_path]
            else:
                parts = self._pg_base("pg_restore", profile, secrets) + [
                    "--clean", "--if-exists", "-d", target_db, remote_path]
            command = " ".join(shlex.quote(part) for part in parts)
            self._exec(command, cancel=cancel, stream="restore_log")
            if cancel.is_set():
                raise _Cancelled()

            self._push("restore_log",
                       line=f"[{_ts()}] ✔ Restore into '{target_db}' finished successfully.")
            self._push("restore_done", success=True, cancelled=False,
                       error="", target_db=target_db)
        except _Cancelled:
            self._push("restore_log",
                       line=f"[{_ts()}] ⏹ Restore cancelled — staged file removed.")
            self._push("restore_done", success=False, cancelled=True,
                       error="Cancelled by user.", target_db=target_db)
        except Exception as exc:
            self._push("restore_log", line=f"[{_ts()}] ✖ Restore failed: {exc}")
            self._push("restore_done", success=False, cancelled=False,
                       error=str(exc), target_db=target_db)
        finally:
            if sftp is not None:
                if remote_path:
                    self._safe_remove(sftp, remote_path)
                try:
                    sftp.close()
                except Exception:
                    pass
            with self._lock:
                self._busy = None