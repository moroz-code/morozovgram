#!/usr/bin/env python3
"""Morozovgram visual-gift relay. Standard-library only; place behind HTTPS proxy."""
from __future__ import annotations
import hashlib, hmac, json, os, secrets, sqlite3, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB = os.environ.get("MOROZ_RELAY_DB", "/var/lib/morozovgram-relay/relay.sqlite3")
HOST = os.environ.get("MOROZ_RELAY_HOST", "127.0.0.1")
PORT = int(os.environ.get("MOROZ_RELAY_PORT", "8787"))
MAX_BODY = 768 * 1024
TOKEN_PEPPER = os.environ.get("MOROZ_RELAY_PEPPER", "")
if len(TOKEN_PEPPER) < 32:
    raise SystemExit("MOROZ_RELAY_PEPPER must be a random secret of at least 32 characters")

def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init():
    with db() as c:
        # Upgrade the pre-release user_id schema. No Android clients use this API yet,
        # so any old development-only queue can be discarded safely.
        tables = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "devices" in tables:
            cols = {r["name"] for r in c.execute("PRAGMA table_info(devices)")}
            if "user_id" in cols:
                c.executescript("DROP TABLE IF EXISTS gifts; DROP TABLE IF EXISTS pairs; DROP TABLE IF EXISTS devices;")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
          device_id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE,
          pair_code_hash TEXT NOT NULL UNIQUE, pair_code_expires INTEGER NOT NULL,
          created INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pairs(
          device_a TEXT NOT NULL, device_b TEXT NOT NULL, created INTEGER NOT NULL,
          PRIMARY KEY(device_a,device_b), CHECK(device_a < device_b),
          FOREIGN KEY(device_a) REFERENCES devices(device_id) ON DELETE CASCADE,
          FOREIGN KEY(device_b) REFERENCES devices(device_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS pair_attempts(
          device_id TEXT PRIMARY KEY, window_start INTEGER NOT NULL, attempts INTEGER NOT NULL,
          FOREIGN KEY(device_id) REFERENCES devices(device_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS gifts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, recipient TEXT NOT NULL,
          payload TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL,
          FOREIGN KEY(sender) REFERENCES devices(device_id) ON DELETE CASCADE,
          FOREIGN KEY(recipient) REFERENCES devices(device_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS gifts_recipient_id ON gifts(recipient,id);
        """)

def digest(value: str) -> str:
    return hmac.new(TOKEN_PEPPER.encode(), value.encode(), hashlib.sha256).hexdigest()

def response(handler, status, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)

class Handler(BaseHTTPRequestHandler):
    server_version = "MorozovgramRelay/1.0"
    def log_message(self, fmt, *args):
        # Never log request bodies, tokens, or gift payloads.
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def body(self):
        try: n = int(self.headers.get("Content-Length", "0"))
        except ValueError: raise ValueError("invalid content length")
        if n < 2 or n > MAX_BODY: raise ValueError("body size is invalid")
        obj = json.loads(self.rfile.read(n))
        if not isinstance(obj, dict): raise ValueError("JSON object required")
        return obj

    def auth(self, c):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "): return None
        raw = header[7:].strip()
        if len(raw) < 32 or len(raw) > 160: return None
        row = c.execute("SELECT device_id,token_hash FROM devices").fetchall()
        found = None
        candidate = digest(raw)
        for item in row:
            if hmac.compare_digest(candidate, item["token_hash"]): found = item["device_id"]
        return found

    def do_GET(self):
        path = urlparse(self.path)
        if path.path == "/health":
            return response(self, 200, {"ok": True, "service": "morozovgram-relay"})
        if path.path == "/v1/peers":
            with db() as c:
                uid = self.auth(c)
                if uid is None: return response(self, 401, {"error":"unauthorized"})
                rows = c.execute(
                    "SELECT device_a,device_b FROM pairs WHERE device_a=? OR device_b=?",
                    (uid, uid)
                ).fetchall()
                peers = [r["device_b"] if r["device_a"] == uid else r["device_a"] for r in rows]
                return response(self, 200, {"peers": peers})
        if path.path != "/v1/inbox": return response(self, 404, {"error":"not_found"})
        with db() as c:
            uid = self.auth(c)
            if uid is None: return response(self, 401, {"error":"unauthorized"})
            q = parse_qs(path.query)
            try: after = max(0, int(q.get("after", ["0"])[0]))
            except ValueError: after = 0
            rows = c.execute("SELECT id,sender,payload,created FROM gifts WHERE recipient=? AND id>? AND expires>? ORDER BY id LIMIT 50", (uid, after, int(time.time()))).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                item["payload"] = json.loads(item["payload"])
                items.append(item)
            return response(self, 200, {"items":items})

    def do_POST(self):
        path = urlparse(self.path).path
        try: data = self.body()
        except (ValueError, json.JSONDecodeError) as e: return response(self, 400, {"error":str(e)})
        with db() as c:
            if path == "/v1/register":
                # Never accept a claimed Telegram user ID: the relay cannot verify it.
                # Generate an opaque per-installation identity instead.
                device_id = secrets.token_urlsafe(24)
                token = secrets.token_urlsafe(36)
                code = "%06d" % secrets.randbelow(1000000)
                c.execute("INSERT INTO devices(device_id,token_hash,pair_code_hash,pair_code_expires,created) VALUES(?,?,?,?,?)", (device_id,digest(token),digest(code),int(time.time())+600,int(time.time())))
                c.commit()
                return response(self, 201, {"device_id":device_id,"token":token,"pair_code":code,"pair_code_expires_in":600})
            uid = self.auth(c)
            if uid is None: return response(self, 401, {"error":"unauthorized"})
            if path == "/v1/pair":
                now = int(time.time())
                attempt = c.execute("SELECT window_start,attempts FROM pair_attempts WHERE device_id=?", (uid,)).fetchone()
                if attempt is None or now - attempt["window_start"] >= 600:
                    c.execute("INSERT INTO pair_attempts(device_id,window_start,attempts) VALUES(?,?,1) ON CONFLICT(device_id) DO UPDATE SET window_start=excluded.window_start,attempts=1", (uid,now))
                elif attempt["attempts"] >= 10:
                    return response(self, 429, {"error":"pair_rate_limited"})
                else:
                    c.execute("UPDATE pair_attempts SET attempts=attempts+1 WHERE device_id=?", (uid,))
                code = str(data.get("code","")).strip()
                if len(code) != 6 or not code.isdigit(): return response(self, 400, {"error":"invalid_pair_code"})
                rows = c.execute("SELECT device_id,pair_code_hash,pair_code_expires FROM devices").fetchall()
                peer = next((r["device_id"] for r in rows if r["pair_code_expires"] > now and hmac.compare_digest(r["pair_code_hash"],digest(code))),None)
                if peer is None: return response(self, 404, {"error":"pair_code_expired_or_unknown"})
                if peer == uid: return response(self, 400, {"error":"cannot_pair_self"})
                a,b = sorted((uid,peer))
                c.execute("INSERT OR IGNORE INTO pairs(device_a,device_b,created) VALUES(?,?,?)",(a,b,now))
                c.execute("UPDATE devices SET pair_code_expires=0 WHERE device_id=?", (peer,))
                c.commit()
                return response(self, 200, {"paired_device_id":peer})
            if path == "/v1/send":
                peer = data.get("recipient_device_id")
                payload = data.get("payload")
                if not isinstance(peer,str) or not 20 <= len(peer) <= 128 or not isinstance(payload,dict): return response(self,400,{"error":"invalid_message"})
                encoded = json.dumps(payload,separators=(",",":"),ensure_ascii=False)
                if len(encoded.encode()) > 512*1024: return response(self,413,{"error":"payload_too_large"})
                a,b = sorted((uid,peer))
                if c.execute("SELECT 1 FROM pairs WHERE device_a=? AND device_b=?",(a,b)).fetchone() is None:
                    return response(self,403,{"error":"users_not_paired"})
                if c.execute("SELECT 1 FROM devices WHERE device_id=?",(peer,)).fetchone() is None:
                    return response(self,404,{"error":"recipient_not_found"})
                cur = c.execute("INSERT INTO gifts(sender,recipient,payload,created,expires) VALUES(?,?,?,?,?)",(uid,peer,encoded,int(time.time()),int(time.time())+7*86400))
                gift_id = cur.lastrowid
                c.commit()
                return response(self,201,{"id":gift_id})
            if path == "/v1/ack":
                try: ids = [int(x) for x in data.get("ids",[])][:50]
                except (TypeError,ValueError): ids=[]
                if ids:
                    marks=",".join("?" for _ in ids)
                    c.execute("DELETE FROM gifts WHERE recipient=? AND id IN ("+marks+")",(uid,*ids))
                c.commit()
                return response(self,200,{"deleted":len(ids)})
            return response(self,404,{"error":"not_found"})

init()
ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
