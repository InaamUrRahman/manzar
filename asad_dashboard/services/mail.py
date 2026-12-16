"""Priority inbox over IMAP (flagged or unread high-importance mail).

Only headers are downloaded and message details are kept in memory.
"""
from __future__ import annotations

import email
import email.policy
import imaplib
import re
import socket
import ssl
import threading
import time
from email.utils import parseaddr

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib, GObject  # noqa: E402

from . import secrets  # noqa: E402

REFRESH_SECONDS = 5 * 60
SCAN_LIMIT = 75
HEADER_FIELDS = "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT IMPORTANCE X-PRIORITY PRIORITY)])"


class MailError(Exception):
    pass


def parse_header_payload(payload):
    msg = email.message_from_bytes(payload, policy=email.policy.default)
    sender_raw = str(msg.get("From") or "")
    name, address = parseaddr(sender_raw)
    sender = name.strip() or address.strip() or sender_raw.strip() or "Unknown sender"
    subject = str(msg.get("Subject") or "").strip() or "(no subject)"
    subject = re.sub(r"\s+", " ", subject)
    sender = re.sub(r"\s+", " ", sender)
    importance = str(msg.get("Importance") or "").strip().lower()
    priority = str(msg.get("Priority") or "").strip().lower()
    x_priority = str(msg.get("X-Priority") or "").strip()
    high = (
        importance in ("high", "1")
        or priority in ("urgent", "high", "1")
        or x_priority[:1] in ("1", "2")
    )
    return sender, address.strip(), subject, high


def parse_fetch_response(response):
    """Parse an imaplib UID FETCH response into raw message records."""
    records = []
    if not response:
        return records
    index = 0
    for item in response:
        if isinstance(item, tuple) and len(item) >= 2:
            meta = item[0].decode("utf-8", "replace") if isinstance(item[0], (bytes, bytearray)) else str(item[0])
            payload = item[1] if isinstance(item[1], (bytes, bytearray)) else b""
            flags_match = re.search(r"FLAGS \(([^)]*)\)", meta)
            flags_text = flags_match.group(1) if flags_match else ""
            flags = set(flag.lstrip("\\").lower() for flag in flags_text.split())
            uid_match = re.search(r"UID (\d+)", meta)
            uid = int(uid_match.group(1)) if uid_match else index
            if payload:
                try:
                    sender, address, subject, high = parse_header_payload(bytes(payload))
                except Exception:  # noqa: BLE001
                    sender, address, subject, high = "Unknown sender", "", "(unreadable message)", False
                records.append({
                    "index": index,
                    "uid": uid,
                    "sender": sender,
                    "address": address,
                    "subject": subject,
                    "flagged": "flagged" in flags,
                    "unseen": "seen" not in flags,
                    "high": high,
                })
            index += 1
        elif isinstance(item, (bytes, bytearray)):
            # Some servers put only the UID/FLAGS in a leading tuple with payload in this item.
            pass
    return records


def select_priority(records, limit=3):
    """Flagged messages or unread high-importance ones, newest first."""
    chosen = [r for r in records if r["flagged"] or (r["unseen"] and r["high"])]
    chosen.sort(key=lambda r: (r["flagged"], r["high"], r["index"]), reverse=True)
    return chosen[:limit]


def fetch_priority_messages(host, port, use_ssl, address, password, scan=SCAN_LIMIT, limit=3):
    connection = None
    try:
        if use_ssl:
            connection = imaplib.IMAP4_SSL(host, int(port), timeout=25)
        else:
            connection = imaplib.IMAP4(host, int(port), timeout=25)
            try:
                if "STARTTLS" in [cap.upper() for cap in (connection.capabilities or ())]:
                    connection.starttls()
            except (imaplib.IMAP4.error, ssl.SSLError):
                pass
        connection.login(address, password)
        connection.select("INBOX", readonly=True)
        status, data = connection.uid("search", None, "ALL")
        if status != "OK":
            raise MailError("Could not read the inbox")
        raw_uids = (data[0] or b"") if data else b""
        uids = raw_uids.split()[-scan:]
        if not uids:
            return []
        status, response = connection.uid("fetch", b",".join(uids), HEADER_FIELDS)
        if status != "OK":
            raise MailError("Could not fetch message headers")
        return select_priority(parse_fetch_response(response), limit=limit)
    except MailError:
        raise
    except imaplib.IMAP4.error as exc:
        text = str(exc)
        if "AUTHENTICATIONFAILED" in text.upper() or "LOGIN" in text.upper() or "AUTH" in text.upper():
            raise MailError("Sign-in failed. Check the address and app password.") from exc
        raise MailError("Mail server refused the request.") from exc
    except ssl.SSLError as exc:
        raise MailError("Secure connection failed. Check the port and SSL setting.") from exc
    except socket.gaierror as exc:
        raise MailError("Mail server not found. Check the IMAP server name.") from exc
    except (socket.timeout, TimeoutError) as exc:
        raise MailError("Connection timed out.") from exc
    except OSError as exc:
        raise MailError("Could not reach the mail server.") from exc
    finally:
        if connection is not None:
            try:
                connection.logout()
            except Exception:  # noqa: BLE001
                pass


class MailService(GObject.GObject):
    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.messages = []
        self.status = "disabled"
        self.error = None
        self.last_checked = None
        self.account = ""
        self._fetching = False
        self._timer_id = None
        self._generation = 0
        store.connect("changed", self._on_setting_changed)
        self._apply(refresh=True)
        self._timer_id = GLib.timeout_add_seconds(REFRESH_SECONDS, self._timer)

    def _timer(self):
        if self.store.get("mail.enabled", False):
            self.refresh()
        return True

    def _on_setting_changed(self, _store, key):
        if key == "mail":
            self._apply(refresh=True)

    def _config(self):
        return (
            bool(self.store.get("mail.enabled", False)),
            str(self.store.get("mail.address", "") or "").strip(),
            str(self.store.get("mail.imap_host", "") or "").strip(),
            int(self.store.get("mail.imap_port", 993) or 993),
            bool(self.store.get("mail.use_ssl", True)),
        )

    def _set(self, status, error=None):
        self.status = status
        self.error = error
        self.emit("changed")

    def _apply(self, refresh=False):
        enabled, address, host, _port, _ssl = self._config()
        self.account = address
        self._generation += 1
        self._fetching = False
        self.messages = []
        if not enabled:
            self.status = "disabled"
            self.error = None
            self.emit("changed")
            return
        if not address or not host:
            self.status = "unconfigured"
            self.error = "Add an email address and IMAP server."
            self.emit("changed")
            return
        if secrets.lookup_password(address) is None:
            self.status = "unconfigured"
            self.error = "Add an app password to connect."
            self.emit("changed")
            return
        self.status = "idle"
        self.error = None
        self.emit("changed")
        if refresh:
            self.refresh()

    def refresh(self):
        if self._fetching:
            return
        enabled, address, host, port, use_ssl = self._config()
        self.account = address
        if not enabled:
            self._set("disabled")
            return
        if not address or not host:
            self._set("unconfigured", "Add an email address and IMAP server.")
            return
        password = secrets.lookup_password(address)
        if password is None:
            self._set("unconfigured", "Add an app password to connect.")
            return
        self._fetching = True
        generation = self._generation
        self.status = "connecting"
        self.error = None
        self.emit("changed")
        threading.Thread(
            target=self._worker,
            args=(generation, host, port, use_ssl, address, password),
            daemon=True,
        ).start()

    def _worker(self, generation, host, port, use_ssl, address, password):
        try:
            messages = fetch_priority_messages(host, port, use_ssl, address, password)
            GLib.idle_add(self._finished, generation, messages, None)
        except Exception as exc:  # noqa: BLE001
            message = str(exc) if isinstance(exc, MailError) else "Could not check mail."
            GLib.idle_add(self._finished, generation, None, message)

    def _finished(self, generation, messages, error):
        if generation != self._generation:
            return False
        self._fetching = False
        if error:
            self.status = "error"
            self.error = error
            self.messages = []
        else:
            self.status = "ok"
            self.error = None
            self.messages = messages or []
            self.last_checked = time.time()
        self.emit("changed")
        return False
