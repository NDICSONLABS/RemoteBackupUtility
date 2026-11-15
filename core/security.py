"""OS keyring credential storage and SSH host-key trust helpers.

Passwords never touch SQLite. They live in the OS credential store via
`keyring`; if no backend is available we degrade gracefully to a
process-local session cache so the app remains fully usable.
"""
import base64
import hashlib
import os

import paramiko

try:
    import keyring
    from keyring.backends import fail as _keyring_fail
except Exception:  # keyring not installed or backend import blew up
    keyring = None
    _keyring_fail = None

SERVICE_NAME = "RemotePGBackupManager"
SECRET_KINDS = ("ssh_password", "db_password", "key_passphrase")

_session_cache = {}

_cached_keyring_status = None

def keyring_status():
    """Return (available: bool, human_readable_status: str), cached after first check."""
    global _cached_keyring_status
    if _cached_keyring_status is not None:
        return _cached_keyring_status

    if keyring is None:
        _cached_keyring_status = (
            False,
            "The 'keyring' package is not installed — passwords are kept for this session only.",
        )
        return _cached_keyring_status
    try:
        backend = keyring.get_keyring()
        if _keyring_fail is not None and isinstance(backend, _keyring_fail.Keyring):
            _cached_keyring_status = (
                False,
                "No usable OS credential backend found — passwords are kept for this session only.",
            )
        else:
            _cached_keyring_status = (True, f"OS keyring active: {backend.name}")
    except Exception as exc:
        _cached_keyring_status = (False, f"Keyring unavailable ({exc}) — session-only storage.")
    return _cached_keyring_status

# def keyring_status():
#     """Return (available: bool, human_readable_status: str)."""
#     if keyring is None:
#         return False, ("The 'keyring' package is not installed — "
#                        "passwords are kept for this session only.")
#     try:
#         backend = keyring.get_keyring()
#         if _keyring_fail is not None and isinstance(backend, _keyring_fail.Keyring):
#             return False, ("No usable OS credential backend found — "
#                            "passwords are kept for this session only.")
#         return True, f"OS keyring active: {backend.name}"
#     except Exception as exc:
#         return False, f"Keyring unavailable ({exc}) — session-only storage."


def _key(profile_id, kind):
    return f"profile:{profile_id}:{kind}"


def set_secret(profile_id, kind, value):
    key = _key(profile_id, kind)
    if value:
        _session_cache[key] = value
    else:
        _session_cache.pop(key, None)
    available, _ = keyring_status()
    if not available:
        return
    try:
        if value:
            keyring.set_password(SERVICE_NAME, key, value)
        else:
            keyring.delete_password(SERVICE_NAME, key)
    except Exception:
        pass  # deletion of a missing entry, locked backend, etc.


def get_secret(profile_id, kind):
    key = _key(profile_id, kind)
    available, _ = keyring_status()
    if available:
        try:
            value = keyring.get_password(SERVICE_NAME, key)
            if value is not None:
                return value
        except Exception:
            pass
    return _session_cache.get(key, "")


def delete_profile_secrets(profile_id):
    for kind in SECRET_KINDS:
        set_secret(profile_id, kind, "")


def clear_all_secrets(profile_ids):
    cleared = 0
    for pid in profile_ids:
        for kind in SECRET_KINDS:
            if get_secret(pid, kind):
                cleared += 1
            set_secret(pid, kind, "")
    return cleared


# ------------------------------------------------------------- host key helpers
def known_hosts_path():
    return os.path.join(os.path.expanduser("~"), ".ssh", "known_hosts")


def _host_entry(host, port):
    return host if int(port) == 22 else f"[{host}]:{int(port)}"


def is_host_known(host, port):
    try:
        host_keys = paramiko.HostKeys()
        path = known_hosts_path()
        if os.path.exists(path):
            host_keys.load(path)
        return host_keys.lookup(_host_entry(host, port)) is not None
    except Exception:
        return False


def trust_host_key(host, port, key_type, key_b64):
    """Append an explicitly user-verified host key to ~/.ssh/known_hosts."""
    path = known_hosts_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    line = f"{_host_entry(host, port)} {key_type} {key_b64}\n"
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def fingerprint_sha256(pkey):
    digest = hashlib.sha256(pkey.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")