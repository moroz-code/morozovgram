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
        c.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
          user_id INTEGER PRIMARY KEY, token_hash TEXT NOT NULL, pair_code_hash TEXT NOT NULL,
          pair_code_expires INTEGER NOT NULL, created INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pairs(
          user_a INTEGER NOT NULL, user_b INTEGER NOT NULL, created INTEGER NOT NULL,
          PRIMARY KEY(user_a,user_b), CHECK(user_a < user_b)
        );
        CREATE TABLE IF NOT EXISTS gifts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, sender INTEGER NOT NULL, recipient INTEGER NOT NULL,
          payload TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL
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
        row = c.execute("SELECT user_id,token_hash FROM devices").fetchall()
        found = None
        candidate = digest(raw)
        for item in row:
            if hmac.compare_digest(candidate, item["token_hash"]): found = int(item["user_id"])
        return found

    def do_GET(self):
        path = urlparse(self.path)
        if path.path == "/health":
            return response(self, 200, {"ok": True, "service": "morozovgram-relay"})
        if path.path != "/v1/inbox": return response(self, 404, {"error":"not_found"})
        with db() as c:
            uid = self.auth(c)
            if uid is None: return response(self, 401, {"error":"unauthorized"})
            q = parse_qs(path.query)
            try: after = max(0, int(q.get("after", ["0"])[0]))
            except ValueError: after = 0
            rows = c.execute("SELECT id,sender,payload,created FROM gifts WHERE recipient=? AND id>? AND expires>? ORDER BY id LIMIT 50", (uid, after, int(time.time()))).fetchall()
            return response(self, 200, {"items":[dict(x) for x in rows]})

    def do_POST(self):
        path = urlparse(self.path).path
        try: data = self.body()
        except (ValueError, json.JSONDecodeError) as e: return response(self, 400, {"error":str(e)})
        with db() as c:
            if path == "/v1/register":
                try: uid = int(data.get("user_id", 0))
                except (TypeError, ValueError): uid = 0
                if uid <= 0 or uid > 2**63-1: return response(self, 400, {"error":"invalid_user_id"})
                existing = c.execute("SELECT user_id FROM devices WHERE user_id=?", (uid,)).fetchone()
                if existing is not None and self.auth(c) != uid:
                    return response(self, 409, {"error":"device_already_registered"})
                token = secrets.token_urlsafe(36)
                code = "%06d" % secrets.randbelow(1000000)
                c.execute("INSERT INTO devices(user_id,token_hash,pair_code_hash,pair_code_expires,created) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET token_hash=excluded.token_hash,pair_code_hash=excluded.pair_code_hash,pair_code_expires=excluded.pair_code_expires,created=excluded.created", (uid,digest(token),digest(code),int(time.time())+600,int(time.time())))
                return response(self, 200, {"token":token,"pair_code":code,"pair_code_expires_in":600})
            uid = self.auth(c)
            if uid is None: return response(self, 401, {"error":"unauthorized"})
            if path == "/v1/pair":
                code = str(data.get("code","")).strip()
                if len(code) != 6 or not code.isdigit(): return response(self, 400, {"error":"invalid_pair_code"})
                rows = c.execute("SELECT user_id,pair_code_hash,pair_code_expires FROM devices").fetchall()
                peer = next((int(r["user_id"]) for r in rows if r["pair_code_expires"] > int(time.time()) and hmac.compare_digest(r["pair_code_hash"],digest(code))),None)
                if peer is None: return response(self, 404, {"error":"pair_code_expired_or_unknown"})
                if peer == uid: return response(self, 400, {"error":"cannot_pair_self"})
                a,b = sorted((uid,peer))
                c.execute("INSERT OR IGNORE INTO pairs(user_a,user_b,created) VALUES(?,?,?)",(a,b,int(time.time())))
                return response(self, 200, {"paired_user_id":peer})
            if path == "/v1/send":
                try: peer = int(data.get("recipient",0))
                except (TypeError,ValueError): peer = 0
                payload = data.get("payload")
                if peer <= 0 or not isinstance(payload,dict): return response(self,400,{"error":"invalid_message"})
                encoded = json.dumps(payload,separators=(",",":"),ensure_ascii=False)
                if len(encoded.encode()) > 512*1024: return response(self,413,{"error":"payload_too_large"})
                a,b = sorted((uid,peer))
                if c.execute("SELECT 1 FROM pairs WHERE user_a=? AND user_b=?",(a,b)).fetchone() is None:
                    return response(self,403,{"error":"users_not_paired"})
                cur = c.execute("INSERT INTO gifts(sender,recipient,payload,created,expires) VALUES(?,?,?,?,?)",(uid,peer,encoded,int(time.time()),int(time.time())+7*86400))
                return response(self,201,{"id":cur.lastrowid})
            if path == "/v1/ack":
                try: ids = [int(x) for x in data.get("ids",[])][:50]
                except (TypeError,ValueError): ids=[]
                if ids:
                    marks=",".join("?" for _ in ids)
                    c.execute("DELETE FROM gifts WHERE recipient=? AND id IN ("+marks+")",(uid,*ids))
                return response(self,200,{"deleted":len(ids)})
            return response(self,404,{"error":"not_found"})

init()
ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
