"""Mail password storage: libsecret keyring with a private-file fallback."""
from __future__ import annotations

import base64
import json
import os

from ..config import data_dir

SECRET_SCHEMA_NAME = "org.manzar.Dashboard"

try:
    import gi
    gi.require_version("Secret", "1")
    from gi.repository import Secret
    _SCHEMA = Secret.Schema.new(
        SECRET_SCHEMA_NAME, Secret.SchemaFlags.NONE,
        {"mail-account": Secret.SchemaAttributeType.STRING},
    )
except Exception:  # noqa: BLE001 - libsecret may be missing on minimal systems
    Secret = None
    _SCHEMA = None


def _fallback_path():
    return data_dir() / "mail.secret"


def _fallback_read():
    try:
        raw = json.loads(_fallback_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _fallback_write(data):
    path = _fallback_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        os.chmod(path, 0o600)
    except OSError:
        pass


def store_password(account, password):
    account = (account or "").strip().lower()
    if not account or password is None:
        return False
    if Secret is not None and _SCHEMA is not None:
        try:
            ok = Secret.password_store_sync(
                _SCHEMA, {"mail-account": account}, Secret.COLLECTION_DEFAULT,
                "Manzar dashboard mail password (%s)" % account, password, None,
            )
            if ok:
                # Remove any stale fallback copy.
                data = _fallback_read()
                if account in data:
                    data.pop(account, None)
                    _fallback_write(data)
                return True
        except Exception:  # noqa: BLE001
            pass
    data = _fallback_read()
    data[account] = base64.b64encode(password.encode("utf-8")).decode("ascii")
    _fallback_write(data)
    return True


def lookup_password(account):
    account = (account or "").strip().lower()
    if not account:
        return None
    if Secret is not None and _SCHEMA is not None:
        try:
            value = Secret.password_lookup_sync(_SCHEMA, {"mail-account": account}, None)
            if value is not None:
                return value
        except Exception:  # noqa: BLE001
            pass
    encoded = _fallback_read().get(account)
    if not encoded:
        return None
    try:
        return base64.b64decode(encoded.encode("ascii")).decode("utf-8")
    except Exception:  # noqa: BLE001
        return None


def clear_password(account):
    account = (account or "").strip().lower()
    if not account:
        return
    if Secret is not None and _SCHEMA is not None:
        try:
            Secret.password_clear_sync(_SCHEMA, {"mail-account": account}, None)
        except Exception:  # noqa: BLE001
            pass
    data = _fallback_read()
    if account in data:
        data.pop(account, None)
        _fallback_write(data)
