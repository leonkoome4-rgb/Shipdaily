"""Telegram: messages, photos, videos, and the Approve / Rebuild / Skip question.

You can also just TYPE a reply while it waits ("make the button bigger") and it counts as Rebuild
with that feedback. Only your own chat (TELEGRAM_CHAT_ID) is listened to.
"""
import json
import mimetypes
import time
import urllib.parse
import urllib.request
import uuid

import config as C


def enabled():
    return bool(C.TELEGRAM_TOKEN and C.TELEGRAM_CHAT_ID) and not C.MOCK


def _call(method, params=None, files=None, timeout=60):
    url = f"https://api.telegram.org/bot{C.TELEGRAM_TOKEN}/{method}"
    params = {k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v)) for k, v in (params or {}).items()}
    if files:
        boundary = uuid.uuid4().hex
        body = b""
        for k, v in params.items():
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for field, path in files.items():
            mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
                     f"Content-Type: {mime}\r\n\r\n").encode() + path.read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def send(text):
    if not enabled():
        print(f"\n[telegram off] {text}\n")
        return
    try:
        _call("sendMessage", {"chat_id": C.TELEGRAM_CHAT_ID, "text": text[:4000], "disable_web_page_preview": True})
    except Exception as e:
        print(f"  (Telegram send failed: {e})")


def send_file(path, caption="", kind="photo"):
    """kind: photo | video | document"""
    if not enabled():
        print(f"[telegram off] would send {kind}: {path}")
        return
    try:
        params = {"chat_id": C.TELEGRAM_CHAT_ID, "caption": caption[:1000]}
        if kind == "video":
            params["supports_streaming"] = True
        _call({"photo": "sendPhoto", "video": "sendVideo", "document": "sendDocument"}[kind],
              params, files={kind: path}, timeout=300)
    except Exception as e:
        print(f"  (Telegram {kind} failed: {e}); sending as a file instead")
        if kind != "document":
            send_file(path, caption, "document")


def _latest_update():
    try:
        res = _call("getUpdates", {"offset": -1, "timeout": 0}).get("result", [])
        return res[-1]["update_id"] if res else 0
    except Exception:
        return 0


def decide(text, timeout_hours=12):
    """Ask with buttons. Returns (choice, feedback): choice is 'approve', 'rebuild', 'skip' or None (timeout)."""
    if not enabled():
        print("\n" + text)
        ans = input("\nApprove (a) / Rebuild (r) / Skip (s)? ").strip().lower()
        if ans.startswith("r"):
            return "rebuild", input("What should change? ").strip()
        return ("approve" if ans.startswith("a") else "skip"), ""
    key = uuid.uuid4().hex[:8]
    kb = {"inline_keyboard": [[{"text": "✅ Approve", "callback_data": f"approve:{key}"},
                               {"text": "🔁 Rebuild", "callback_data": f"rebuild:{key}"},
                               {"text": "❌ Skip", "callback_data": f"skip:{key}"}]]}
    offset = _latest_update() + 1
    msg = _call("sendMessage", {"chat_id": C.TELEGRAM_CHAT_ID, "text": text[:4000] +
                                "\n\n(Or type what to change and I'll rebuild with it.)",
                                "reply_markup": kb, "disable_web_page_preview": True})["result"]
    deadline = time.time() + timeout_hours * 3600
    while time.time() < deadline:
        try:
            ups = _call("getUpdates", {"offset": offset, "timeout": 50}, timeout=70).get("result", [])
        except Exception:
            time.sleep(5)
            continue
        for u in ups:
            offset = u["update_id"] + 1
            if "callback_query" in u:
                cq = u["callback_query"]
                if str(cq.get("message", {}).get("chat", {}).get("id")) != C.TELEGRAM_CHAT_ID:
                    continue
                choice, _, k = cq.get("data", "").partition(":")
                if k != key:
                    continue
                try:
                    _call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": "Got it"})
                    _call("editMessageReplyMarkup", {"chat_id": C.TELEGRAM_CHAT_ID, "message_id": msg["message_id"],
                                                     "reply_markup": {"inline_keyboard": []}})
                except Exception:
                    pass
                return choice, ""
            m = u.get("message", {})
            if str(m.get("chat", {}).get("id")) == C.TELEGRAM_CHAT_ID and m.get("text") and not m["text"].startswith("/"):
                return "rebuild", m["text"]
    return None, ""


def setup():
    """python3 telegram.py setup  -> finds your chat id after you message the bot."""
    res = _call("getUpdates", {"timeout": 0}).get("result", [])
    chats = [u["message"]["chat"] for u in res if "message" in u]
    if not chats:
        print("Send your bot a message ('hi') in Telegram first, then run this again.")
        return
    cid = chats[-1]["id"]
    env = C.ROOT / ".env"
    lines = [l for l in env.read_text().splitlines() if not l.startswith("TELEGRAM_CHAT_ID=")] if env.exists() else []
    env.write_text("\n".join(lines + [f"TELEGRAM_CHAT_ID={cid}"]) + "\n")
    print(f"Saved TELEGRAM_CHAT_ID={cid}")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["setup"]:
        setup()
    else:
        print(decide("🧪 Test from Shipdaily. Tap a button or type something."))
