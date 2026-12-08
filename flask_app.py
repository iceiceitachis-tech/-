#!/usr/bin/env python3
# NEXORA Multi-Game Lounge: Snooker (Strict Shot Along Aim Guide Line, Full-Screen 360 Orbit After Shot, Cue Hides After Shot & Returns On Your Next Turn, Clean Shot Line, Felt Friction & Standard Scoring), Chess & Checkers (International Rules & Pro Auto-Play), Admin, Auth, Daily Gold Market, Vault & Chat - Flask Edition (Port 5000)
# Run directly: python nexora_snooker_chat.txt  -> http://127.0.0.1:5000
# PythonAnywhere WSGI: import `app` or `application` from this file.

import hashlib
import math
import os
import random
import re
import secrets
import sqlite3
import string
import threading
import time
from flask import Flask, Response, jsonify, request

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))
DB_PATH = os.environ.get("NEXORA_DB", "nexora_users.db")
ADMIN_USER = os.environ.get("NEXORA_ADMIN_USER", "ice1482et")
ADMIN_PASS = os.environ.get("NEXORA_ADMIN_PASS", "1842111482")

app = Flask(__name__)
application = app

ROOMS = {}
ROOMS_LOCK = threading.Lock()
DB_LOCK = threading.Lock()
SESSIONS = {}

GOLD_MARKET_LOCK = threading.Lock()
GOLD_START_PRICE_PER_BAHT = 50_000.0
GOLD_MAX_PRICE_PER_BAHT = 1_000_000.0
GOLD_MIN_PRICE_PER_BAHT = 10_000.0
GOLD_DAY_SECONDS = 86_400.0  # เปลี่ยนราคาทุกๆ 1 วัน (24 ชั่วโมง)
GOLD_MARKET_STATE = {
    "baht_price": GOLD_START_PRICE_PER_BAHT,
    "last_tick": time.time(),
    "trend": 0.0,
}


def get_live_gold_market():
    """คำนวณราคาทองคำต่อ 1 บาทที่เปลี่ยนทุกๆ 1 วัน เริ่มที่ 50,000 และไม่เกิน 1,000,000 บาท"""
    with GOLD_MARKET_LOCK:
        now = time.time()
        elapsed = max(0.0, now - GOLD_MARKET_STATE["last_tick"])
        if elapsed >= GOLD_DAY_SECONDS:
            days_passed = min(int(elapsed // GOLD_DAY_SECONDS), 365)
            price = GOLD_MARKET_STATE["baht_price"]
            trend = GOLD_MARKET_STATE["trend"]
            for _ in range(days_passed):
                wave = math.sin(now * 0.0001) * 0.025
                shock = random.uniform(-0.085, 0.095)
                trend = trend * 0.5 + (wave + shock) * 0.5
                drift = 0.015 if price < 300_000 else (-0.01 if price > 850_000 else 0.005)
                factor = 1.0 + trend + drift
                price = max(GOLD_MIN_PRICE_PER_BAHT, min(GOLD_MAX_PRICE_PER_BAHT, price * factor))
            GOLD_MARKET_STATE["baht_price"] = round(price, 2)
            GOLD_MARKET_STATE["last_tick"] += days_passed * GOLD_DAY_SECONDS
            GOLD_MARKET_STATE["trend"] = trend

        baht_sell = round(GOLD_MARKET_STATE["baht_price"], 2)
        baht_buy = round(min(GOLD_MAX_PRICE_PER_BAHT, baht_sell * 1.018), 2)
        seconds_until_next_change = max(0.0, GOLD_DAY_SECONDS - (now - GOLD_MARKET_STATE["last_tick"]))
        return {
            "baht_buy": baht_buy,
            "baht_sell": baht_sell,
            "max_baht_price": GOLD_MAX_PRICE_PER_BAHT,
            "start_baht_price": GOLD_START_PRICE_PER_BAHT,
            "interval_seconds": GOLD_DAY_SECONDS,
            "seconds_until_next_change": round(seconds_until_next_change, 1),
            "updated_at": GOLD_MARKET_STATE["last_tick"],
        }


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000
    ).hex()


def init_db():
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    balance REAL NOT NULL DEFAULT 0.0,
                    is_pro INTEGER NOT NULL DEFAULT 0,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                )
            """)
            cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
            if "balance" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN balance REAL NOT NULL DEFAULT 0.0")
            if "is_pro" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN is_pro INTEGER NOT NULL DEFAULT 0")
            if "is_admin" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS gold_inventory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    label TEXT NOT NULL,
                    weight_val REAL NOT NULL,
                    unit TEXT NOT NULL,
                    purity TEXT NOT NULL,
                    stamp_code TEXT NOT NULL,
                    serial_no TEXT NOT NULL,
                    price REAL NOT NULL,
                    created_at REAL NOT NULL
                )
            """)

            adm_row = conn.execute("SELECT id FROM users WHERE username = ?", (ADMIN_USER.lower(),)).fetchone()
            if not adm_row:
                salt = secrets.token_hex(16)
                pw_hash = _hash_password(ADMIN_PASS, salt)
                conn.execute(
                    "INSERT INTO users (username, display_name, salt, password_hash, balance, is_pro, is_admin, created_at) VALUES (?, ?, ?, ?, ?, 1, 1, ?)",
                    (ADMIN_USER.lower(), "ผู้ดูแลระบบ (ADMIN)", salt, pw_hash, 1_000_000.0, time.time())
                )
            else:
                conn.execute("UPDATE users SET is_admin = 1, is_pro = 1 WHERE username = ?", (ADMIN_USER.lower(),))

            conn.commit()
        finally:
            conn.close()


init_db()


def _get_current_user(data=None):
    token = None
    if isinstance(data, dict):
        token = data.get("token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
    if not token:
        return None
    with DB_LOCK:
        sess = SESSIONS.get(token)
        if not sess:
            return None
        username = sess["username"]
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT username, display_name, balance, is_pro, is_admin FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            if not row:
                return None
            return {
                "username": row[0],
                "display_name": row[1],
                "balance": float(row[2] or 0.0),
                "is_pro": bool(row[3]),
                "is_admin": bool(row[4]),
            }
        finally:
            conn.close()


def generate_room_code():
    chars = string.digits + string.ascii_uppercase
    while True:
        code = "".join(random.choices(chars, k=3))
        if code not in ROOMS:
            return code


def create_initial_rack(rule="15"):
    tx, ty, tw, th = 95, 65, 1010, 570
    cx = tx + tw * 0.72
    cy = ty + th / 2.0
    ball_radius = 11
    balls = [{"x": tx + tw * 0.25, "y": cy, "vx": 0.0, "vy": 0.0, "color": "white", "active": True}]
    spots = [
        ("yellow", tx + tw * 0.25, ty + th * 0.25),
        ("green",  tx + tw * 0.25, ty + th * 0.75),
        ("brown",  tx + tw * 0.25, cy),
        ("blue",   tx + tw * 0.50, cy),
        ("pink",   tx + tw * 0.62, cy),
        ("black",  tx + tw * 0.88, cy),
    ]
    for color, bx, by in spots:
        balls.append({"x": bx, "y": by, "vx": 0.0, "vy": 0.0, "color": color, "active": True})
    count = 15 if rule == "15" else (6 if rule == "6" else 0)
    sp = ball_radius * 2.08
    n = 0
    for row in range(5):
        if n >= count:
            break
        for col in range(row + 1):
            if n >= count:
                break
            balls.append({
                "x": cx + row * sp * 0.88,
                "y": cy + (col - row / 2.0) * sp,
                "vx": 0.0,
                "vy": 0.0,
                "color": "red",
                "active": True
            })
            n += 1
    return balls


def create_initial_chess_board():
    return [
        ["bR", "bN", "bB", "bQ", "bK", "bB", "bN", "bR"],
        ["bP"] * 8,
        [""] * 8,
        [""] * 8,
        [""] * 8,
        [""] * 8,
        ["wP"] * 8,
        ["wR", "wN", "wB", "wQ", "wK", "wB", "wN", "wR"],
    ]


def create_initial_checkers_board():
    board = [["" for _ in range(8)] for _ in range(8)]
    for r in range(3):
        for c in range(8):
            if (r + c) % 2 == 1:
                board[r][c] = "bM"
    for r in range(5, 8):
        for c in range(8):
            if (r + c) % 2 == 1:
                board[r][c] = "wM"
    return board


def _cleanup_expired_rooms(now):
    expired = [k for k, v in ROOMS.items() if now - v.get("updated", now) > 7200]
    for k in expired:
        del ROOMS[k]


HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>NEXORA Lounge: International Snooker, Chess, Checkers, Admin, Pro & Chat</title>
<style>
:root{color-scheme:dark;--gold:#e6be63;--gold-soft:rgba(230,190,99,0.22);--panel:#192520;--muted:#b7c9c0;--chalk:#2c82c9;--emerald:#188253}
*{box-sizing:border-box}
body{
 margin:0;
 background:
  radial-gradient(circle at 15% 0%, rgba(230,190,99,0.12), transparent 42%),
  radial-gradient(circle at 85% 10%, rgba(30,150,96,0.18), transparent 45%),
  radial-gradient(ellipse at top,#223830,#0d1412 72%);
 color:#f5f4ed;
 font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
 touch-action:pan-y;
 min-height:100vh;
 -webkit-font-smoothing:antialiased;
}
header{
 padding:12px 18px;
 display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;
 background:linear-gradient(180deg,rgba(20,31,27,0.92),rgba(13,20,18,0.88));
 backdrop-filter:blur(12px);
 border-bottom:1px solid rgba(230,190,99,0.22);
 box-shadow:0 8px 28px rgba(0,0,0,0.45);
 position:sticky;top:0;z-index:120;
}
.brand{
 font-size:clamp(22px,4vw,32px);font-weight:950;letter-spacing:3.5px;
 background:linear-gradient(135deg,#fff0be 0%,#e6be63 45%,#b78420 100%);
 -webkit-background-clip:text;-webkit-text-fill-color:transparent;
 filter:drop-shadow(0 2px 10px rgba(230,190,99,0.25));
}
.sub{font-size:11.5px;color:var(--muted);letter-spacing:0.6px;margin-top:2px}
main{max-width:1200px;margin:auto;padding:14px 14px 86px}

.header-right{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.balance-pill{
 background:linear-gradient(135deg,rgba(56,41,11,0.9),rgba(29,21,6,0.95));
 border:1.5px solid rgba(255,222,135,0.75);color:#ffe8a8;
 padding:6px 14px;border-radius:12px;font-size:13px;font-weight:900;
 box-shadow:0 4px 16px rgba(230,190,99,0.22), inset 0 1px 0 rgba(255,255,255,0.2);
}
.pro-badge{
 background:linear-gradient(135deg,#9333ea,#581c87);
 border:1.5px solid #f0abfc;color:#fdf4ff;
 padding:4px 11px;border-radius:999px;font-size:11px;font-weight:900;
 box-shadow:0 0 14px rgba(217,70,239,0.5);
}
.admin-badge{
 background:linear-gradient(135deg,#dc2626,#7f1d1d);
 border:1.5px solid #fca5a5;color:#fff;
 padding:4px 11px;border-radius:999px;font-size:11px;font-weight:900;
 box-shadow:0 0 12px rgba(239,68,68,0.4);
}
.user-pill{
 background:rgba(20,34,29,0.9);border:1px solid rgba(112,158,136,0.45);color:#dcf7ea;
 padding:5px 12px;border-radius:12px;font-size:13px;font-weight:700;
 display:flex;align-items:center;gap:8px;flex-wrap:wrap;
 box-shadow:0 4px 14px rgba(0,0,0,0.35);
}
.logout-mini-btn{
 background:linear-gradient(135deg,#662424,#431414);border:1px solid #b54c4c;color:#ffdada;
 padding:4px 10px;min-height:28px;border-radius:8px;font-size:11px;font-weight:800;
}
.logout-mini-btn:hover{background:linear-gradient(135deg,#7e2d2d,#541a1a)}

.lobby-box{
 max-width:580px;margin:22px auto;
 background:linear-gradient(165deg,rgba(27,40,35,0.94),rgba(15,23,20,0.96));
 backdrop-filter:blur(14px);
 border:1.5px solid rgba(230,190,99,0.38);
 border-radius:22px;padding:24px;
 box-shadow:0 24px 64px rgba(0,0,0,0.75), inset 0 1px 0 rgba(255,255,255,0.08);
 text-align:center;
}
.lobby-title{
 font-size:23px;font-weight:900;
 background:linear-gradient(135deg,#fff0be,#e6be63);
 -webkit-background-clip:text;-webkit-text-fill-color:transparent;
 margin-bottom:6px;
}
.lobby-desc{font-size:13px;color:var(--muted);margin-bottom:18px;line-height:1.5}
.lobby-section{
 background:rgba(12,19,16,0.82);border:1px solid rgba(92,126,110,0.38);
 border-radius:15px;padding:16px;margin-bottom:14px;
 box-shadow:inset 0 2px 10px rgba(0,0,0,0.35);
}
.code-display{
 font-size:44px;font-weight:900;letter-spacing:10px;color:#fff;
 background:radial-gradient(circle at center,#182722,#090f0d);
 border:2px dashed var(--gold);border-radius:14px;padding:12px;margin:12px 0;font-family:monospace;
 text-shadow:0 0 18px rgba(230,190,99,0.35);
}
.code-input{
 width:168px;text-align:center;font-size:28px;font-weight:900;letter-spacing:8px;text-transform:uppercase;
 background:#090f0d;color:var(--gold);border:2px solid #597567;border-radius:12px;padding:10px;font-family:monospace;
}
.code-input:focus{outline:none;border-color:var(--gold);box-shadow:0 0 14px rgba(230,190,99,0.3)}
.btn-group{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:12px}
.status-badge{
 display:inline-block;padding:5px 14px;border-radius:999px;font-size:12px;font-weight:800;
 background:rgba(36,62,51,0.9);border:1px solid rgba(126,242,178,0.35);color:#9ef5c5;margin-bottom:10px;
}

.game-type-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:12px}
.game-type-card{
 background:linear-gradient(155deg,rgba(27,41,35,0.9),rgba(15,24,20,0.95));
 border:1.5px solid rgba(91,126,109,0.45);border-radius:14px;
 padding:12px 8px;cursor:pointer;text-align:center;transition:all .18s ease;
}
.game-type-card:hover{transform:translateY(-2px);border-color:#a3c7b5;background:rgba(34,52,44,0.95)}
.game-type-card.selected{
 background:linear-gradient(155deg,rgba(68,50,14,0.92),rgba(28,21,7,0.96));
 border:2px solid #ffd97d;box-shadow:0 6px 22px rgba(230,190,99,0.32), inset 0 1px 0 rgba(255,255,255,0.2);
 transform:translateY(-2px);
}
.game-type-icon{font-size:28px;display:block;margin-bottom:4px;filter:drop-shadow(0 3px 6px rgba(0,0,0,0.5))}
.game-type-name{font-size:13.5px;font-weight:900;color:#fff}
.game-type-sub{font-size:10px;color:var(--muted);margin-top:2px;line-height:1.3}

.gold-shop-btn{
 width:100%;
 background:linear-gradient(135deg,#dfb03d 0%,#b8841c 50%,#8c610d 100%);
 border:2px solid #ffe699;color:#fff;font-size:16px;font-weight:950;
 padding:13px 16px;border-radius:14px;
 box-shadow:0 8px 24px rgba(230,190,99,0.36), inset 0 1px 0 rgba(255,255,255,0.4);
 text-shadow:0 1px 3px rgba(0,0,0,0.55);
}
.gold-shop-btn:hover{filter:brightness(1.08);transform:translateY(-1px)}

.admin-panel-btn{
 width:100%;
 background:linear-gradient(135deg,#b91c1c,#691111);
 border:2px solid #fca5a5;color:#fff;font-size:15px;font-weight:900;
 padding:11px 16px;border-radius:14px;margin-bottom:10px;
 box-shadow:0 6px 22px rgba(220,38,38,0.34);
}
.admin-panel-btn:hover{filter:brightness(1.1)}

.pro-auto-toggle-btn{
 background:linear-gradient(135deg,#9333ea,#581c87)!important;
 border:1.5px solid #f0abfc!important;color:#fff!important;
 font-weight:900!important;
 box-shadow:0 4px 16px rgba(192,38,211,0.35);
}
.pro-auto-toggle-btn.active-pro{
 background:linear-gradient(135deg,#16a34a,#14532d)!important;
 border:1.5px solid #86efac!important;
 box-shadow:0 0 20px rgba(74,222,128,0.55);
}

.live-ticker-box{
 background:linear-gradient(145deg,rgba(14,24,20,0.92),rgba(10,17,14,0.95));
 border:1px solid rgba(92,130,112,0.42);border-radius:14px;
 padding:11px 14px;margin-bottom:14px;text-align:left;
}
.live-ticker-row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px}
.ticker-badge{
 background:rgba(25,58,44,0.9);border:1px solid rgba(76,209,146,0.55);color:#95f7c4;
 padding:3px 10px;border-radius:999px;font-size:11px;font-weight:800;
}

.auth-tabs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:16px;background:rgba(10,16,14,0.9);padding:5px;border-radius:13px;border:1px solid rgba(82,115,99,0.4)}
.auth-tab{background:transparent;border:none;color:var(--muted);min-height:38px;border-radius:9px;font-size:14px;font-weight:800}
.auth-tab.active{background:linear-gradient(135deg,#b5892d,#7d5b18);color:#fff;box-shadow:0 4px 12px rgba(0,0,0,0.45)}
.auth-field{text-align:left;margin-bottom:12px}
.auth-field label{display:block;font-size:12px;color:#cde0d6;margin-bottom:5px;font-weight:700}
.auth-input{
 width:100%;background:#0a110e;border:1.5px solid #496155;border-radius:11px;
 color:#fff;padding:11px 13px;font-size:14px;outline:none;transition:border-color .15s,box-shadow .15s;
}
.auth-input:focus{border-color:var(--gold);box-shadow:0 0 0 3px rgba(230,190,99,0.16)}
.auth-msg{min-height:20px;font-size:13px;font-weight:700;margin-top:10px}
.auth-msg.err{color:#ff8585}
.auth-msg.ok{color:#7ef2b2}

.hidden{display:none!important}
.scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;margin:6px 0 12px}
.score{
 background:linear-gradient(155deg,rgba(36,52,46,0.92),rgba(20,30,27,0.96));
 border:1.5px solid rgba(112,140,125,0.45);border-radius:14px;padding:10px 12px;text-align:center;
 transition:all .2s ease;box-shadow:0 6px 18px rgba(0,0,0,0.35);
}
.score.active-turn{
 border-color:#ffd97d;
 box-shadow:0 0 20px rgba(230,190,99,0.32), inset 0 1px 0 rgba(255,255,255,0.15);
}
.score strong{display:block;font-size:clamp(24px,4vw,34px);color:#ffe08c;font-weight:950}
.score small{color:var(--muted);font-weight:700}
.turn{
 align-self:center;text-align:center;color:#ffe6a3;font-weight:800;font-size:14px;
 background:linear-gradient(145deg,rgba(26,40,34,0.95),rgba(16,25,21,0.98));
 padding:9px 16px;border-radius:12px;border:1.5px solid rgba(230,190,99,0.45);
 box-shadow:0 6px 18px rgba(0,0,0,0.4);
}

.stage{
 background:linear-gradient(165deg,rgba(23,33,29,0.95),rgba(13,20,17,0.98));
 border:1.5px solid rgba(105,134,119,0.45);border-radius:20px;padding:10px;
 box-shadow:0 22px 56px rgba(0,0,0,0.75), inset 0 1px 0 rgba(255,255,255,0.08);
 position:relative;transition:all .25s ease;
}
canvas#table{
 display:block;width:100%;height:auto;aspect-ratio:1.72/1;border-radius:13px;
 touch-action:none;user-select:none;-webkit-user-select:none;
 box-shadow:inset 0 0 24px rgba(0,0,0,0.65);
}

.top-table-actions{
 position:absolute;top:16px;right:16px;z-index:20;
 display:flex;gap:8px;align-items:center;flex-wrap:wrap;
}
.cam-pill-btn, .fs-btn, .in-screen-chat-btn{
 background:rgba(15,24,20,0.9);backdrop-filter:blur(8px);
 border:1.5px solid rgba(230,190,99,0.85);color:#ffe49e;
 border-radius:11px;padding:7px 13px;font-size:12px;font-weight:850;
 min-height:34px;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,0.65);
 display:flex;align-items:center;gap:6px;
}
.in-screen-chat-btn{
 background:linear-gradient(135deg,#247a50,#164e33);
 border-color:#86efac;color:#fff;
}
.cam-pill-btn.cue-active{
 background:linear-gradient(135deg,#2d7550,#1b4d34);
 border-color:#72ebb0;color:#fff;
}
.cam-pill-btn:hover, .fs-btn:hover, .in-screen-chat-btn:hover{filter:brightness(1.12);transform:translateY(-1px)}

.aim-power-topleft{
 position:absolute;top:16px;left:16px;z-index:22;
 background:linear-gradient(145deg,rgba(18,29,24,0.95),rgba(10,17,14,0.96));
 backdrop-filter:blur(8px);
 border:2px solid #ffd56b;border-radius:13px;padding:8px 14px;
 color:#fff;font-weight:900;font-size:13px;
 box-shadow:0 8px 24px rgba(0,0,0,0.8), 0 0 16px rgba(255,213,107,0.25);
 pointer-events:none;
}
.aim-power-topleft b{color:#ffd56b;font-size:17px;margin-left:4px}

.fs-score-left, .fs-score-right, .fs-turn-topleft, .fs-chalk-left{
 display:none;position:fixed;z-index:25;
 background:rgba(16,24,21,0.9);backdrop-filter:blur(8px);
 border:1.5px solid #53665b;border-radius:11px;padding:6px 13px;
 font-size:12px;font-weight:700;color:#f4f3eb;pointer-events:none;
 align-items:center;gap:6px;box-shadow:0 4px 16px #0009;
}
.fs-turn-topleft{top:10px;left:12px;border-color:rgba(226,189,104,0.75);color:#f3dfa9;white-space:nowrap}
.fs-chalk-left{
 top:50%;left:10px;transform:translateY(-50%);
 pointer-events:auto;flex-direction:column;padding:8px 10px;gap:5px;
 background:linear-gradient(145deg,#1e88e5,#0d47a1)!important;
 border:1.5px solid #90caf9!important;color:#fff!important;
 cursor:pointer;box-shadow:0 6px 18px rgba(13,71,161,0.65);
}
.fs-chalk-left:active{transform:translateY(-50%) scale(.96)}
.fs-chalk-pct{font-size:11px;font-weight:900;color:#e3f2fd}

.fs-score-left{bottom:10px;left:12px;border-color:rgba(226,189,104,0.65)}
.fs-score-right{bottom:10px;right:12px;border-color:rgba(226,189,104,0.65)}
.fs-score-left b, .fs-score-right b{color:var(--gold);font-size:16px;font-weight:900}
.fs-active{border-color:var(--gold)!important;box-shadow:0 0 14px rgba(226,189,104,0.35)}

.stage.is-fullscreen{
 position:fixed!important;inset:0!important;z-index:9999!important;
 width:100vw!important;height:100vh!important;margin:0!important;
 padding:42px 84px 42px 84px!important;
 border-radius:0!important;border:none!important;background:#090e0c!important;
 display:flex!important;align-items:center!important;justify-content:center!important;
}
.stage.is-fullscreen canvas#table{
 width:auto!important;height:auto!important;
 max-width:100%!important;max-height:100%!important;
 aspect-ratio:1.72/1!important;
 box-shadow:0 0 48px #000d;
}
.stage.is-fullscreen .fs-score-left,
.stage.is-fullscreen .fs-score-right,
.stage.is-fullscreen .fs-turn-topleft,
.stage.is-fullscreen .fs-chalk-left{display:flex}
.stage.is-fullscreen .aim-power-topleft{top:48px;left:92px}

.in-stage-chat-box{
 position:absolute;
 right:12px;
 bottom:12px;
 z-index:45;
 width:min(290px, calc(100% - 24px));
 max-height:min(250px, calc(100% - 92px));
 background:linear-gradient(165deg,rgba(18,29,25,0.96),rgba(11,18,15,0.98));
 backdrop-filter:blur(10px);
 border:1.5px solid rgba(230,190,99,0.85);
 border-radius:16px;
 display:flex;
 flex-direction:column;
 overflow:hidden;
 box-shadow:0 16px 38px rgba(0, 0, 0, 0.88), 0 0 18px rgba(230,190,99,0.16);
}
.in-stage-chat-box .chat-header{padding:7px 11px}
.in-stage-chat-box .chat-header-title{font-size:12px}
.in-stage-chat-box .chat-messages{padding:8px;gap:6px;font-size:12px}
.in-stage-chat-box .chat-bubble{padding:6px 10px;font-size:12px;border-radius:11px}
.in-stage-chat-box .chat-img{max-width:148px;max-height:112px}
.in-stage-chat-box .chat-quick-bar{padding:4px 8px;gap:4px}
.in-stage-chat-box .chat-quick-chip{padding:2px 7px;font-size:10px;min-height:22px}
.in-stage-chat-box .chat-input-area{padding:6px 8px;gap:5px}
.in-stage-chat-box .chat-img-btn{min-height:30px;padding:0 7px;font-size:14px;border-radius:8px}
.in-stage-chat-box .chat-text-input{min-height:30px;padding:5px 8px;font-size:12px;border-radius:8px}
.in-stage-chat-box .chat-send-btn{min-height:30px;padding:0 10px;font-size:12px;border-radius:8px}
.in-stage-chat-box .chat-close-btn{min-height:24px;padding:2px 8px;font-size:11px}

.center-chat-popup{
 position:fixed;
 left:50%;
 top:50%;
 transform:translate(-50%, -50%);
 z-index:26000;
 width:min(365px, calc(100vw - 28px));
 background:linear-gradient(160deg, rgba(24, 38, 32, 0.98), rgba(11, 18, 15, 0.99));
 backdrop-filter:blur(12px);
 border:2px solid #ffd97d;
 border-radius:20px;
 padding:16px;
 color:#f5f4ed;
 box-shadow:0 24px 64px rgba(0, 0, 0, 0.94), 0 0 28px rgba(230, 190, 99, 0.36);
 animation:popCenterIn .2s cubic-bezier(.2,.9,.3,1.2);
}
@keyframes popCenterIn{
 from{opacity:0;transform:translate(-50%, -44%) scale(0.95)}
 to{opacity:1;transform:translate(-50%, -50%) scale(1)}
}
.center-popup-sender{
 font-size:13px;font-weight:900;color:#ffe08c;
 margin-bottom:7px;display:flex;align-items:center;justify-content:space-between;
}
.center-popup-msg{
 background:rgba(0,0,0,0.4);border:1px solid rgba(255,255,255,0.12);
 border-radius:12px;padding:10px 12px;font-size:14px;line-height:1.45;
 margin-bottom:10px;word-break:break-word;
}
.center-popup-img{
 max-width:100%;max-height:145px;border-radius:10px;display:block;margin-top:6px;
}
.center-popup-reply-row{
 display:flex;gap:6px;align-items:center;
}
.center-popup-input{
 flex:1;background:#0a110e;border:1.5px solid #597567;border-radius:10px;
 color:#fff;padding:8px 10px;font-size:13px;min-height:36px;outline:none;
}
.center-popup-input:focus{border-color:var(--gold)}

.compact-dock{
 display:flex;justify-content:space-between;align-items:center;gap:10px;
 flex-wrap:wrap;margin-top:10px;
 background:linear-gradient(145deg,rgba(23,34,29,0.94),rgba(15,23,20,0.96));
 border:1px solid rgba(88,122,106,0.42);border-radius:14px;padding:10px 14px;
 box-shadow:0 6px 20px rgba(0,0,0,0.35);
}
.compact-left{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.compact-right{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-left:auto}
.blue-chalk-btn{
 background:linear-gradient(135deg,#1e88e5,#0d47a1)!important;
 border:1.5px solid #90caf9!important;color:#fff!important;
 font-weight:850;padding:10px 15px;border-radius:11px;cursor:pointer;
 box-shadow:0 4px 16px rgba(30,136,229,0.4), inset 0 1px 0 rgba(255,255,255,0.25);
}
.blue-chalk-btn:hover{filter:brightness(1.1)}
.pull-power-pad{
 display:flex;align-items:center;gap:8px;background:#0b120f;
 border:1.5px solid rgba(230,190,99,0.8);border-radius:11px;padding:7px 12px;
 user-select:none;touch-action:none;cursor:ns-resize;
}
.pull-power-pad.pulling{background:#28210f;box-shadow:0 0 16px rgba(230,190,99,0.42)}

.controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:8px;margin-top:10px}
button,select{
 background:linear-gradient(145deg,#2c3c35,#1e2a25);color:#fff;
 border:1px solid rgba(118,148,133,0.5);border-radius:11px;
 padding:11px 10px;font-size:13px;font-weight:750;min-height:44px;
 cursor:pointer;transition:transform .12s ease,background .15s ease,box-shadow .15s ease;
 box-shadow:0 3px 10px rgba(0,0,0,0.28);
}
button:hover{background:linear-gradient(145deg,#374b42,#25342e);border-color:#9fc2b1}
button:active{transform:scale(.97)}
button.primary{
 background:linear-gradient(135deg,#b5892d,#7c5a17);
 border-color:#ffd97d;color:#fff;
 box-shadow:0 4px 14px rgba(181,137,45,0.28);
}
button.primary:hover{filter:brightness(1.08)}
button.ai-btn{
 background:linear-gradient(135deg,#257a50,#164f33);
 border-color:#6ee7ad;color:#fff;
 box-shadow:0 4px 14px rgba(37,122,80,0.3);
}
button.ai-btn:hover{filter:brightness(1.08)}
button.stop-cashout-btn{
 background:linear-gradient(135deg,#e07a0c,#994206);
 border-color:#fde047;color:#fff;font-weight:900;
 box-shadow:0 4px 16px rgba(224,122,12,0.32);
}
button.stop-cashout-btn:hover{filter:brightness(1.08)}
button.danger{
 background:linear-gradient(135deg,#6e2626,#471515);
 border-color:#c25555;color:#fff;
}
button.danger:hover{filter:brightness(1.08)}

.panel{
 margin-top:10px;
 background:linear-gradient(155deg,rgba(26,38,33,0.94),rgba(15,23,20,0.97));
 border:1px solid rgba(88,122,106,0.42);border-radius:14px;padding:13px 15px;
 box-shadow:0 8px 24px rgba(0,0,0,0.35);
}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.row label{font-size:13px;color:var(--muted)}
input[type=range]{width:min(190px,42vw);accent-color:var(--gold)}

.chalk-meter-wrap{display:flex;align-items:center;gap:8px;background:#0c1411;padding:6px 11px;border-radius:10px;border:1px solid rgba(66,102,86,0.5)}
.chalk-bar-bg{width:82px;height:9px;background:#070c0a;border-radius:99px;overflow:hidden;border:1px solid #3c5449}
.chalk-bar-fill{height:100%;width:100%;background:linear-gradient(90deg,#2c82c9,#68c9ff);transition:width .2s}

#message, #boardMessage{color:#ffe294;min-height:24px;font-weight:800;font-size:15px}
.rule-hint{color:#a4c9b7;font-size:12px;margin-top:6px;line-height:1.45}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px}
.stat{background:rgba(11,18,15,0.85);border:1px solid rgba(64,95,81,0.35);border-radius:10px;padding:9px;text-align:center;font-size:12px;color:var(--muted)}
.stat b{display:block;color:#fff;font-size:18px;margin-top:2px}
.room-pill{
 background:rgba(16,26,22,0.95);border:1.5px solid var(--gold);color:#ffe49e;
 padding:5px 12px;border-radius:10px;font-family:monospace;font-weight:900;font-size:14px;
 box-shadow:0 0 12px rgba(230,190,99,0.2);
}

.board-lounge-wrap{max-width:740px;margin:0 auto;position:relative}
.board-frame{
 background:linear-gradient(145deg,#66391b,#2e1608);
 border:3px solid #e0b05b;border-radius:22px;padding:16px;
 box-shadow:0 26px 64px rgba(0,0,0,0.9), inset 0 2px 12px rgba(255,228,165,0.35);
 position:relative;
}
.board-top-bar{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap}
.board-top-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.board-game-badge{
 background:rgba(15,24,20,0.9);border:1.5px solid var(--gold);color:#ffe49e;
 padding:6px 13px;border-radius:10px;font-size:12px;font-weight:850;
}
.board-lounge-wrap.is-fullscreen{
 position:fixed!important;inset:0!important;z-index:9999!important;
 max-width:100vw!important;width:100vw!important;height:100vh!important;
 background:#090e0c!important;padding:12px 16px!important;
 display:flex!important;flex-direction:column!important;justify-content:center!important;align-items:center!important;
}
.board-lounge-wrap.is-fullscreen .board-frame{width:min(78vh, 88vw)!important;padding:10px!important}
.board-lounge-wrap.is-fullscreen .scoreboard{width:min(78vh, 88vw)!important;margin-bottom:6px!important}
.board-lounge-wrap.is-fullscreen .controls,
.board-lounge-wrap.is-fullscreen .captured-tray,
.board-lounge-wrap.is-fullscreen .panel{display:none!important}
.board-inner-bevel{background:#180b04;padding:8px;border-radius:13px;border:2px solid #94612e;box-shadow:inset 0 5px 16px #000d}
.board-grid{display:grid;grid-template-columns:repeat(8,1fr);aspect-ratio:1/1;width:100%;border-radius:7px;overflow:hidden;user-select:none;touch-action:manipulation}
.sq{position:relative;display:flex;align-items:center;justify-content:center;cursor:pointer;transition:filter .12s}
.sq.light{background:linear-gradient(135deg,#f6e4c8,#e4c496);box-shadow:inset 0 0 10px rgba(130,85,40,0.22)}
.sq.dark{background:linear-gradient(135deg,#8c562e,#61381b);box-shadow:inset 0 0 12px rgba(0,0,0,0.44)}
.sq.selected{box-shadow:inset 0 0 0 4px #ffd54f, 0 0 18px rgba(255,213,79,0.78)!important;z-index:2}
.sq.last-from{background:linear-gradient(135deg,rgba(255,224,102,0.58),rgba(218,175,55,0.45))!important}
.sq.last-to{background:linear-gradient(135deg,rgba(110,231,160,0.55),rgba(55,175,110,0.44))!important}
.sq.valid-move::after{
 content:"";width:28%;height:28%;border-radius:50%;
 background:radial-gradient(circle,#7ef2b2,#259b5c);
 box-shadow:0 2px 8px rgba(0,0,0,0.6);pointer-events:none;
}
.sq.valid-capture::after{
 content:"";position:absolute;inset:8%;border-radius:50%;
 border:4px solid #ff6b6b;box-shadow:0 0 12px rgba(255,80,80,0.75);pointer-events:none;
}
.sq-coord-rank{position:absolute;top:2px;left:4px;font-size:10px;font-weight:900;opacity:0.65;pointer-events:none}
.sq-coord-file{position:absolute;bottom:1px;right:4px;font-size:10px;font-weight:900;opacity:0.65;pointer-events:none}
.sq.light .sq-coord-rank, .sq.light .sq-coord-file{color:#5c3818}
.sq.dark .sq-coord-rank, .sq.dark .sq-coord-file{color:#f0d9b5}

.chess-piece{width:86%;height:86%;display:flex;align-items:center;justify-content:center;transition:transform .16s cubic-bezier(.2,.9,.3,1.2);pointer-events:none;position:relative}
.sq:hover .chess-piece{transform:translateY(-3px) scale(1.05)}
.chess-piece svg{width:100%;height:100%;filter:drop-shadow(0 6px 6px rgba(0,0,0,0.72))}

.checker-disc{width:80%;height:80%;border-radius:50%;position:relative;display:flex;align-items:center;justify-content:center;transition:transform .16s cubic-bezier(.2,.9,.3,1.2);pointer-events:none}
.sq:hover .checker-disc{transform:translateY(-3px) scale(1.06)}
.checker-disc.white{
 background:radial-gradient(circle at 32% 28%, #ffffff 0%, #f5ede0 45%, #cbbba0 85%, #968367 100%);
 border:2px solid #fff8e8;
 box-shadow:0 7px 0 #857256, 0 11px 15px rgba(0,0,0,0.7), inset 0 0 0 5px rgba(180,155,120,0.35);
}
.checker-disc.black{
 background:radial-gradient(circle at 32% 28%, #585e68 0%, #272a30 48%, #121417 88%, #07080a 100%);
 border:2px solid #737b87;
 box-shadow:0 7px 0 #090a0c, 0 11px 15px rgba(0,0,0,0.78), inset 0 0 0 5px rgba(255,255,255,0.14);
}
.checker-disc::before{content:"";position:absolute;inset:18%;border-radius:50%;border:2px solid rgba(255,255,255,0.24)}
.checker-king-crown{font-size:clamp(16px,3.2vw,24px);z-index:2;filter:drop-shadow(0 2px 3px rgba(0,0,0,0.75))}

.captured-tray{
 display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;
 background:rgba(16,25,21,0.92);border:1px solid rgba(82,115,99,0.42);border-radius:12px;
 padding:8px 13px;margin-top:8px;font-size:12px;color:var(--muted);
}

.modal-backdrop{
 position:fixed;inset:0;z-index:25000;
 background:rgba(0,0,0,0.84);backdrop-filter:blur(8px);
 display:flex;align-items:center;justify-content:center;padding:14px;overflow-y:auto;
}
.modal-card{
 width:min(780px, 100%);max-height:88vh;overflow-y:auto;
 background:linear-gradient(170deg,rgba(28,41,35,0.98),rgba(13,20,17,0.99));
 border:2px solid rgba(230,190,99,0.85);border-radius:22px;padding:20px;
 box-shadow:0 26px 70px #000;
}
.modal-top{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;border-bottom:1px solid rgba(90,126,108,0.38);padding-bottom:10px}
.modal-title{font-size:20px;font-weight:950;color:#ffe294}
.gold-cat-title{font-size:13px;font-weight:850;color:#ffe49e;text-align:left;margin:12px 0 8px}
.gold-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:10px}
.gold-item{
 background:linear-gradient(155deg,rgba(36,48,42,0.94),rgba(18,26,22,0.98));
 border:1px solid rgba(102,132,116,0.48);border-radius:15px;padding:12px;
 display:flex;flex-direction:column;justify-content:space-between;gap:8px;text-align:center;
 box-shadow:0 6px 18px rgba(0,0,0,0.35);
}
.gold-bar-preview{
 height:56px;border-radius:11px;
 background:linear-gradient(135deg,#fae392 0%,#dfb03c 38%,#fff3c4 52%,#b5821c 85%,#f5d06a 100%);
 border:1.5px solid #fff5cc;box-shadow:inset 0 2px 6px rgba(255,255,255,0.65),0 5px 14px rgba(0,0,0,0.55);
 display:flex;flex-direction:column;align-items:center;justify-content:center;
 color:#3a2300;font-weight:950;line-height:1.15;
}
.gold-bar-preview small{font-size:9px;letter-spacing:1px}
.gold-bar-preview span{font-size:13px}
.gold-weight-txt{font-size:14px;font-weight:900;color:#fff}
.gold-meta-txt{font-size:11px;color:var(--muted)}
.gold-price-txt{font-size:13px;font-weight:850;color:#ffe08c}
.gold-sell-est{font-size:11px;color:#8cf5be;font-weight:750}
.gold-buy-btn{min-height:36px;padding:7px 10px;font-size:12px;background:linear-gradient(135deg,#c49227,#825d11);border-color:#ffd97d}

.vault-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
.vault-card{
 background:rgba(16,25,21,0.95);border:1.5px solid rgba(110,140,124,0.5);border-radius:15px;padding:12px;
 display:flex;flex-direction:column;gap:8px;
}
.vault-actions{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.vault-dl-btn{background:linear-gradient(135deg,#257a50,#164f33);border:1px solid #6ee7ad;color:#fff;min-height:36px;padding:7px 8px;font-size:12px;border-radius:10px}
.vault-sell-btn{background:linear-gradient(135deg,#b5892d,#7c5a17);border:1px solid #ffd97d;color:#fff;min-height:36px;padding:7px 8px;font-size:12px;border-radius:10px}

.admin-box{background:rgba(14,22,19,0.92);border:1px solid rgba(78,108,94,0.45);border-radius:15px;padding:14px;margin-bottom:14px;text-align:left}
.admin-box h4{margin:0 0 10px 0;color:#fca5a5;font-size:15px}
.admin-inline-form{display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:end}
.admin-user-table{width:100%;border-collapse:collapse;font-size:12px;margin-top:8px}
.admin-user-table th,.admin-user-table td{padding:7px 8px;border-bottom:1px solid #26362f;text-align:left}
.admin-user-table th{color:var(--gold)}

.vault-bottom-bar{
 position:fixed;left:16px;bottom:18px;z-index:19999;
 background:linear-gradient(135deg,#4d360b,#291c05);
 border:2px solid #ffd97d;color:#ffeba8;
 border-radius:999px;padding:10px 17px;font-size:13px;font-weight:950;
 display:flex;align-items:center;gap:8px;
 box-shadow:0 12px 30px rgba(0,0,0,0.85), 0 0 16px rgba(230,190,99,0.25);cursor:pointer;
}
.vault-bottom-bar:hover{transform:translateY(-2px);filter:brightness(1.1)}

.chat-badge{
 background:#ef4444;color:#fff;font-size:11px;font-weight:900;
 min-width:20px;height:20px;border-radius:999px;padding:0 5px;
 display:inline-flex;align-items:center;justify-content:center;
 border:1.5px solid #fff;box-shadow:0 2px 8px #0008;
 animation:pulseBadge 1.4s infinite;
}
@keyframes pulseBadge{0%,100%{transform:scale(1)}50%{transform:scale(1.18)}}

.chat-header{
 background:linear-gradient(135deg,#243830,#14201b);
 padding:10px 13px;border-bottom:1px solid rgba(90,126,108,0.42);
 display:flex;justify-content:space-between;align-items:center;
}
.chat-header-title{font-weight:850;font-size:13px;color:#ffe294;display:flex;align-items:center;gap:7px}
.chat-online-dot{width:9px;height:9px;border-radius:50%;background:#4ade80;box-shadow:0 0 8px #4ade80}
.chat-close-btn{background:#2d3e37;border:1px solid #597367;color:#fff;min-height:28px;padding:3px 9px;border-radius:8px;font-size:11px}

.chat-messages{
 flex:1;overflow-y:auto;padding:10px;display:flex;flex-direction:column;gap:8px;
 background:radial-gradient(circle at top,#1a2924,#0e1613);
}
.chat-empty{margin:auto;text-align:center;color:#93a89e;font-size:12px;padding:12px}
.chat-msg{display:flex;flex-direction:column;max-width:85%}
.chat-msg.me{align-self:flex-end;align-items:flex-end}
.chat-msg.other{align-self:flex-start;align-items:flex-start}
.chat-sender{font-size:10px;color:#a3b8ae;margin-bottom:2px;padding:0 4px}
.chat-bubble{padding:7px 11px;border-radius:13px;font-size:13px;line-height:1.35;word-break:break-word;position:relative}
.chat-msg.me .chat-bubble{background:linear-gradient(135deg,#267850,#185236);border:1px solid rgba(110,231,173,0.45);color:#fff;border-bottom-right-radius:4px}
.chat-msg.other .chat-bubble{background:#24322c;border:1px solid #495e55;color:#f5f4ed;border-bottom-left-radius:4px}
.chat-img{max-width:190px;max-height:160px;border-radius:9px;display:block;margin-top:4px;cursor:zoom-in;border:1px solid rgba(255,255,255,0.22)}
.chat-time{font-size:9px;opacity:0.68;margin-top:2px;text-align:right}

.chat-quick-bar{display:flex;gap:5px;padding:5px 8px;background:#111916;border-top:1px solid #283831;overflow-x:auto}
.chat-quick-chip{background:#21302a;border:1px solid #435950;color:#e0ede7;border-radius:999px;padding:3px 8px;font-size:10px;min-height:24px;white-space:nowrap}
.chat-quick-chip:hover{background:#2e423a;border-color:var(--gold)}

.chat-input-area{padding:7px 8px;background:#182420;border-top:1px solid #32463d;display:flex;gap:5px;align-items:center}
.chat-img-btn{background:#253630;border:1px solid #526b60;color:#9cd8ff;min-height:34px;padding:0 9px;border-radius:9px;font-size:15px;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.chat-text-input{flex:1;background:#0c1311;border:1px solid #495e55;border-radius:9px;color:#fff;padding:6px 10px;font-size:13px;min-height:34px;outline:none}
.chat-text-input:focus{border-color:var(--gold)}
.chat-send-btn{background:linear-gradient(135deg,#b5892d,#7c5a17);border:1px solid #ffd97d;color:#fff;min-height:34px;padding:0 12px;border-radius:9px;font-size:12px;flex-shrink:0}

.img-lightbox{position:fixed;inset:0;z-index:30000;background:rgba(0,0,0,0.92);display:flex;align-items:center;justify-content:center;padding:20px;cursor:zoom-out}
.img-lightbox img{max-width:95vw;max-height:92vh;border-radius:12px;border:2px solid var(--gold)}

@media(max-width:780px){
 .controls{grid-template-columns:repeat(2,minmax(0,1fr))}
 .compact-right{width:100%;margin-left:0;justify-content:space-between}
 .admin-inline-form{grid-template-columns:1fr}
}
@media(max-width:650px){
 .stage{padding:5px;border-radius:16px}
 .board-frame{padding:8px;border-radius:16px}
 button,select{font-size:13px;padding:9px 8px}
 .top-table-actions{top:8px;right:8px;gap:5px}
 .cam-pill-btn, .fs-btn, .in-screen-chat-btn{padding:5px 9px;font-size:11px;min-height:30px}
 .aim-power-topleft{top:8px;left:8px;padding:5px 10px;font-size:11px}
 .aim-power-topleft b{font-size:14px}
 .stage.is-fullscreen{padding:38px 68px 38px 68px!important}
 .stage.is-fullscreen .aim-power-topleft{top:42px;left:74px}
 .fs-chalk-left{left:6px;padding:7px 7px;font-size:10px}
 .fs-turn-topleft{top:8px;left:10px;padding:5px 10px;font-size:11px}
 .fs-score-left, .fs-score-right{bottom:8px;padding:5px 10px;font-size:11px}
 .fs-score-left{left:10px}
 .fs-score-right{right:10px}
 .fs-score-left b, .fs-score-right b{font-size:14px}
 .vault-bottom-bar{left:10px;bottom:12px;padding:8px 13px;font-size:12px}
 .in-stage-chat-box{
  right:8px;bottom:8px;
  width:min(225px, calc(100% - 16px));
  max-height:min(178px, calc(100% - 76px));
 }
}
</style>
</head>
<body>
<header>
 <div>
  <div class="brand">NEXORA</div>
  <div class="sub">SNOOKER • CHESS • CHECKERS • REAL-TIME ONLINE</div>
 </div>
 <div class="header-right">
  <div id="headerBalanceInfo" class="balance-pill hidden">
   💰 ยอดเงิน: <b id="topBalanceVal">0.00</b> บาท
  </div>
  <div id="headerRoomInfo" class="hidden">
   <span class="room-pill" id="topRoomCode">ห้อง: ---</span>
  </div>
  <div id="headerUserInfo" class="user-pill hidden">
   <span>🎱 <b id="topUserDisplay">ผู้เล่น</b></span>
   <span id="headerProBadge" class="pro-badge hidden">⚡ PRO</span>
   <span id="headerAdminBadge" class="admin-badge hidden">🛡️ ADMIN</span>
   <button id="btnLogout" class="logout-mini-btn" title="ออกจากระบบ">ออกจากระบบ</button>
  </div>
 </div>
</header>

<main>
 <div id="authScreen" class="lobby-box">
  <div class="lobby-title">ยินดีต้อนรับสู่ NEXORA Lounge</div>
  <div class="lobby-desc">เข้าสู่ระบบหรือสมัครสมาชิกเพื่อสร้างห้องเล่นสนุกเกอร์ หมากรุก หมากฮอส แลกคะแนนเป็นเงิน และซื้อทอง</div>

  <div class="auth-tabs">
   <button type="button" class="auth-tab active" id="tabLogin">เข้าสู่ระบบ</button>
   <button type="button" class="auth-tab" id="tabRegister">สมัครสมาชิก</button>
  </div>

  <form id="loginForm" class="lobby-section" style="margin-bottom:0">
   <div class="auth-field">
    <label for="loginUsername">ชื่อผู้ใช้ (Username)</label>
    <input id="loginUsername" class="auth-input" maxlength="24" placeholder="กรอกชื่อผู้ใช้" autocomplete="username" required>
   </div>
   <div class="auth-field">
    <label for="loginPassword">รหัสผ่าน (Password)</label>
    <input id="loginPassword" type="password" class="auth-input" maxlength="64" placeholder="กรอกรหัสผ่าน" autocomplete="current-password" required>
   </div>
   <button type="submit" class="primary" style="width:100%;font-size:15px;margin-top:4px">เข้าสู่ระบบ</button>
  </form>

  <form id="registerForm" class="lobby-section hidden" style="margin-bottom:0">
   <div class="auth-field">
    <label for="regDisplayName">ชื่อที่แสดงในเกม (Display Name)</label>
    <input id="regDisplayName" class="auth-input" maxlength="24" placeholder="เช่น เซียนสนุ๊ก01" required>
   </div>
   <div class="auth-field">
    <label for="regUsername">ชื่อผู้ใช้สำหรับล็อกอิน (Username)</label>
    <input id="regUsername" class="auth-input" maxlength="24" placeholder="ภาษาอังกฤษหรือตัวเลข 3-20 ตัว" autocomplete="username" required>
   </div>
   <div class="auth-field">
    <label for="regPassword">รหัสผ่าน (อย่างน้อย 4 ตัวอักษร)</label>
    <input id="regPassword" type="password" class="auth-input" maxlength="64" placeholder="ตั้งรหัสผ่าน" autocomplete="new-password" required>
   </div>
   <div class="auth-field">
    <label for="regPasswordConfirm">ยืนยันรหัสผ่าน</label>
    <input id="regPasswordConfirm" type="password" class="auth-input" maxlength="64" placeholder="กรอกรหัสผ่านอีกครั้ง" autocomplete="new-password" required>
   </div>
   <button type="submit" class="ai-btn" style="width:100%;font-size:15px;margin-top:4px">สมัครสมาชิกและเข้าเล่นทันที</button>
  </form>

  <div id="authMessage" class="auth-msg err"></div>
 </div>

 <div id="lobbyScreen" class="lobby-box hidden">
  <div class="lobby-title">เลือกเกม & เข้าสู่สนามออนไลน์</div>
  <div class="lobby-desc">สวัสดีคุณ <b id="lobbyWelcomeName" style="color:var(--gold)">ผู้เล่น</b> <span id="lobbyProStatusTxt"></span> • เรทคะแนน: <b>2 คะแนน = 10,000 บาท</b></div>

  <button id="btnOpenAdminPanel" class="admin-panel-btn hidden">🛡️ แผงควบคุม ADMIN (เสกเงิน / โอนเงิน / จัดการบัญชีโปร)</button>

  <div class="live-ticker-box">
   <div class="live-ticker-row">
    <span class="ticker-badge">📅 ราคาทองเปลี่ยนทุกๆ 1 วัน (สตาร์ท 50,000 • สูงสุดไม่เกิน 1,000,000 บาท/บาท)</span>
   </div>
   <div class="live-ticker-row" style="margin-top:6px">
    <span>ราคาซื้อทอง (1 บาท): <b id="lobbyGoldBuy" style="color:#ffd97d">50,000.00</b> บาท</span>
    <span>ราคารับขายคืน (1 บาท): <b id="lobbyGoldSell" style="color:#8cf5be">50,000.00</b> บาท</span>
   </div>
  </div>

  <div style="margin-bottom:14px">
   <button class="gold-shop-btn" id="btnOpenGoldShop">🪙 ซื้อทอง (0.03g - 1g และ 1 บาท - 10 บาท)</button>
  </div>
  
  <div class="lobby-section">
   <div style="font-weight:700;margin-bottom:8px;color:#e8efe9">1. สร้างห้องใหม่ (กติกามาตรฐานสากลทั้ง 3 เกม)</div>
   <div class="game-type-grid" id="gameTypeGrid">
    <div class="game-type-card selected" data-gtype="snooker">
     <span class="game-type-icon">🎱</span>
     <div class="game-type-name">สนุกเกอร์</div>
     <div class="game-type-sub">แดง1 เหลือง2 เขียว3 น้ำตาล4 น้ำเงิน5 ชมพู6 ดำ7</div>
    </div>
    <div class="game-type-card" data-gtype="chess">
     <span class="game-type-icon">♟️</span>
     <div class="game-type-name">หมากรุกสากล</div>
     <div class="game-type-sub">เดินมาตรฐาน • รุกฆาต/กินคิง</div>
    </div>
    <div class="game-type-card" data-gtype="checkers">
     <span class="game-type-icon">🔴</span>
     <div class="game-type-name">หมากฮอส</div>
     <div class="game-type-sub">บังคับกิน • กินต่อ • เข้าฮอส</div>
    </div>
   </div>

   <div class="row" id="snookerRuleRow" style="justify-content:center;margin-bottom:10px">
    <label>กติกาสนุ๊ก:</label>
    <select id="lobbyRule">
     <option value="15">15 ลูกแดง (มาตรฐานสากล)</option>
     <option value="6" selected>6 ลูกแดง (จบไว)</option>
     <option value="practice">ฝึกซ้อม</option>
    </select>
   </div>
   <button class="primary" id="btnCreateRoom" style="width:100%">+ สร้างห้องเกมใหม่</button>
  </div>

  <div class="lobby-section" style="margin-bottom:0">
   <div style="font-weight:700;margin-bottom:8px;color:#e8efe9">2. เข้าร่วมห้องเพื่อน (ใส่รหัส 3 ตัว)</div>
   <div style="display:flex;gap:8px;justify-content:center;align-items:center">
    <input id="inputRoomCode" class="code-input" maxlength="3" placeholder="รหัส" autocomplete="off">
    <button class="primary" id="btnJoinRoom">เข้าห้อง</button>
   </div>
   <div id="lobbyError" style="color:#ff7b7b;font-size:13px;margin-top:8px;min-height:18px"></div>
  </div>
 </div>

 <div id="waitScreen" class="lobby-box hidden">
  <div class="status-badge" id="waitStatus">กำลังรอผู้เล่นคนที่ 2...</div>
  <div class="lobby-title" id="waitGameTitle">รหัสห้องของคุณ</div>
  <div class="code-display" id="displayRoomCode">---</div>
  <div class="lobby-desc" id="waitDesc">ส่งรหัส 3 ตัวนี้ให้เพื่อนกรอกในหน้าแรก เพื่อเข้ามาดวลกันแบบเรียลไทม์และแชทคุยได้ทันที</div>
  
  <div class="lobby-section">
   <div style="font-size:13px;color:var(--muted);margin-bottom:8px">ไม่อยากรอเพื่อน? สามารถเริ่มแข่งกับ AI ได้ทันที</div>
   <div class="row" style="justify-content:center;margin-bottom:10px">
    <label>ระดับ AI:</label>
    <select id="waitAiDiff">
     <option value="easy">ง่าย</option>
     <option value="medium" selected>ปานกลาง</option>
     <option value="hard">ยาก (แม่นยำ)</option>
    </select>
   </div>
   <button class="ai-btn" id="btnPlayAI" style="width:100%;font-size:16px">🤖 เล่นกับ AI เลย (ไม่ต้องรอ)</button>
  </div>
  
  <div class="btn-group">
   <button class="primary hidden" id="btnStartFriend" style="width:100%;font-size:16px">▶ เริ่มเกมกับเพื่อนเลย!</button>
   <button class="danger" id="btnLeaveWait" style="width:100%">ออกจากห้อง</button>
  </div>
 </div>

 <div id="gameScreen" class="hidden">
  <div class="scoreboard">
   <div class="score" id="cardP1"><small id="p1name">ผู้เล่น 1 (คุณ)</small><strong id="score1">0</strong><small>คะแนน</small></div>
   <div class="turn" id="turn">ตาผู้เล่น 1</div>
   <div class="score" id="cardP2"><small id="p2name">ผู้เล่น 2</small><strong id="score2">0</strong><small>คะแนน</small></div>
  </div>

  <div class="stage" id="tableStage">
   <div class="aim-power-topleft hidden" id="aimPowerHud">
    🎯 แรงแทง: <b id="aimPowerHudVal">55%</b>
   </div>
   <div class="fs-turn-topleft" id="fsTurn">ตาของคุณ!</div>
   <button class="fs-chalk-left" id="fsBtnChalk" title="ฝนหัวไม้คิว">
    <span>🟦 ฝนหัว</span>
    <span class="fs-chalk-pct" id="fsChalkPct">100%</span>
   </button>
   <div class="fs-score-left" id="fsCardP1">
    <span id="fsP1Label">ผู้เล่น 1</span>: <b id="fsScore1">0</b>
   </div>
   <div class="fs-score-right" id="fsCardP2">
    <span id="fsP2Label">ผู้เล่น 2</span>: <b id="fsScore2">0</b>
   </div>

   <div class="top-table-actions">
    <button class="in-screen-chat-btn" id="btnChatInSnooker" title="เปิด/ย่อแชทในหน้าจอเกม">
     💬 แชท <span id="badgeChatSnooker" class="chat-badge hidden">0</span>
    </button>
    <button class="cam-pill-btn cue-active" id="btnToggleCam" title="สลับมุมมองโต๊ะ">🎱 มุมมอง: ขอบโต๊ะ 3D</button>
    <button class="fs-btn" id="btnFullscreen" title="ขยายโต๊ะเต็มหน้าจอ">⛶ ขยายเต็มจอ</button>
   </div>
   <canvas id="table" width="1200" height="700"></canvas>
  </div>

  <div class="compact-dock" id="compactDock">
   <div class="compact-left">
    <button class="blue-chalk-btn" id="btnChalk">🟦 ฝนหัวไม้คิว</button>
    <div class="chalk-meter-wrap" title="ความพร้อมของหัวคิวหลังฝนชอล์ก (ไม่ฝนหัวคิวจะไม่แม่น)">
     <span style="font-size:12px;color:#8fd3ff;font-weight:700">หัวคิว</span>
     <div class="chalk-bar-bg"><div class="chalk-bar-fill" id="chalkBar"></div></div>
     <span id="chalkPct" style="font-size:12px;font-weight:800;color:#bce6ff">100%</span>
    </div>
   </div>

   <div class="compact-right">
    <div class="pull-power-pad" id="pullPowerPad" title="ลากไปข้างหน้า (ขึ้นบน) เพื่อเพิ่มแรง / ลากถอยหลัง (ลงล่าง) เพื่อลดแรง">
     <span style="font-size:12px;color:#f3dfa9;font-weight:800">↕ ลากขึ้นเพิ่มแรง / ลงลดแรง:</span>
     <b id="pullPowerVal" style="color:#ffd56b;font-size:15px;min-width:42px;text-align:right">55%</b>
    </div>
    <label for="power" style="font-size:12px;color:var(--muted)">แรงแทง</label>
    <input id="power" type="range" min="10" max="100" value="55">
    <label style="font-size:12px;color:var(--muted)"><input id="guide" type="checkbox" checked> เส้นช่วยเล็ง</label>
   </div>
  </div>

  <div class="controls">
   <button id="btnProSnooker" class="pro-auto-toggle-btn hidden">⚡ โปรแทงลงอัตโนมัติ: ปิด</button>
   <button class="stop-cashout-btn" id="btnStopCashoutSnooker">⏹ หยุดเกม (รับตังค์เลย)</button>
   <button class="primary" id="rack">จัดลูกใหม่</button>
   <button id="replay">ดูรีเพลย์ล่าสุด</button>
   <button id="sound">เสียง: เปิด</button>
   <button class="danger" id="leaveGame">ออกจากห้อง (เสียแต้มฟรี)</button>
  </div>

  <div class="panel">
   <div id="message">ยิงเสร็จแล้วลากเลื่อนดูรอบโต๊ะ 360° ได้ทุกจุดบนหน้าจอ • ตอนยิงลูกจะพุ่งตรงตามเส้นช่วยเล็ง</div>
   <div class="rule-hint">แต้มมาตรฐานสากล: แดง 1 • เหลือง 2 • เขียว 3 • น้ำตาล 4 • น้ำเงิน 5 • ชมพู 6 • ดำ 7 • กด "หยุดเกม" เพื่อสรุปคะแนนและรับเงิน (2 แต้ม = 10,000 บาท) • หากกดออกจากห้อง/เว็บ คะแนนที่ยังไม่สรุปจะหายฟรี!</div>
   <div class="stats">
    <div class="stat">จำนวนครั้งที่แทง<b id="shots">0</b></div>
    <div class="stat">ลูกลงหลุม<b id="pots">0</b></div>
    <div class="stat">ฟาวล์<b id="fouls">0</b></div>
   </div>
  </div>
 </div>

 <div id="boardGameScreen" class="hidden">
  <div class="board-lounge-wrap" id="boardStageWrap">
   <div class="scoreboard">
    <div class="score" id="boardCardP1">
     <small id="boardP1Name">ผู้เล่น 1 (ฝ่ายขาว)</small>
     <strong id="boardScore1">0</strong>
     <small id="boardSub1">หมากที่กินได้</small>
    </div>
    <div class="turn" id="boardTurn">ตาฝ่ายขาว</div>
    <div class="score" id="boardCardP2">
     <small id="boardP2Name">ผู้เล่น 2 (ฝ่ายดำ)</small>
     <strong id="boardScore2">0</strong>
     <small id="boardSub2">หมากที่กินได้</small>
    </div>
   </div>

   <div class="board-frame">
    <div class="board-top-bar">
     <span class="board-game-badge" id="boardGameBadge">♟️ หมากรุกสากล</span>
     <div class="board-top-actions">
      <button class="in-screen-chat-btn" id="btnChatInBoard" title="เปิด/ย่อแชทในหน้าจอเกม">
       💬 แชท <span id="badgeChatBoard" class="chat-badge hidden">0</span>
      </button>
      <button class="fs-btn" id="btnBoardFullscreen" title="ขยายเต็มจอ">⛶ ขยายเต็มจอ</button>
     </div>
    </div>
    <div class="board-inner-bevel">
     <div id="boardGrid" class="board-grid"></div>
    </div>
   </div>

   <div class="captured-tray">
    <div>ฝ่ายขาวกิน: <span id="capByWhite" style="color:#fff;font-weight:700">-</span></div>
    <div>ฝ่ายดำกิน: <span id="capByBlack" style="color:#fff;font-weight:700">-</span></div>
   </div>

   <div class="controls">
    <button id="btnProBoard" class="pro-auto-toggle-btn hidden">⚡ โปรช่วยเดินชนะ: ปิด</button>
    <button class="stop-cashout-btn" id="btnStopCashoutBoard">⏹ หยุดเกม (รับตังค์เลย)</button>
    <button class="primary" id="btnBoardReset">เริ่มกระดานใหม่</button>
    <button id="btnBoardFlip">🔄 กลับด้านกระดาน</button>
    <button id="btnBoardSound">เสียง: เปิด</button>
    <button class="danger" id="btnBoardLeave">ออกจากห้อง (เสียแต้มฟรี)</button>
   </div>

   <div class="panel">
    <div id="boardMessage">คลิกเลือกตัวหมากของคุณเพื่อดูช่องที่เดินได้</div>
    <div class="rule-hint" id="boardRuleHint">กติกามาตรฐานสากล: เดินสลับตา • กด "หยุดเกม" เพื่อรับเงินจากคะแนนที่ทำได้ • หากกดออกจากห้อง คะแนนรอบนี้จะหายฟรี!</div>
   </div>
  </div>
 </div>
</main>

<div id="adminModal" class="modal-backdrop hidden">
 <div class="modal-card">
  <div class="modal-top">
   <div class="modal-title">🛡️ ระบบผู้ดูแลระบบ (ADMIN CONTROL CENTER)</div>
   <button id="btnCloseAdmin" class="chat-close-btn">✕ ปิด</button>
  </div>

  <div id="adminStatusMsg" style="font-size:13px;font-weight:800;min-height:20px;margin-bottom:10px;color:#7ef2b2"></div>

  <div class="admin-box">
   <h4>💰 เสกเงินให้ผู้ใช้ / โอนเงินให้ผู้ใช้ (ระบุชื่อผู้ใช้ + จำนวนเงิน + ตกลง)</h4>
   <div class="admin-inline-form">
    <div class="auth-field" style="margin-bottom:0">
     <label for="adminMoneyUser">ชื่อผู้ใช้ (Username)</label>
     <input id="adminMoneyUser" class="auth-input" placeholder="เช่น player01">
    </div>
    <div class="auth-field" style="margin-bottom:0">
     <label for="adminMoneyAmount">จำนวนเงิน (บาท)</label>
     <input id="adminMoneyAmount" type="number" step="0.01" class="auth-input" placeholder="เช่น 50000">
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
     <button id="btnAdminSpawnMoney" class="ai-btn">✨ เสกเงิน (ตกลง)</button>
     <button id="btnAdminTransferMoney" class="primary">💸 โอนเงินให้ (ตกลง)</button>
    </div>
   </div>
  </div>

  <div class="admin-box">
   <h4>⚡ จัดการบัญชีโปร (เล่นอัตโนมัติทุกเกม / แทงลงทุกรูป / ช่วยเดินชนะ)</h4>
   <div class="admin-inline-form">
    <div class="auth-field" style="margin-bottom:0">
     <label for="adminProUser">ชื่อผู้ใช้ (Username)</label>
     <input id="adminProUser" class="auth-input" placeholder="เช่น player01">
    </div>
    <div class="auth-field" style="margin-bottom:0">
     <label for="adminProPass">รหัสผ่าน (ถ้าต้องการสร้างบัญชีโปรใหม่)</label>
     <input id="adminProPass" type="text" class="auth-input" placeholder="เว้นว่างหากปรับบัญชีที่มีอยู่">
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
     <button id="btnAdminGrantPro" class="pro-auto-toggle-btn">⚡ เปิด/สร้างบัญชีโปร (ตกลง)</button>
     <button id="btnAdminRevokePro" class="danger">ถอดโปร</button>
    </div>
   </div>
  </div>

  <div class="admin-box" style="margin-bottom:0">
   <h4>📋 รายชื่อสมาชิกในระบบ</h4>
   <div style="overflow-x:auto">
    <table class="admin-user-table">
     <thead>
      <tr>
       <th>ชื่อผู้ใช้</th>
       <th>ชื่อในเกม</th>
       <th>ยอดเงิน</th>
       <th>สถานะโปร</th>
       <th>จัดการด่วน</th>
      </tr>
     </thead>
     <tbody id="adminUsersTbody"></tbody>
    </table>
   </div>
  </div>
 </div>
</div>

<div id="goldShopModal" class="modal-backdrop hidden">
 <div class="modal-card">
  <div class="modal-top">
   <div class="modal-title">🪙 ร้านค้าทองคำ NEXORA (จำลองในเว็บไซต์)</div>
   <button id="btnCloseGoldShop" class="chat-close-btn">✕ ปิด</button>
  </div>
  <div class="live-ticker-box" style="margin-bottom:10px">
   <div class="live-ticker-row">
    <span>ยอดเงินของคุณ: <b id="shopBalanceTxt" style="color:var(--gold);font-size:15px">0.00 บาท</b></span>
    <span class="ticker-badge">เปลี่ยนราคาทุกๆ 1 วัน • สูงสุดไม่เกิน 1,000,000 บาท/บาท</span>
   </div>
   <div class="live-ticker-row" style="margin-top:6px">
    <span>เรทซื้อทอง (1 บาท): <b id="shopBahtBuy" style="color:#ffd97d">50,000.00</b> บาท</span>
    <span>เรทขายคืน (1 บาท): <b id="shopBahtSell" style="color:#8cf5be">50,000.00</b> บาท</span>
   </div>
  </div>
  <div id="goldShopMsg" style="font-size:13px;font-weight:700;min-height:20px;margin-bottom:6px;color:#7ef2b2"></div>

  <div class="gold-cat-title">⚖️ หมวดน้ำหนักกรัม (0.03 กรัม – 1 กรัม)</div>
  <div id="goldGramGrid" class="gold-grid"></div>

  <div class="gold-cat-title">👑 หมวดน้ำหนักบาททองคำ (1 บาท – 10 บาท)</div>
  <div id="goldBahtGrid" class="gold-grid"></div>
 </div>
</div>

<div id="goldVaultModal" class="modal-backdrop hidden">
 <div class="modal-card">
  <div class="modal-top">
   <div class="modal-title">🏦 คลังทองคำของคุณ (ดาวน์โหลดรูปทอง หรือ ขายคืนเป็นเงิน)</div>
   <button id="btnCloseGoldVault" class="chat-close-btn">✕ ปิด</button>
  </div>
  <div class="live-ticker-box" style="margin-bottom:12px">
   <div class="live-ticker-row">
    <span>ยอดเงินปัจจุบัน: <b id="vaultBalanceTxt" style="color:var(--gold);font-size:15px">0.00 บาท</b></span>
    <span>เรทขายคืนปัจจุบัน (1 บาท): <b id="vaultBahtSell" style="color:#8cf5be">50,000.00</b> บาท</span>
   </div>
  </div>
  <div id="goldVaultMsg" style="font-size:13px;font-weight:700;min-height:20px;margin-bottom:8px;color:#7ef2b2"></div>
  <div id="goldVaultList" class="vault-list">
   <div style="color:var(--muted);font-size:13px">ยังไม่มีทองในคลัง กดปุ่ม "ซื้อทอง" เพื่อสะสมทองได้เลย</div>
  </div>
 </div>
</div>

<button id="vaultBottomBar" class="vault-bottom-bar hidden" title="เปิดดูคลังทอง ดาวน์โหลดรูปทอง หรือขายเป็นเงิน">
 <span>🏦 คลังทอง</span>
 <span id="vaultCountBadge" class="chat-badge">0</span>
</button>

<div id="centerChatPopup" class="center-chat-popup hidden">
 <div class="center-popup-sender">
  <span id="centerPopupSender">💬 เพื่อนส่งข้อความมา!</span>
  <button id="btnCloseCenterPopup" class="chat-close-btn">✕ ปิด</button>
 </div>
 <div id="centerPopupBody" class="center-popup-msg"></div>
 <div class="center-popup-reply-row">
  <input id="centerPopupReplyInput" class="center-popup-input" maxlength="300" placeholder="พิมพ์ตอบกลับทันที..." autocomplete="off">
  <button id="centerPopupReplyBtn" class="chat-send-btn">ตอบกลับ</button>
 </div>
</div>

<div id="chatDrawer" class="in-stage-chat-box hidden">
 <div class="chat-header">
  <div class="chat-header-title">
   <span class="chat-online-dot"></span>
   <span id="chatRoomTitle">แชทห้องเกม</span>
  </div>
  <button id="chatCloseBtn" class="chat-close-btn">✕ ย่อ</button>
 </div>
 <div id="chatMessages" class="chat-messages">
  <div class="chat-empty">ส่งข้อความหรือรูปภาพคุยกับเพื่อนได้ทันที</div>
 </div>
 <div class="chat-quick-bar">
  <button class="chat-quick-chip" data-q="สวยมาก! 👏">สวยมาก! 👏</button>
  <button class="chat-quick-chip" data-q="ตาคุณแล้ว ♟️">ตาคุณแล้ว ♟️</button>
  <button class="chat-quick-chip" data-q="พร้อมยัง? 🔥">พร้อมยัง? 🔥</button>
  <button class="chat-quick-chip" data-q="เกมตึงมาก! 😱">เกมตึงมาก! 😱</button>
 </div>
 <div class="chat-input-area">
  <input type="file" id="chatImageInput" accept="image/*" class="hidden">
  <button id="chatPickImgBtn" class="chat-img-btn" title="ส่งรูปภาพ">🖼️</button>
  <input id="chatTextInput" class="chat-text-input" maxlength="300" placeholder="พิมพ์ข้อความ..." autocomplete="off">
  <button id="chatSendBtn" class="chat-send-btn">ส่ง</button>
 </div>
</div>

<div id="imgLightbox" class="img-lightbox hidden">
 <img id="imgLightboxSrc" src="" alt="รูปภาพในแชท">
</div>

<script>
(()=>{
"use strict";
const canvas = document.getElementById('table'), ctx = canvas.getContext('2d');
const W = 1200, H = 700, table = {x:95, y:65, w:1010, h:570}, R = 11;

/* Felt surface friction: realistic snooker baize so balls travel a controlled distance and settle cleanly */
const roll = 68.0;
const pockets = [[95,65],[600,65],[1105,65],[95,635],[600,635],[1105,635]];
const POCKET_CAPTURE_RADIUS = 33.5;
const values = {red:1, yellow:2, green:3, brown:4, blue:5, pink:6, black:7};
const colors = {white:'#f5f2df', red:'#d72d32', yellow:'#f5d33d', green:'#16854c', brown:'#8a522f', blue:'#347bd0', pink:'#ed9ab5', black:'#17191b'};

/* Auth, Admin & Pro State */
let authToken = localStorage.getItem('nexora_token') || '';
let currentUser = null;
let isProAccount = false;
let isAdminAccount = false;
let proAutoEnabled = false;
let proAutoTimer = null;
let userBalance = 0;
let vaultItems = [];
let matchSettled = false;

/* Daily Gold Market State */
const GRAMS_PER_BAHT = 15.244;
let goldMarket = {
 baht_buy: 50000.0,
 baht_sell: 50000.0,
 max_baht_price: 1000000.0
};

let selectedLobbyGameType = 'snooker';
let roomGameType = 'snooker';
let roomCode = null;
let myRole = 0;
let playerId = 'p_' + Math.random().toString(36).slice(2, 10);
let playerNames = ['ผู้เล่น 1', 'ผู้เล่น 2'];
let gameMode = 'online';
let aiDifficulty = 'medium';
let rule = '6';
let pollTimer = null;
let isSyncing = false;
let lastShotSeq = 0;
let stateVersion = 0;
let isExpanded = false;
let isBoardExpanded = false;
let viewMode = 'cue3d';

/* Board Game State (Chess & Checkers) */
let boardState = [];
let boardTurn = 0;
let boardSelected = null;
let boardValidMoves = [];
let boardLastMove = null;
let boardCaptured = [[], []];
let boardWinner = null;
let boardFlip = false;
let boardMustContinue = null;

/* Chat State */
let chatOpen = false;
let lastChatId = 0;
let unreadChatCount = 0;
let centerPopupTimer = null;
let renderedChatIds = new Set();

/* Snooker 360° Table Orbit & Camera State */
let stancePhase = 'rail_spectate';
let stanceProgress = 0;
let railOrbitAngle = Math.PI / 2;
let railHeight = 520;
let railRadiusX = 1180;
let railRadiusY = 920;
let camPos = {x: table.x + table.w * 0.5, y: table.y + table.h + 920, z: 520};
let camYaw = -Math.PI / 2;
let camPitch = 0.44;
let shotStartCam = null;

/* Global full-screen 360° orbit drag after shot so dragging anywhere on screen orbits freely */
let globalOrbitDrag = null;

let chalkLevel = 100;
let chalkAnim = 0;
let miscueShake = 0;
let isActivelyTouchingShot = false;

let balls = [], scores = [0, 0], player = 0;
let moving = false, drag = null, power = 55, guide = true, sound = true;
let aimAngle = 0;
let aim = {x: 400, y: 350};
let remoteAim = null;
let onRed = true, targetColor = 'red', firstHit = null, potted = [], lastReplay = [], replayTimer = null;
let stats = {shots:0, pots:0, fouls:0};
let audioCtx = null, noiseBuffer = null, aiTimeout = null, shotFrames = [];

const $ = id => document.getElementById(id);
function say(s){ $('message').textContent = s; }
function sayBoard(s){ $('boardMessage').textContent = s; }
function isMyTurnNow(){
 return (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
}
function isMyBoardTurn(){
 if(boardWinner !== null) return false;
 return (gameMode === 'ai' && boardTurn === 0) || (gameMode === 'online' && boardTurn === myRole);
}

function canOrbitTable360Now(){
 return !moving && !isMyTurnNow() && !$('gameScreen').classList.contains('hidden');
}

function fmtMoney(num){
 return Number(num || 0).toLocaleString('th-TH', {minimumFractionDigits: 2, maximumFractionDigits: 2});
}

function updateBalanceUI(bal){
 userBalance = Number(bal || 0);
 $('topBalanceVal').textContent = fmtMoney(userBalance);
 $('shopBalanceTxt').textContent = fmtMoney(userBalance) + ' บาท';
 $('vaultBalanceTxt').textContent = fmtMoney(userBalance) + ' บาท';
}

function syncAimPowerHud(){
 const showHud = isMyTurnNow() && !moving && (isActivelyTouchingShot || (drag && drag.mode !== 'orbit360') || !!pullDragState);
 $('aimPowerHud').classList.toggle('hidden', !showHud);
 $('aimPowerHudVal').textContent = power + '%';
}

function getMyCurrentMatchPoints(){
 if(roomGameType === 'chess' || roomGameType === 'checkers'){
  return Number((boardCaptured[myRole] || []).length) * 2;
 }
 return Number(scores[myRole] || 0);
}

async function handleStopGameCashout(){
 ensureAudio();
 if(!roomCode || matchSettled) return;

 const myPts = getMyCurrentMatchPoints();
 const moneyToEarn = Math.round((myPts / 2.0) * 10000.0 * 100) / 100;

 if(!confirm('ยืนยัน "หยุดเกม" เพื่อสรุปคะแนนและรับเงินทันที?\nคะแนนของคุณ: ' + myPts + ' แต้ม (เรท 2 แต้ม = 10,000 บาท)\nเงินที่จะได้รับเข้ากระเป๋า: ' + fmtMoney(moneyToEarn) + ' บาท')){
  return;
 }

 matchSettled = true;
 moving = false;
 clearTimeout(aiTimeout);
 clearTimeout(proAutoTimer);

 if(currentUser && myPts > 0){
  try {
   const res = await api('/api/claim_points', {
    token: authToken,
    points: myPts,
    roomCode
   });
   if(res.ok){
    updateBalanceUI(res.balance);
   }
  } catch(e){}
 }

 const doneMsg = '⏹ หยุดเกมและสรุปผลแล้ว! คุณได้ ' + myPts + ' แต้ม -> รับเงิน ' + fmtMoney(moneyToEarn) + ' บาท เข้าบัญชีเรียบร้อย';
 if(roomGameType === 'chess' || roomGameType === 'checkers'){
  boardWinner = myRole;
  sayBoard(doneMsg);
  renderBoardUI();
 } else {
  say(doneMsg);
  updateUI();
  pushStateToServer({message: doneMsg});
 }
}

$('btnStopCashoutSnooker').onclick = handleStopGameCashout;
$('btnStopCashoutBoard').onclick = handleStopGameCashout;

function updateProButtonsUI(){
 $('btnProSnooker').classList.toggle('hidden', !isProAccount);
 $('btnProBoard').classList.toggle('hidden', !isProAccount);

 const labelSnooker = proAutoEnabled ? '⚡ โปรแทงลงอัตโนมัติ: เปิด' : '⚡ โปรแทงลงอัตโนมัติ: ปิด';
 const labelBoard = roomGameType === 'chess'
  ? (proAutoEnabled ? '⚡ โปรหมากรุกชนะอัตโนมัติ: เปิด' : '⚡ โปรหมากรุกชนะอัตโนมัติ: ปิด')
  : (proAutoEnabled ? '⚡ โปรหมากฮอสชนะอัตโนมัติ: เปิด' : '⚡ โปรหมากฮอสชนะอัตโนมัติ: ปิด');

 $('btnProSnooker').textContent = labelSnooker;
 $('btnProSnooker').classList.toggle('active-pro', proAutoEnabled);
 $('btnProBoard').textContent = labelBoard;
 $('btnProBoard').classList.toggle('active-pro', proAutoEnabled);
}

function toggleProAuto(){
 if(!isProAccount) return;
 ensureAudio();
 proAutoEnabled = !proAutoEnabled;
 updateProButtonsUI();
 if(proAutoEnabled){
  playChalkSFX();
  say('⚡ เปิดระบบโปรอัตโนมัติแล้ว • เล็งลงทุกรูปและแทงให้อัตโนมัติ');
  sayBoard('⚡ เปิดระบบโปรช่วยเดินชนะอัตโนมัติแล้ว • คำนวณตาเดินกินและรุกชนะให้ทันที');
  scheduleProAutoTick(250);
 } else {
  clearTimeout(proAutoTimer);
  say('ปิดระบบโปรอัตโนมัติแล้ว');
  sayBoard('ปิดระบบโปรอัตโนมัติแล้ว');
 }
}

$('btnProSnooker').onclick = toggleProAuto;
$('btnProBoard').onclick = toggleProAuto;

function findBestSnookerShot(){
 const c = cue();
 if(!c) return null;
 let targets = balls.filter(b => b.active && b.color !== 'white');
 if(!targets.length) return null;

 let bestScore = -1e9;
 let bestShot = null;

 for(const t of targets){
  for(const [px, py] of pockets){
   const toPocketX = px - t.x;
   const toPocketY = py - t.y;
   const distP = Math.hypot(toPocketX, toPocketY) || 1;
   const ghostX = t.x - (toPocketX / distP) * (R * 1.92);
   const ghostY = t.y - (toPocketY / distP) * (R * 1.92);
   const shotX = ghostX - c.x;
   const shotY = ghostY - c.y;
   const distC = Math.hypot(shotX, shotY) || 1;

   const uShotX = shotX / distC;
   const uShotY = shotY / distC;
   const uPotX = toPocketX / distP;
   const uPotY = toPocketY / distP;

   const cutAlignment = (uShotX * uPotX) + (uShotY * uPotY);
   if(cutAlignment < 0.15) continue;

   let blocked = false;
   for(const other of balls){
    if(!other.active || other.color === 'white' || other === t) continue;
    const proj = (other.x - c.x) * uShotX + (other.y - c.y) * uShotY;
    if(proj > 0 && proj < distC){
     const perp = Math.abs((other.x - c.x) * (-uShotY) + (other.y - c.y) * uShotX);
     if(perp < R * 2.05){
      blocked = true;
      break;
     }
    }
   }
   if(blocked) continue;

   const scoreVal = cutAlignment * 250 - distP * 0.12 - distC * 0.08 + (values[t.color] || 1) * 18;
   if(scoreVal > bestScore){
    bestScore = scoreVal;
    const calcPwr = Math.max(42, Math.min(88, Math.round(40 + (distC + distP) * 0.045)));
    bestShot = {dx: shotX, dy: shotY, power: calcPwr};
   }
  }
 }

 if(!bestShot){
  const t = targets[0];
  const dx = t.x - c.x;
  const dy = t.y - c.y;
  const dist = Math.hypot(dx, dy) || 1;
  bestShot = {
   dx,
   dy,
   power: Math.max(44, Math.min(84, Math.round(42 + dist * 0.05)))
  };
 }
 return bestShot;
}

function findBestProBoardMove(){
 const side = boardTurn === 0 ? 'w' : 'b';
 const oppSide = side === 'w' ? 'b' : 'w';
 const candidates = [];

 const mustCap = !!boardMustContinue || (roomGameType === 'checkers' && sideHasAnyCheckersCapture(boardState, side));

 for(let r = 0; r < 8; r++){
  for(let c = 0; c < 8; c++){
   if(boardMustContinue && (boardMustContinue.r !== r || boardMustContinue.c !== c)) continue;
   const p = boardState[r][c];
   if(p && p[0] === side){
    const mvs = roomGameType === 'chess'
     ? getChessMoves(boardState, r, c)
     : getCheckersPieceMoves(boardState, r, c, mustCap);
    for(const m of mvs){
     candidates.push({fromR: r, fromC: c, move: m});
    }
   }
  }
 }
 if(!candidates.length) return null;

 const pieceScore = {P: 100, N: 320, B: 335, R: 520, Q: 950, K: 100000, M: 220};
 let bestScore = -1e9;
 let bestItem = candidates[0];

 for(const item of candidates){
  let sc = 0;
  const piece = boardState[item.fromR][item.fromC];

  if(item.move.caps && item.move.caps.length){
   for(const [cr, cc] of item.move.caps){
    const cp = boardState[cr][cc];
    sc += (cp ? (pieceScore[cp[1]] || 250) : 250) * 3;
   }
  }
  if(item.move.promo) sc += 850;

  if(roomGameType === 'chess'){
   const simB = boardState.map(row => row.slice());
   simB[item.fromR][item.fromC] = '';
   for(const [cr, cc] of (item.move.caps || [])) simB[cr][cc] = '';
   simB[item.toR][item.toC] = item.move.promo ? (side + 'Q') : piece;

   const oppKing = oppSide + 'K';
   const kingStillAlive = simB.some(row => row.includes(oppKing));
   if(!kingStillAlive) sc += 500000;

   const nextMoves = getChessMoves(simB, item.toR, item.toC);
   for(const nm of nextMoves){
    if(simB[nm.toR][nm.toC] === oppKing) sc += 2500;
   }
   const centerDist = Math.abs(3.5 - item.toR) + Math.abs(3.5 - item.toC);
   sc += (7 - centerDist) * 12;
  } else {
   if(piece[1] === 'M'){
    sc += (side === 'w' ? (7 - item.toR) : item.toR) * 18;
   }
   for(let rr = 0; rr < 8; rr++){
    for(let cc = 0; cc < 8; cc++){
     if(boardState[rr][cc] && boardState[rr][cc][0] === oppSide){
      const d = Math.hypot(rr - item.toR, cc - item.toC);
      sc += Math.max(0, 25 - d * 2.5);
     }
    }
   }
  }

  sc += Math.random() * 4;
  if(sc > bestScore){
   bestScore = sc;
   bestItem = item;
  }
 }

 return bestItem;
}

function scheduleProAutoTick(delayMs = 450){
 clearTimeout(proAutoTimer);
 if(!proAutoEnabled || !isProAccount || !roomCode) return;

 proAutoTimer = setTimeout(async () => {
  if(!proAutoEnabled || !isProAccount || !roomCode) return;
  if(roomGameType === 'snooker'){
   if(!moving && isMyTurnNow() && !matchSettled){
    chalkLevel = 100;
    updateChalkUI();
    const shot = findBestSnookerShot();
    if(shot){
     aimAngle = Math.atan2(shot.dy, shot.dx);
     setPowerValue(shot.power);
     stancePhase = 'bending_to_cue';
     await new Promise(r => setTimeout(r, 220));
     if(proAutoEnabled && !moving && isMyTurnNow()){
      triggerShot(shot.dx, shot.dy, shot.power);
     }
    }
   }
  } else if(roomGameType === 'chess' || roomGameType === 'checkers'){
   if(isMyBoardTurn() && boardWinner === null){
    const chosen = findBestProBoardMove();
    if(chosen){
     boardSelected = {r: chosen.fromR, c: chosen.fromC};
     boardValidMoves = getValidMovesForCell(chosen.fromR, chosen.fromC);
     renderBoardUI();
     await new Promise(r => setTimeout(r, 220));
     if(proAutoEnabled && isMyBoardTurn() && boardWinner === null){
      await executeBoardMove(chosen.fromR, chosen.fromC, chosen.move, false);
     }
    }
   }
  }
  scheduleProAutoTick(450);
 }, delayMs);
}

document.querySelectorAll('.game-type-card').forEach(card => {
 card.onclick = () => {
  document.querySelectorAll('.game-type-card').forEach(c => c.classList.remove('selected'));
  card.classList.add('selected');
  selectedLobbyGameType = card.dataset.gtype || 'snooker';
  $('snookerRuleRow').classList.toggle('hidden', selectedLobbyGameType !== 'snooker');
 };
});

function calcItemBuyPrice(item){
 const bahtRate = Number(goldMarket.baht_buy || 50000);
 if(item.unit === 'บาท'){
  return Math.round(bahtRate * item.weight * 100) / 100;
 }
 const gramRate = bahtRate / GRAMS_PER_BAHT;
 return Math.max(1, Math.round(gramRate * item.weight * 100) / 100);
}

function calcItemSellPrice(item){
 const bahtSellRate = Number(goldMarket.baht_sell || 50000);
 const w = Number(item.weight_val ?? item.weight ?? 0);
 const u = item.unit;
 if(u === 'บาท'){
  return Math.round(bahtSellRate * w * 100) / 100;
 }
 const gramSellRate = bahtSellRate / GRAMS_PER_BAHT;
 return Math.max(1, Math.round(gramSellRate * w * 100) / 100);
}

function updateMarketTickerUI(){
 $('lobbyGoldBuy').textContent = fmtMoney(goldMarket.baht_buy);
 $('lobbyGoldSell').textContent = fmtMoney(goldMarket.baht_sell);
 $('shopBahtBuy').textContent = fmtMoney(goldMarket.baht_buy);
 $('shopBahtSell').textContent = fmtMoney(goldMarket.baht_sell);
 $('vaultBahtSell').textContent = fmtMoney(goldMarket.baht_sell);

 if(!$('goldShopModal').classList.contains('hidden')){
  renderGoldShop();
 }
 if(!$('goldVaultModal').classList.contains('hidden')){
  renderGoldVault();
 }
}

async function refreshGoldMarket(){
 try {
  const res = await api('/api/gold/market');
  if(res && res.ok && res.market){
   goldMarket = res.market;
   updateMarketTickerUI();
  }
 } catch(e){}
}

const GOLD_GRAM_ITEMS = [
 {key:'g_003', label:'0.03 กรัม', weight:0.03, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • FINE GOLD'},
 {key:'g_005', label:'0.05 กรัม', weight:0.05, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • BULLION'},
 {key:'g_010', label:'0.1 กรัม', weight:0.1, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • ROYAL MINT'},
 {key:'g_020', label:'0.2 กรัม', weight:0.2, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • ROYAL MINT'},
 {key:'g_030', label:'0.3 กรัม', weight:0.3, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • ROYAL MINT'},
 {key:'g_050', label:'0.5 กรัม', weight:0.5, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • CASINO GOLD'},
 {key:'g_100', label:'1 กรัม', weight:1.0, unit:'กรัม', purity:'99.99%', stamp:'NEXORA 999.9 • 1G BAR'},
];

const GOLD_BAHT_ITEMS = [
 {key:'b_1', label:'1 บาททองคำ', weight:1, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 1 บาท'},
 {key:'b_2', label:'2 บาททองคำ', weight:2, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 2 บาท'},
 {key:'b_3', label:'3 บาททองคำ', weight:3, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 3 บาท'},
 {key:'b_4', label:'4 บาททองคำ', weight:4, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 4 บาท'},
 {key:'b_5', label:'5 บาททองคำ', weight:5, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 5 บาท'},
 {key:'b_6', label:'6 บาททองคำ', weight:6, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 6 บาท'},
 {key:'b_7', label:'7 บาททองคำ', weight:7, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 7 บาท'},
 {key:'b_8', label:'8 บาททองคำ', weight:8, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 8 บาท'},
 {key:'b_9', label:'9 บาททองคำ', weight:9, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 9 บาท'},
 {key:'b_10', label:'10 บาททองคำ', weight:10, unit:'บาท', purity:'96.5%', stamp:'NEXORA 96.5% • ทองคำแท่ง 10 บาท'},
];

function renderGoldShop(){
 const gramEl = $('goldGramGrid');
 const bahtEl = $('goldBahtGrid');
 gramEl.innerHTML = '';
 bahtEl.innerHTML = '';

 function makeCard(item){
  const buyPrice = calcItemBuyPrice(item);
  const sellEst = calcItemSellPrice(item);
  const div = document.createElement('div');
  div.className = 'gold-item';
  div.innerHTML = '<div class="gold-bar-preview"><small>' + item.purity + '</small><span>' + item.label + '</span></div>' +
   '<div class="gold-weight-txt">' + item.label + '</div>' +
   '<div class="gold-meta-txt">ความบริสุทธิ์ ' + item.purity + '</div>' +
   '<div class="gold-price-txt">ซื้อ ' + fmtMoney(buyPrice) + ' บาท</div>' +
   '<div class="gold-sell-est">ขายคืน ~' + fmtMoney(sellEst) + ' บาท</div>';
  const btn = document.createElement('button');
  btn.className = 'gold-buy-btn';
  btn.textContent = 'ซื้อทองนี้';
  btn.onclick = () => buyGoldItem(item);
  div.appendChild(btn);
  return div;
 }

 GOLD_GRAM_ITEMS.forEach(it => gramEl.appendChild(makeCard(it)));
 GOLD_BAHT_ITEMS.forEach(it => bahtEl.appendChild(makeCard(it)));
}

async function buyGoldItem(item){
 ensureAudio();
 $('goldShopMsg').textContent = '';
 try {
  const res = await api('/api/gold/buy', {
   token: authToken,
   item
  });
  if(res.ok){
   if(res.market) goldMarket = res.market;
   updateMarketTickerUI();
   updateBalanceUI(res.balance);
   vaultItems = res.vault || [];
   updateVaultCountBadge();
   $('goldShopMsg').style.color = '#7ef2b2';
   $('goldShopMsg').textContent = 'ซื้อ ' + item.label + ' (' + item.purity + ') สำเร็จ! บันทึกลงคลังทองเรียบร้อย';
   playChalkSFX();
  } else {
   $('goldShopMsg').style.color = '#ff8080';
   $('goldShopMsg').textContent = res.error || 'ซื้อทองไม่สำเร็จ';
  }
 } catch(e){
  $('goldShopMsg').style.color = '#ff8080';
  $('goldShopMsg').textContent = 'เกิดข้อผิดพลาดในการเชื่อมต่อ';
 }
}

async function sellGoldItem(item){
 ensureAudio();
 $('goldVaultMsg').textContent = '';
 const sellVal = calcItemSellPrice(item);
 try {
  const res = await api('/api/gold/sell', {
   token: authToken,
   goldId: item.id
  });
  if(res.ok){
   if(res.market) goldMarket = res.market;
   updateMarketTickerUI();
   updateBalanceUI(res.balance);
   vaultItems = res.vault || [];
   updateVaultCountBadge();
   renderGoldVault();
   $('goldVaultMsg').style.color = '#7ef2b2';
   $('goldVaultMsg').textContent = 'ขาย ' + item.label + ' เป็นเงิน ' + fmtMoney(res.soldAmount ?? sellVal) + ' บาท เรียบร้อยแล้ว!';
   playChalkSFX();
  } else {
   $('goldVaultMsg').style.color = '#ff8080';
   $('goldVaultMsg').textContent = res.error || 'ขายทองไม่สำเร็จ';
  }
 } catch(e){
  $('goldVaultMsg').style.color = '#ff8080';
  $('goldVaultMsg').textContent = 'เกิดข้อผิดพลาดในการเชื่อมต่อ';
 }
}

function updateVaultCountBadge(){
 $('vaultCountBadge').textContent = String(vaultItems.length);
}

function renderVaultCanvasPreview(targetCanvas, item){
 const c = targetCanvas;
 const gctx = c.getContext('2d');
 const cw = c.width, ch = c.height;
 gctx.clearRect(0, 0, cw, ch);

 const bg = gctx.createLinearGradient(0, 0, cw, ch);
 bg.addColorStop(0, '#18241e');
 bg.addColorStop(1, '#0d1411');
 gctx.fillStyle = bg;
 gctx.fillRect(0, 0, cw, ch);

 gctx.strokeStyle = 'rgba(226,189,104,0.45)';
 gctx.lineWidth = 3;
 gctx.strokeRect(10, 10, cw - 20, ch - 20);

 const barX = 36, barY = 48, barW = cw - 72, barH = 112;
 const goldGrad = gctx.createLinearGradient(barX, barY, barX + barW, barY + barH);
 goldGrad.addColorStop(0, '#e8be53');
 goldGrad.addColorStop(0.22, '#fff2b2');
 goldGrad.addColorStop(0.5, '#d19b24');
 goldGrad.addColorStop(0.78, '#fff0a8');
 goldGrad.addColorStop(1, '#b88214');

 gctx.fillStyle = 'rgba(0,0,0,0.55)';
 gctx.beginPath(); gctx.roundRect(barX + 5, barY + 7, barW, barH, 12); gctx.fill();

 gctx.fillStyle = goldGrad;
 gctx.strokeStyle = '#ffe89e';
 gctx.lineWidth = 2.5;
 gctx.beginPath(); gctx.roundRect(barX, barY, barW, barH, 12); gctx.fill(); gctx.stroke();

 gctx.strokeStyle = 'rgba(120, 74, 0, 0.35)';
 gctx.lineWidth = 1.5;
 gctx.strokeRect(barX + 8, barY + 8, barW - 16, barH - 16);

 gctx.fillStyle = '#3d2400';
 gctx.textAlign = 'center';
 gctx.font = '900 13px sans-serif';
 gctx.fillText(item.stamp || 'NEXORA BULLION', cw / 2, barY + 32);

 gctx.font = '900 26px sans-serif';
 gctx.fillText(item.label + '  •  ' + item.purity, cw / 2, barY + 68);

 gctx.font = 'bold 12px monospace';
 gctx.fillText('S/N: ' + item.serial_no, cw / 2, barY + 95);

 gctx.fillStyle = '#f4d88d';
 gctx.font = 'bold 13px sans-serif';
 gctx.fillText('NEXORA GOLD VAULT • น้ำหนัก ' + item.label + ' • ความบริสุทธิ์ ' + item.purity, cw / 2, ch - 24);
 gctx.textAlign = 'left';
}

function downloadGoldImage(item){
 const dlCanvas = document.createElement('canvas');
 dlCanvas.width = 640;
 dlCanvas.height = 340;
 renderVaultCanvasPreview(dlCanvas, item);
 const link = document.createElement('a');
 link.download = 'NEXORA-Gold-' + item.serial_no + '.png';
 link.href = dlCanvas.toDataURL('image/png');
 link.click();
}

function renderGoldVault(){
 const listEl = $('goldVaultList');
 listEl.innerHTML = '';
 if(!vaultItems.length){
  listEl.innerHTML = '<div style="color:var(--muted);font-size:13px">ยังไม่มีทองในคลัง กดปุ่ม "ซื้อทอง" เพื่อสะสมทองได้เลย</div>';
  return;
 }
 for(const item of vaultItems){
  const curSellPrice = calcItemSellPrice(item);
  const card = document.createElement('div');
  card.className = 'vault-card';

  const prevC = document.createElement('canvas');
  prevC.width = 320;
  prevC.height = 175;
  prevC.style.width = '100%';
  prevC.style.height = 'auto';
  prevC.style.borderRadius = '10px';
  renderVaultCanvasPreview(prevC, item);
  card.appendChild(prevC);

  const info = document.createElement('div');
  info.style.fontSize = '12px';
  info.style.color = '#dce8e2';
  info.innerHTML = '<div style="font-weight:900;color:var(--gold);font-size:14px">' + item.label + ' (' + item.purity + ')</div>' +
   '<div>ตราปั๊ม: ' + item.stamp + '</div>' +
   '<div>เลขที่ทอง: <span style="font-family:monospace">' + item.serial_no + '</span></div>' +
   '<div style="color:#8cf5be;font-weight:800;margin-top:3px">ราคารับขายคืนตอนนี้: ' + fmtMoney(curSellPrice) + ' บาท</div>';
  card.appendChild(info);

  const actions = document.createElement('div');
  actions.className = 'vault-actions';

  const dlBtn = document.createElement('button');
  dlBtn.className = 'vault-dl-btn';
  dlBtn.textContent = '⬇ โหลดรูปทอง';
  dlBtn.onclick = () => downloadGoldImage(item);

  const sellBtn = document.createElement('button');
  sellBtn.className = 'vault-sell-btn';
  sellBtn.textContent = '💸 ขายเป็นเงิน';
  sellBtn.onclick = () => sellGoldItem(item);

  actions.appendChild(dlBtn);
  actions.appendChild(sellBtn);
  card.appendChild(actions);

  listEl.appendChild(card);
 }
}

$('btnOpenGoldShop').onclick = async () => {
 ensureAudio();
 $('goldShopMsg').textContent = '';
 await refreshGoldMarket();
 renderGoldShop();
 $('goldShopModal').classList.remove('hidden');
};
$('btnCloseGoldShop').onclick = () => $('goldShopModal').classList.add('hidden');

$('vaultBottomBar').onclick = async () => {
 ensureAudio();
 $('goldVaultMsg').textContent = '';
 await refreshGoldMarket();
 try {
  const res = await api('/api/gold/vault', {token: authToken});
  if(res.ok){
   if(res.market) goldMarket = res.market;
   vaultItems = res.vault || [];
   updateBalanceUI(res.balance);
   updateVaultCountBadge();
   updateMarketTickerUI();
  }
 } catch(e){}
 renderGoldVault();
 $('goldVaultModal').classList.remove('hidden');
};
$('btnCloseGoldVault').onclick = () => $('goldVaultModal').classList.add('hidden');

async function loadAdminUsers(){
 try {
  const res = await api('/api/admin/users', {token: authToken});
  if(!res.ok) return;
  const tbody = $('adminUsersTbody');
  tbody.innerHTML = '';
  for(const u of (res.users || [])){
   const tr = document.createElement('tr');
   tr.innerHTML = '<td style="font-family:monospace;font-weight:800;color:#fff">' + u.username + '</td>' +
    '<td>' + u.display_name + '</td>' +
    '<td style="color:#ffd97d;font-weight:800">' + fmtMoney(u.balance) + '</td>' +
    '<td>' + (u.is_pro ? '<span class="pro-badge">⚡ PRO</span>' : '<span style="color:var(--muted)">ทั่วไป</span>') + '</td>' +
    '<td><button class="pro-auto-toggle-btn" style="min-height:28px;padding:3px 8px;font-size:11px" onclick="window.__adminQuickPro(\'' + u.username + '\', ' + (u.is_pro ? 0 : 1) + ')">' + (u.is_pro ? 'ถอดโปร' : 'ให้โปร') + '</button></td>';
   tbody.appendChild(tr);
  }
 } catch(e){}
}

window.__adminQuickPro = async (targetUser, proVal) => {
 const res = await api('/api/admin/set_pro', {
  token: authToken,
  targetUsername: targetUser,
  isPro: !!proVal
 });
 if(res.ok){
  $('adminStatusMsg').style.color = '#7ef2b2';
  $('adminStatusMsg').textContent = res.message || 'อัปเดตสถานะโปรเรียบร้อย';
  if(currentUser && currentUser.username === targetUser){
   isProAccount = !!proVal;
   updateProButtonsUI();
  }
  loadAdminUsers();
 }
};

$('btnOpenAdminPanel').onclick = async () => {
 ensureAudio();
 $('adminStatusMsg').textContent = '';
 $('adminModal').classList.remove('hidden');
 await loadAdminUsers();
};
$('btnCloseAdmin').onclick = () => $('adminModal').classList.add('hidden');

$('btnAdminSpawnMoney').onclick = async () => {
 const targetUsername = $('adminMoneyUser').value.trim().toLowerCase();
 const amount = parseFloat($('adminMoneyAmount').value);
 if(!targetUsername || isNaN(amount) || amount <= 0){
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = 'กรุณาระบุชื่อผู้ใช้และจำนวนเงินที่มากกว่า 0';
  return;
 }
 const res = await api('/api/admin/spawn_money', {token: authToken, targetUsername, amount});
 if(res.ok){
  $('adminStatusMsg').style.color = '#7ef2b2';
  $('adminStatusMsg').textContent = res.message;
  if(currentUser && currentUser.username === targetUsername){
   updateBalanceUI(res.targetBalance);
  }
  loadAdminUsers();
 } else {
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = res.error || 'เสกเงินไม่สำเร็จ';
 }
};

$('btnAdminTransferMoney').onclick = async () => {
 const targetUsername = $('adminMoneyUser').value.trim().toLowerCase();
 const amount = parseFloat($('adminMoneyAmount').value);
 if(!targetUsername || isNaN(amount) || amount <= 0){
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = 'กรุณาระบุชื่อผู้ใช้และจำนวนเงินที่มากกว่า 0';
  return;
 }
 const res = await api('/api/admin/transfer_money', {token: authToken, targetUsername, amount});
 if(res.ok){
  $('adminStatusMsg').style.color = '#7ef2b2';
  $('adminStatusMsg').textContent = res.message;
  if(typeof res.adminBalance === 'number') updateBalanceUI(res.adminBalance);
  loadAdminUsers();
 } else {
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = res.error || 'โอนเงินไม่สำเร็จ';
 }
};

$('btnAdminGrantPro').onclick = async () => {
 const targetUsername = $('adminProUser').value.trim().toLowerCase();
 const password = $('adminProPass').value;
 if(!targetUsername){
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = 'กรุณาระบุชื่อผู้ใช้';
  return;
 }
 const res = await api('/api/admin/set_pro', {
  token: authToken,
  targetUsername,
  password,
  isPro: true
 });
 if(res.ok){
  $('adminStatusMsg').style.color = '#7ef2b2';
  $('adminStatusMsg').textContent = res.message;
  $('adminProPass').value = '';
  if(currentUser && currentUser.username === targetUsername){
   isProAccount = true;
   updateProButtonsUI();
  }
  loadAdminUsers();
 } else {
  $('adminStatusMsg').style.color = '#ff8080';
  $('adminStatusMsg').textContent = res.error || 'ตั้งค่าบัญชีโปรไม่สำเร็จ';
 }
};

$('btnAdminRevokePro').onclick = async () => {
 const targetUsername = $('adminProUser').value.trim().toLowerCase();
 if(!targetUsername) return;
 const res = await api('/api/admin/set_pro', {
  token: authToken,
  targetUsername,
  isPro: false
 });
 if(res.ok){
  $('adminStatusMsg').style.color = '#7ef2b2';
  $('adminStatusMsg').textContent = res.message;
  if(currentUser && currentUser.username === targetUsername){
   isProAccount = false;
   proAutoEnabled = false;
   updateProButtonsUI();
  }
  loadAdminUsers();
 }
};

function setAuthMsg(text, isOk = false){
 const el = $('authMessage');
 el.textContent = text;
 el.className = 'auth-msg ' + (isOk ? 'ok' : 'err');
}

function setLoggedInUser(user, token){
 currentUser = user;
 authToken = token;
 if(token) localStorage.setItem('nexora_token', token);
 else localStorage.removeItem('nexora_token');

 if(user){
  isProAccount = !!user.is_pro;
  isAdminAccount = !!user.is_admin;
  if(!isProAccount){
   proAutoEnabled = false;
   clearTimeout(proAutoTimer);
  }
  playerId = 'u_' + user.username;
  $('topUserDisplay').textContent = user.display_name + ' (@' + user.username + ')';
  $('lobbyWelcomeName').textContent = user.display_name;
  $('headerProBadge').classList.toggle('hidden', !isProAccount);
  $('headerAdminBadge').classList.toggle('hidden', !isAdminAccount);
  $('btnOpenAdminPanel').classList.toggle('hidden', !isAdminAccount);
  $('lobbyProStatusTxt').textContent = isProAccount ? '⚡ (บัญชี PRO พร้อมใช้โปรทุกเกม)' : '';
  $('headerUserInfo').classList.remove('hidden');
  $('headerBalanceInfo').classList.remove('hidden');
  updateBalanceUI(user.balance || 0);
  vaultItems = user.vault || [];
  updateVaultCountBadge();
  updateMarketTickerUI();
  updateProButtonsUI();
  showScreen('lobbyScreen');
 } else {
  isProAccount = false;
  isAdminAccount = false;
  proAutoEnabled = false;
  clearTimeout(proAutoTimer);
  $('headerUserInfo').classList.add('hidden');
  $('headerBalanceInfo').classList.add('hidden');
  $('headerProBadge').classList.add('hidden');
  $('headerAdminBadge').classList.add('hidden');
  $('btnOpenAdminPanel').classList.add('hidden');
  $('vaultBottomBar').classList.add('hidden');
  showScreen('authScreen');
 }
}

$('tabLogin').onclick = () => {
 $('tabLogin').classList.add('active');
 $('tabRegister').classList.remove('active');
 $('loginForm').classList.remove('hidden');
 $('registerForm').classList.add('hidden');
 setAuthMsg('');
};

$('tabRegister').onclick = () => {
 $('tabRegister').classList.add('active');
 $('tabLogin').classList.remove('active');
 $('registerForm').classList.remove('hidden');
 $('loginForm').classList.add('hidden');
 setAuthMsg('');
};

$('loginForm').addEventListener('submit', async e => {
 e.preventDefault();
 ensureAudio();
 setAuthMsg('');
 const username = $('loginUsername').value.trim();
 const password = $('loginPassword').value;
 try {
  const res = await api('/api/login', {username, password});
  if(res.ok){
   if(res.market) goldMarket = res.market;
   $('loginPassword').value = '';
   setLoggedInUser(res.user, res.token);
  } else {
   setAuthMsg(res.error || 'เข้าสู่ระบบไม่สำเร็จ');
  }
 } catch(err){
  setAuthMsg('ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้');
 }
});

$('registerForm').addEventListener('submit', async e => {
 e.preventDefault();
 ensureAudio();
 setAuthMsg('');
 const display_name = $('regDisplayName').value.trim();
 const username = $('regUsername').value.trim();
 const password = $('regPassword').value;
 const confirm = $('regPasswordConfirm').value;

 if(password !== confirm){
  setAuthMsg('รหัสผ่านและยืนยันรหัสผ่านไม่ตรงกัน');
  return;
 }
 try {
  const res = await api('/api/register', {display_name, username, password});
  if(res.ok){
   if(res.market) goldMarket = res.market;
   $('regPassword').value = '';
   $('regPasswordConfirm').value = '';
   setLoggedInUser(res.user, res.token);
  } else {
   setAuthMsg(res.error || 'สมัครสมาชิกไม่สำเร็จ');
  }
 } catch(err){
  setAuthMsg('ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้');
 }
});

$('btnLogout').onclick = async () => {
 if(roomCode){
  leaveRoom(true);
 }
 try {
  await api('/api/logout', {token: authToken});
 } catch(e){}
 setLoggedInUser(null, '');
 setAuthMsg('ออกจากระบบเรียบร้อยแล้ว', true);
};

async function restoreSession(){
 await refreshGoldMarket();
 if(!authToken){
  showScreen('authScreen');
  return;
 }
 try {
  const res = await api('/api/me', {token: authToken});
  if(res.ok && res.user){
   if(res.market) goldMarket = res.market;
   setLoggedInUser(res.user, authToken);
  } else {
   setLoggedInUser(null, '');
  }
 } catch(e){
  showScreen('authScreen');
 }
}

setInterval(() => {
 if(currentUser){
  refreshGoldMarket();
 }
}, 30000);

function playChatNotifySFX(){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;
 const osc1 = ctxA.createOscillator();
 const osc2 = ctxA.createOscillator();
 const g = ctxA.createGain();
 osc1.type = 'sine';
 osc2.type = 'sine';
 osc1.frequency.setValueAtTime(880, now);
 osc2.frequency.setValueAtTime(1174.66, now + 0.08);
 g.gain.setValueAtTime(0.001, now);
 g.gain.linearRampToValueAtTime(0.28, now + 0.015);
 g.gain.exponentialRampToValueAtTime(0.002, now + 0.25);
 osc1.connect(g);
 osc2.connect(g);
 g.connect(ctxA.destination);
 osc1.start(now);
 osc1.stop(now + 0.09);
 osc2.start(now + 0.08);
 osc2.stop(now + 0.26);
}

function updateUnreadBadge(){
 const showBadge = unreadChatCount > 0 && !chatOpen;
 const txt = unreadChatCount > 99 ? '99+' : String(unreadChatCount);
 [$('badgeChatSnooker'), $('badgeChatBoard')].forEach(badge => {
  if(!badge) return;
  badge.textContent = txt;
  badge.classList.toggle('hidden', !showBadge);
 });
}

function attachChatDrawerToActiveStage(){
 const drawer = $('chatDrawer');
 if(roomGameType === 'chess' || roomGameType === 'checkers'){
  const frame = $('boardStageWrap').querySelector('.board-frame');
  if(frame && drawer.parentElement !== frame) frame.appendChild(drawer);
 } else {
  const stage = $('tableStage');
  if(stage && drawer.parentElement !== stage) stage.appendChild(drawer);
 }
}

function showCenterChatPopup(senderName, text, imageUrl){
 $('centerPopupSender').textContent = '💬 ' + senderName + ' ส่งข้อความมา!';
 const bodyEl = $('centerPopupBody');
 bodyEl.innerHTML = '';
 if(text){
  const p = document.createElement('div');
  p.textContent = text;
  bodyEl.appendChild(p);
 }
 if(imageUrl){
  const img = document.createElement('img');
  img.className = 'center-popup-img';
  img.src = imageUrl;
  img.alt = 'รูปภาพจากเพื่อน';
  bodyEl.appendChild(img);
 }
 $('centerChatPopup').classList.remove('hidden');
 clearTimeout(centerPopupTimer);
 centerPopupTimer = setTimeout(() => {
  $('centerChatPopup').classList.add('hidden');
 }, 7000);
}

function setChatOpen(open){
 chatOpen = open;
 attachChatDrawerToActiveStage();
 $('chatDrawer').classList.toggle('hidden', !open);
 if(open){
  $('centerChatPopup').classList.add('hidden');
  unreadChatCount = 0;
  updateUnreadBadge();
  const box = $('chatMessages');
  box.scrollTop = box.scrollHeight;
  setTimeout(() => $('chatTextInput').focus(), 60);
 }
}

function resetChatState(){
 lastChatId = 0;
 unreadChatCount = 0;
 renderedChatIds.clear();
 $('chatMessages').innerHTML = '<div class="chat-empty">ส่งข้อความหรือรูปภาพคุยกับเพื่อนได้ทันที</div>';
 $('centerChatPopup').classList.add('hidden');
 updateUnreadBadge();
}

function appendChatMessage(msg){
 if(renderedChatIds.has(msg.id)) return;
 renderedChatIds.add(msg.id);

 const box = $('chatMessages');
 const emptyEl = box.querySelector('.chat-empty');
 if(emptyEl) emptyEl.remove();

 const isMe = (msg.senderId === playerId);
 const wrap = document.createElement('div');
 wrap.className = 'chat-msg ' + (isMe ? 'me' : 'other');

 const senderEl = document.createElement('div');
 senderEl.className = 'chat-sender';
 senderEl.textContent = isMe ? 'คุณ' : (msg.senderName || 'เพื่อนในห้อง');

 const bubble = document.createElement('div');
 bubble.className = 'chat-bubble';

 if(msg.text){
  const txtDiv = document.createElement('div');
  txtDiv.textContent = msg.text;
  bubble.appendChild(txtDiv);
 }

 if(msg.image){
  const img = document.createElement('img');
  img.className = 'chat-img';
  img.src = msg.image;
  img.alt = 'รูปภาพที่ส่ง';
  img.onclick = () => {
   $('imgLightboxSrc').src = msg.image;
   $('imgLightbox').classList.remove('hidden');
  };
  bubble.appendChild(img);
 }

 const timeEl = document.createElement('div');
 timeEl.className = 'chat-time';
 timeEl.textContent = msg.time || '';
 bubble.appendChild(timeEl);

 wrap.appendChild(senderEl);
 wrap.appendChild(bubble);
 box.appendChild(wrap);
 box.scrollTop = box.scrollHeight;

 if(!isMe && !chatOpen){
  unreadChatCount++;
  updateUnreadBadge();
  showCenterChatPopup(msg.senderName || 'เพื่อนในห้อง', msg.text || (msg.image ? 'ส่งรูปภาพมาให้ดู' : ''), msg.image || null);
  playChatNotifySFX();
 }
}

async function sendChatPayload(text = '', imageDataUrl = null){
 if(!roomCode) return;
 const cleanText = text.trim();
 if(!cleanText && !imageDataUrl) return;
 const senderName = currentUser ? currentUser.display_name : (myRole === 0 ? 'ผู้เล่น 1' : 'ผู้เล่น 2');
 try {
  const res = await api('/api/chat_send', {
   code: roomCode,
   senderId: playerId,
   senderName,
   text: cleanText,
   image: imageDataUrl
  });
  if(res.ok && res.msg){
   lastChatId = Math.max(lastChatId, res.msg.id);
   appendChatMessage(res.msg);
  }
 } catch(e){}
}

function compressAndSendImage(file){
 if(!file || !file.type.startsWith('image/')) return;
 const reader = new FileReader();
 reader.onload = ev => {
  const img = new Image();
  img.onload = () => {
   const maxDim = 760;
   let w = img.width, h = img.height;
   if(w > maxDim || h > maxDim){
    if(w > h){ h = Math.round(h * maxDim / w); w = maxDim; }
    else { w = Math.round(w * maxDim / h); h = maxDim; }
   }
   const off = document.createElement('canvas');
   off.width = w; off.height = h;
   const octx = off.getContext('2d');
   octx.drawImage(img, 0, 0, w, h);
   const dataUrl = off.toDataURL('image/jpeg', 0.72);
   sendChatPayload($('chatTextInput').value, dataUrl);
   $('chatTextInput').value = '';
  };
  img.src = ev.target.result;
 };
 reader.readAsDataURL(file);
}

const handleInScreenChatClick = () => {
 ensureAudio();
 setChatOpen(!chatOpen);
};
$('btnChatInSnooker').onclick = handleInScreenChatClick;
$('btnChatInBoard').onclick = handleInScreenChatClick;

$('chatCloseBtn').onclick = () => setChatOpen(false);
$('btnCloseCenterPopup').onclick = () => $('centerChatPopup').classList.add('hidden');
$('centerPopupReplyBtn').onclick = () => {
 ensureAudio();
 const replyVal = $('centerPopupReplyInput').value.trim();
 if(!replyVal){
  setChatOpen(true);
  return;
 }
 $('centerPopupReplyInput').value = '';
 $('centerChatPopup').classList.add('hidden');
 sendChatPayload(replyVal, null);
};
$('centerPopupReplyInput').addEventListener('keydown', e => {
 if(e.key === 'Enter'){
  e.preventDefault();
  $('centerPopupReplyBtn').click();
 }
});
$('imgLightbox').onclick = () => $('imgLightbox').classList.add('hidden');

$('chatSendBtn').onclick = () => {
 ensureAudio();
 const val = $('chatTextInput').value;
 if(!val.trim()) return;
 $('chatTextInput').value = '';
 sendChatPayload(val, null);
};
$('chatTextInput').addEventListener('keydown', e => {
 if(e.key === 'Enter'){
  e.preventDefault();
  $('chatSendBtn').click();
 }
});
$('chatPickImgBtn').onclick = () => {
 ensureAudio();
 $('chatImageInput').click();
};
$('chatImageInput').addEventListener('change', e => {
 const f = e.target.files && e.target.files[0];
 if(f) compressAndSendImage(f);
 e.target.value = '';
});
document.querySelectorAll('.chat-quick-chip').forEach(btn => {
 btn.onclick = () => {
  ensureAudio();
  sendChatPayload(btn.dataset.q || btn.textContent, null);
 };
});

function ensureAudio(){
 if(!sound) return null;
 try{
  if(!audioCtx){
   audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  }
  if(audioCtx.state === 'suspended'){
   audioCtx.resume();
  }
  if(!noiseBuffer){
   const len = Math.floor(audioCtx.sampleRate * 1.0);
   noiseBuffer = audioCtx.createBuffer(1, len, audioCtx.sampleRate);
   const data = noiseBuffer.getChannelData(0);
   for(let i = 0; i < len; i++){
    data[i] = Math.random() * 2 - 1;
   }
  }
  return audioCtx;
 }catch(e){ return null; }
}

function playBoardMoveSFX(isCapture = false, isPromo = false, isWin = false){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;

 const osc = ctxA.createOscillator();
 osc.type = isCapture ? 'sawtooth' : 'triangle';
 osc.frequency.setValueAtTime(isCapture ? 240 : 165, now);
 osc.frequency.exponentialRampToValueAtTime(isCapture ? 46 : 58, now + (isCapture ? 0.11 : 0.08));
 const gain = ctxA.createGain();
 gain.gain.setValueAtTime(isCapture ? 0.65 : 0.52, now);
 gain.gain.exponentialRampToValueAtTime(0.002, now + (isCapture ? 0.12 : 0.085));
 osc.connect(gain);
 gain.connect(ctxA.destination);
 osc.start(now);
 osc.stop(now + 0.13);

 const slideSrc = ctxA.createBufferSource();
 slideSrc.buffer = noiseBuffer;
 const bp = ctxA.createBiquadFilter();
 bp.type = 'bandpass';
 bp.frequency.setValueAtTime(isCapture ? 1500 : 950, now);
 bp.Q.setValueAtTime(3.2, now);
 const sGain = ctxA.createGain();
 sGain.gain.setValueAtTime(0.28, now);
 sGain.gain.exponentialRampToValueAtTime(0.002, now + 0.075);
 slideSrc.connect(bp);
 bp.connect(sGain);
 sGain.connect(ctxA.destination);
 slideSrc.start(now);
 slideSrc.stop(now + 0.08);

 if(isPromo || isWin){
  const notes = isWin ? [523.25, 659.25, 783.99, 1046.5] : [587.33, 880];
  notes.forEach((freq, idx) => {
   const ch = ctxA.createOscillator();
   ch.type = 'sine';
   ch.frequency.setValueAtTime(freq, now + 0.08 + idx * 0.09);
   const cg = ctxA.createGain();
   cg.gain.setValueAtTime(0.28, now + 0.08 + idx * 0.09);
   cg.gain.exponentialRampToValueAtTime(0.002, now + 0.24 + idx * 0.09);
   ch.connect(cg);
   cg.connect(ctxA.destination);
   ch.start(now + 0.08 + idx * 0.09);
   ch.stop(now + 0.25 + idx * 0.09);
  });
 }
}

function playChalkSFX(){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;
 [0, 0.09, 0.18].forEach((offset, idx) => {
  const src = ctxA.createBufferSource();
  src.buffer = noiseBuffer;
  const filter = ctxA.createBiquadFilter();
  filter.type = 'bandpass';
  filter.frequency.setValueAtTime(2400 + idx * 350, now + offset);
  filter.Q.setValueAtTime(4.5, now + offset);

  const gain = ctxA.createGain();
  gain.gain.setValueAtTime(0.001, now + offset);
  gain.gain.linearRampToValueAtTime(0.42, now + offset + 0.015);
  gain.gain.exponentialRampToValueAtTime(0.005, now + offset + 0.075);

  src.connect(filter);
  filter.connect(gain);
  gain.connect(ctxA.destination);
  src.start(now + offset);
  src.stop(now + offset + 0.08);
 });
}

function playCueStrikeSFX(pwrRatio = 0.7){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;
 const vol = Math.min(0.95, 0.45 + pwrRatio * 0.5);

 const osc = ctxA.createOscillator();
 osc.type = 'triangle';
 osc.frequency.setValueAtTime(260 + pwrRatio * 120, now);
 osc.frequency.exponentialRampToValueAtTime(55, now + 0.09);

 const gain = ctxA.createGain();
 gain.gain.setValueAtTime(vol, now);
 gain.gain.exponentialRampToValueAtTime(0.002, now + 0.095);

 osc.connect(gain);
 gain.connect(ctxA.destination);
 osc.start(now);
 osc.stop(now + 0.1);

 const snap = ctxA.createBufferSource();
 snap.buffer = noiseBuffer;
 const hp = ctxA.createBiquadFilter();
 hp.type = 'highpass';
 hp.frequency.setValueAtTime(1100, now);
 const snapGain = ctxA.createGain();
 snapGain.gain.setValueAtTime(vol * 0.65, now);
 snapGain.gain.exponentialRampToValueAtTime(0.002, now + 0.035);
 snap.connect(hp);
 hp.connect(snapGain);
 snapGain.connect(ctxA.destination);
 snap.start(now);
 snap.stop(now + 0.04);
}

function playBallHitSFX(intensity = 0.7){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;
 const vol = Math.min(0.85, Math.max(0.22, intensity * 0.85));

 const osc = ctxA.createOscillator();
 osc.type = 'sine';
 osc.frequency.setValueAtTime(920 + intensity * 380, now);
 osc.frequency.exponentialRampToValueAtTime(220, now + 0.045);

 const gain = ctxA.createGain();
 gain.gain.setValueAtTime(vol, now);
 gain.gain.exponentialRampToValueAtTime(0.002, now + 0.05);

 osc.connect(gain);
 gain.connect(ctxA.destination);
 osc.start(now);
 osc.stop(now + 0.055);
}

function playRailHitSFX(intensity = 0.5){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;
 const vol = Math.min(0.65, Math.max(0.18, intensity * 0.65));

 const osc = ctxA.createOscillator();
 osc.type = 'triangle';
 osc.frequency.setValueAtTime(175, now);
 osc.frequency.exponentialRampToValueAtTime(48, now + 0.07);

 const gain = ctxA.createGain();
 gain.gain.setValueAtTime(vol, now);
 gain.gain.exponentialRampToValueAtTime(0.002, now + 0.075);

 osc.connect(gain);
 gain.connect(ctxA.destination);
 osc.start(now);
 osc.stop(now + 0.08);
}

function playPocketDropSFX(){
 const ctxA = ensureAudio();
 if(!ctxA) return;
 const now = ctxA.currentTime;

 const sub = ctxA.createOscillator();
 sub.type = 'sine';
 sub.frequency.setValueAtTime(140, now);
 sub.frequency.exponentialRampToValueAtTime(34, now + 0.24);

 const subGain = ctxA.createGain();
 subGain.gain.setValueAtTime(0.95, now);
 subGain.gain.exponentialRampToValueAtTime(0.002, now + 0.25);

 sub.connect(subGain);
 subGain.connect(ctxA.destination);
 sub.start(now);
 sub.stop(now + 0.26);

 const rollNoise = ctxA.createBufferSource();
 rollNoise.buffer = noiseBuffer;
 const lp = ctxA.createBiquadFilter();
 lp.type = 'lowpass';
 lp.frequency.setValueAtTime(520, now + 0.03);
 const rGain = ctxA.createGain();
 rGain.gain.setValueAtTime(0.55, now + 0.03);
 rGain.gain.exponentialRampToValueAtTime(0.002, now + 0.28);
 rollNoise.connect(lp);
 lp.connect(rGain);
 rGain.connect(ctxA.destination);
 rollNoise.start(now + 0.03);
 rollNoise.stop(now + 0.29);
}

const CHESS_PIECE_NAMES = {
 P: 'เบี้ย', R: 'เรือ', N: 'ม้า', B: 'บิชอป', Q: 'ควีน', K: 'คิง'
};

function getChessSVG(code){
 const isWhite = code[0] === 'w';
 const type = code[1];
 const fill1 = isWhite ? '#fffdf5' : '#3d434d';
 const fill2 = isWhite ? '#d5c4a3' : '#121418';
 const stroke = isWhite ? '#523d21' : '#aab4c4';
 const detail = isWhite ? '#785a32' : '#d0d8e4';
 const gradId = 'cg_' + code + '_' + Math.random().toString(36).slice(2, 6);

 const shapes = {
  P: '<path d="M22 13.5a5.5 5.5 0 1 1-5.5 5.5A5.5 5.5 0 0 1 22 13.5zm-6.5 13h13l-2.2 6.5h-8.6zm-3.5 9h20l2 4H10z"/>',
  R: '<path d="M12 10h4v4h4v-4h4v4h4v-4h4v7l-3 3v12l3 3v5H12v-5l3-3V20l-3-3z"/>',
  N: '<path d="M14 38h18l-1.5-4H15.5zm2-6h13l-1-9c2.5-1.5 4.5-4.5 3.5-8.5-.8-3.2-4-5.5-7.5-5.5l-2-2.5-2 3c-3.5 1-6 4.2-6 8.5 0 2.5 1.5 4.2 3.5 4.5l1.5-.8c1.2-.6 2.5.2 2.2 1.5L16 32z"/>',
  B: '<path d="M22 8a2.5 2.5 0 1 1-2.5 2.5A2.5 2.5 0 0 1 22 8zm0 5.5c4.5 3.5 7 8 5.5 13.5h-11C15 21.5 17.5 17 22 13.5zm-7.5 16h15l-1.5 4h-12zm-2.5 6h20l1.5 4.5h-23z"/>',
  Q: '<path d="M10 15l4 13h16l4-13-6 6-6-9-6 9zm3.5 15h17l-1.5 4h-14zm-2 6h21l1.5 4h-24z"/><circle cx="10" cy="13" r="2"/><circle cx="22" cy="10" r="2.2"/><circle cx="34" cy="13" r="2"/>',
  K: '<path d="M20.5 6h3v3.5H27v3h-3.5V16h-3v-3.5H17v-3h3.5zm-7.5 11c3-2.5 6.5-2.5 9 0 2.5-2.5 6-2.5 9 0l-2.5 12h-13zm1.5 14h15l-1.5 4h-12zm-2.5 6h20l1.5 4h-23z"/>'
 };

 return '<svg viewBox="0 0 44 44" xmlns="http://www.w3.org/2000/svg">' +
  '<defs><linearGradient id="' + gradId + '" x1="0%" y1="0%" x2="100%" y2="100%">' +
  '<stop offset="0%" stop-color="' + fill1 + '"/><stop offset="100%" stop-color="' + fill2 + '"/>' +
  '</linearGradient></defs>' +
  '<g fill="url(#' + gradId + ')" stroke="' + stroke + '" stroke-width="1.9" stroke-linejoin="round">' +
  (shapes[type] || '') + '</g>' +
  '<line x1="13" y1="35" x2="31" y2="35" stroke="' + detail + '" stroke-width="1.5" stroke-linecap="round"/></svg>';
}

function inBounds(r, c){ return r >= 0 && r < 8 && c >= 0 && c < 8; }

function isSquareAttackedBy(board, targetR, targetC, attackerSide){
 for(let r = 0; r < 8; r++){
  for(let c = 0; c < 8; c++){
   const p = board[r][c];
   if(!p || p[0] !== attackerSide) continue;
   const type = p[1];
   if(type === 'P'){
    const dir = attackerSide === 'w' ? -1 : 1;
    if(r + dir === targetR && Math.abs(c - targetC) === 1) return true;
   } else if(type === 'N'){
    const dr = Math.abs(r - targetR), dc = Math.abs(c - targetC);
    if((dr === 2 && dc === 1) || (dr === 1 && dc === 2)) return true;
   } else if(type === 'K'){
    if(Math.abs(r - targetR) <= 1 && Math.abs(c - targetC) <= 1) return true;
   } else {
    const dirs = [];
    if(type === 'R' || type === 'Q') dirs.push([-1,0],[1,0],[0,-1],[0,1]);
    if(type === 'B' || type === 'Q') dirs.push([-1,-1],[-1,1],[1,-1],[1,1]);
    for(const [dr, dc] of dirs){
     let nr = r + dr, nc = c + dc;
     while(inBounds(nr, nc)){
      if(nr === targetR && nc === targetC) return true;
      if(board[nr][nc]) break;
      nr += dr; nc += dc;
     }
    }
   }
  }
 }
 return false;
}

function isKingInCheck(board, side){
 const opp = side === 'w' ? 'b' : 'w';
 for(let r = 0; r < 8; r++){
  for(let c = 0; c < 8; c++){
   if(board[r][c] === side + 'K'){
    return isSquareAttackedBy(board, r, c, opp);
   }
  }
 }
 return false;
}

function getPseudoChessMoves(board, r, c){
 const p = board[r][c];
 if(!p) return [];
 const side = p[0];
 const type = p[1];
 const opp = side === 'w' ? 'b' : 'w';
 const moves = [];

 function addStep(tr, tc){
  if(!inBounds(tr, tc)) return false;
  const target = board[tr][tc];
  if(!target){
   moves.push({toR: tr, toC: tc, caps: []});
   return true;
  }
  if(target[0] === opp){
   moves.push({toR: tr, toC: tc, caps: [[tr, tc]]});
  }
  return false;
 }

 if(type === 'P'){
  const dir = side === 'w' ? -1 : 1;
  const startRow = side === 'w' ? 6 : 1;
  const promoRow = side === 'w' ? 0 : 7;
  if(inBounds(r + dir, c) && !board[r + dir][c]){
   moves.push({toR: r + dir, toC: c, caps: [], promo: (r + dir === promoRow)});
   if(r === startRow && !board[r + dir * 2][c]){
    moves.push({toR: r + dir * 2, toC: c, caps: [], promo: false});
   }
  }
  for(const dc of [-1, 1]){
   const nr = r + dir, nc = c + dc;
   if(inBounds(nr, nc) && board[nr][nc] && board[nr][nc][0] === opp){
    moves.push({toR: nr, toC: nc, caps: [[nr, nc]], promo: (nr === promoRow)});
   }
  }
 } else if(type === 'N'){
  for(const [dr, dc] of [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]]){
   addStep(r + dr, c + dc);
  }
 } else if(type === 'K'){
  for(let dr = -1; dr <= 1; dr++){
   for(let dc = -1; dc <= 1; dc++){
    if(dr !== 0 || dc !== 0) addStep(r + dr, c + dc);
   }
  }
 } else {
  const dirs = [];
  if(type === 'R' || type === 'Q') dirs.push([-1,0],[1,0],[0,-1],[0,1]);
  if(type === 'B' || type === 'Q') dirs.push([-1,-1],[-1,1],[1,-1],[1,1]);
  for(const [dr, dc] of dirs){
   let nr = r + dr, nc = c + dc;
   while(addStep(nr, nc)){
    nr += dr; nc += dc;
   }
  }
 }
 return moves;
}

function getChessMoves(board, r, c){
 const p = board[r][c];
 if(!p) return [];
 const side = p[0];
 const raw = getPseudoChessMoves(board, r, c);
 return raw.filter(m => {
  const sim = board.map(row => row.slice());
  sim[r][c] = '';
  for(const [cr, cc] of (m.caps || [])) sim[cr][cc] = '';
  sim[m.toR][m.toC] = m.promo ? (side + 'Q') : p;
  return !isKingInCheck(sim, side);
 });
}

function getCheckersPieceMoves(board, r, c, onlyCaptures = false){
 const p = board[r][c];
 if(!p) return [];
 const side = p[0];
 const isKing = p[1] === 'K';
 const opp = side === 'w' ? 'b' : 'w';
 const promoRow = side === 'w' ? 0 : 7;
 const dirs = isKing ? [[-1,-1],[-1,1],[1,-1],[1,1]] : (side === 'w' ? [[-1,-1],[-1,1]] : [[1,-1],[1,1]]);

 const capMoves = [];
 const stepMoves = [];

 if(!isKing){
  for(const [dr, dc] of dirs){
   const mr = r + dr, mc = c + dc;
   const jr = r + dr * 2, jc = c + dc * 2;
   if(inBounds(jr, jc) && board[mr][mc] && board[mr][mc][0] === opp && !board[jr][jc]){
    capMoves.push({toR: jr, toC: jc, caps: [[mr, mc]], promo: (jr === promoRow)});
   } else if(!onlyCaptures && inBounds(mr, mc) && !board[mr][mc]){
    stepMoves.push({toR: mr, toC: mc, caps: [], promo: (mr === promoRow)});
   }
  }
 } else {
  for(const [dr, dc] of dirs){
   let nr = r + dr, nc = c + dc;
   let metOpp = null;
   while(inBounds(nr, nc)){
    const cell = board[nr][nc];
    if(!cell){
     if(metOpp){
      capMoves.push({toR: nr, toC: nc, caps: [metOpp], promo: false});
     } else if(!onlyCaptures){
      stepMoves.push({toR: nr, toC: nc, caps: [], promo: false});
     }
    } else if(cell[0] === opp && !metOpp){
     metOpp = [nr, nc];
    } else {
     break;
    }
    nr += dr; nc += dc;
   }
  }
 }
 return capMoves.length ? capMoves : (onlyCaptures ? [] : stepMoves);
}

function sideHasAnyCheckersCapture(board, side){
 for(let r = 0; r < 8; r++){
  for(let c = 0; c < 8; c++){
   if(board[r][c] && board[r][c][0] === side){
    const m = getCheckersPieceMoves(board, r, c, true);
    if(m.length > 0) return true;
   }
  }
 }
 return false;
}

function getValidMovesForCell(r, c){
 const p = boardState[r] && boardState[r][c];
 if(!p) return [];
 const side = boardTurn === 0 ? 'w' : 'b';
 if(p[0] !== side) return [];

 if(roomGameType === 'chess'){
  return getChessMoves(boardState, r, c);
 } else {
  if(boardMustContinue && (boardMustContinue.r !== r || boardMustContinue.c !== c)){
   return [];
  }
  const mustCap = !!boardMustContinue || sideHasAnyCheckersCapture(boardState, side);
  return getCheckersPieceMoves(boardState, r, c, mustCap);
 }
}

function renderBoardUI(){
 const grid = $('boardGrid');
 if(!grid || !boardState.length) return;
 grid.innerHTML = '';

 if(roomGameType === 'chess'){
  $('boardGameBadge').textContent = '♟️ หมากรุกสากล (FIDE Rules)';
  $('boardRuleHint').textContent = 'กติกามาตรฐานสากล: เดินสลับตา • กด "หยุดเกม" เพื่อรับเงินจากคะแนนที่ทำได้ • หากกดออกจากห้อง คะแนนรอบนี้จะหายฟรี!';
 } else {
  $('boardGameBadge').textContent = '🔴 หมากฮอส (International Draughts)';
  $('boardRuleHint').textContent = 'กติกามาตรฐานสากล: บังคับกินเมื่อมีตัวกินและกินต่อเนื่องได้ • กด "หยุดเกม" เพื่อรับเงิน • ออกจากห้องคะแนนหายฟรี!';
 }

 const ranks = boardFlip ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
 const files = boardFlip ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
 const fileChars = ['a','b','c','d','e','f','g','h'];

 for(let ri = 0; ri < 8; ri++){
  for(let ci = 0; ci < 8; ci++){
   const r = ranks[ri];
   const c = files[ci];
   const sq = document.createElement('div');
   const isLight = (r + c) % 2 === 0;
   sq.className = 'sq ' + (isLight ? 'light' : 'dark');

   if(boardSelected && boardSelected.r === r && boardSelected.c === c){
    sq.classList.add('selected');
   }
   if(boardLastMove){
    if(boardLastMove.from[0] === r && boardLastMove.from[1] === c) sq.classList.add('last-from');
    if(boardLastMove.to[0] === r && boardLastMove.to[1] === c) sq.classList.add('last-to');
   }

   const mv = boardValidMoves.find(m => m.toR === r && m.toC === c);
   if(mv){
    sq.classList.add(mv.caps && mv.caps.length ? 'valid-capture' : 'valid-move');
   }

   if(ci === 0){
    const rk = document.createElement('span');
    rk.className = 'sq-coord-rank';
    rk.textContent = String(8 - r);
    sq.appendChild(rk);
   }
   if(ri === 7){
    const fl = document.createElement('span');
    fl.className = 'sq-coord-file';
    fl.textContent = fileChars[c];
    sq.appendChild(fl);
   }

   const piece = boardState[r][c];
   if(piece){
    if(roomGameType === 'chess'){
     const wrap = document.createElement('div');
     wrap.className = 'chess-piece';
     wrap.innerHTML = getChessSVG(piece);
     sq.appendChild(wrap);
    } else {
     const disc = document.createElement('div');
     disc.className = 'checker-disc ' + (piece[0] === 'w' ? 'white' : 'black');
     if(piece[1] === 'K'){
      const cr = document.createElement('span');
      cr.className = 'checker-king-crown';
      cr.textContent = '👑';
      disc.appendChild(cr);
     }
     sq.appendChild(disc);
    }
   }

   sq.onclick = () => onBoardSquareClick(r, c);
   grid.appendChild(sq);
  }
 }

 const name1 = playerNames[0] || 'ผู้เล่น 1';
 const name2 = gameMode === 'ai' ? 'AI' : (playerNames[1] || 'ผู้เล่น 2');
 $('boardP1Name').textContent = (myRole === 0 ? name1 + ' (คุณ • ขาว)' : name1 + ' (ฝ่ายขาว)');
 $('boardP2Name').textContent = (myRole === 1 ? name2 + ' (คุณ • ดำ)' : name2 + ' (ฝ่ายดำ)');
 $('boardScore1').textContent = boardCaptured[0].length;
 $('boardScore2').textContent = boardCaptured[1].length;

 $('boardCardP1').classList.toggle('active-turn', boardTurn === 0 && boardWinner === null);
 $('boardCardP2').classList.toggle('active-turn', boardTurn === 1 && boardWinner === null);

 const turnEl = $('boardTurn');
 if(boardWinner !== null){
  const winName = boardWinner === 0 ? name1 : name2;
  turnEl.textContent = '🏆 ' + winName + ' จบเกม!';
  turnEl.style.borderColor = '#4cd192';
 } else {
  const myT = isMyBoardTurn();
  turnEl.textContent = myT ? 'ตาของคุณ! (เลือกเดินหมาก)' : (gameMode === 'ai' ? 'ตาของ AI กำลังคิด...' : 'รอ ' + (boardTurn === 0 ? name1 : name2) + '...');
  turnEl.style.borderColor = myT ? '#e2bd68' : '#3c4f46';
 }

 const fmtCap = arr => arr.length ? arr.map(x => roomGameType === 'chess' ? (CHESS_PIECE_NAMES[x[1]] || x) : (x[1]==='K'?'ฮอส':'เบี้ย')).join(', ') : '-';
 $('capByWhite').textContent = fmtCap(boardCaptured[0]);
 $('capByBlack').textContent = fmtCap(boardCaptured[1]);
}

async function onBoardSquareClick(r, c){
 ensureAudio();
 if(!isMyBoardTurn()) return;

 const side = boardTurn === 0 ? 'w' : 'b';
 const clickedMove = boardValidMoves.find(m => m.toR === r && m.toC === c);

 if(clickedMove && boardSelected){
  await executeBoardMove(boardSelected.r, boardSelected.c, clickedMove, false);
  return;
 }

 const cell = boardState[r][c];
 if(cell && cell[0] === side){
  if(boardMustContinue && (boardMustContinue.r !== r || boardMustContinue.c !== c)){
   sayBoard('ต้องใช้หมากตัวเดิมกินต่อให้จบ!');
   return;
  }
  boardSelected = {r, c};
  boardValidMoves = getValidMovesForCell(r, c);
  renderBoardUI();
 } else {
  if(!boardMustContinue){
   boardSelected = null;
   boardValidMoves = [];
   renderBoardUI();
  }
 }
}

async function executeBoardMove(fromR, fromC, moveObj, isAiMove = false){
 const piece = boardState[fromR][fromC];
 if(!piece) return;
 const moverSide = boardTurn;
 const isCapture = moveObj.caps && moveObj.caps.length > 0;

 boardState[fromR][fromC] = '';
 if(isCapture){
  for(const [cr, cc] of moveObj.caps){
   const capPiece = boardState[cr][cc];
   if(capPiece) boardCaptured[moverSide].push(capPiece);
   boardState[cr][cc] = '';
  }
 }

 let placedPiece = piece;
 if(moveObj.promo){
  placedPiece = piece[0] + (roomGameType === 'chess' ? 'Q' : 'K');
 }
 boardState[moveObj.toR][moveObj.toC] = placedPiece;
 boardLastMove = {from: [fromR, fromC], to: [moveObj.toR, moveObj.toC]};

 let canJumpAgain = false;
 if(roomGameType === 'checkers' && isCapture && !moveObj.promo){
  const moreCaps = getCheckersPieceMoves(boardState, moveObj.toR, moveObj.toC, true);
  if(moreCaps.length > 0){
   canJumpAgain = true;
   boardMustContinue = {r: moveObj.toR, c: moveObj.toC};
   boardSelected = {r: moveObj.toR, c: moveObj.toC};
   boardValidMoves = moreCaps;
  }
 }

 if(!canJumpAgain){
  boardMustContinue = null;
  boardSelected = null;
  boardValidMoves = [];
  boardTurn = 1 - boardTurn;
 }

 let msgText = canJumpAgain ? 'กินได้อีก! ต้องเดินกินต่อทันที' : (boardTurn === 0 ? 'ตาของฝ่ายขาว' : 'ตาของฝ่ายดำ');
 let wonNow = false;
 if(roomGameType === 'chess'){
  const oppKing = (moverSide === 0 ? 'bK' : 'wK');
  const kingAlive = boardState.some(row => row.includes(oppKing));
  const nextSide = boardTurn === 0 ? 'w' : 'b';
  let nextHasMove = false;
  for(let rr = 0; rr < 8 && !nextHasMove; rr++){
   for(let cc = 0; cc < 8 && !nextHasMove; cc++){
    if(boardState[rr][cc] && boardState[rr][cc][0] === nextSide){
     if(getChessMoves(boardState, rr, cc).length > 0) nextHasMove = true;
    }
   }
  }
  const wName = moverSide === 0 ? (playerNames[0] || 'ฝ่ายขาว') : (gameMode === 'ai' ? 'AI' : (playerNames[1] || 'ฝ่ายดำ'));
  if(!kingAlive){
   boardWinner = moverSide;
   wonNow = true;
   msgText = '🏆 จบเกม! ' + wName + ' กินคิงและชนะ!';
  } else if(!nextHasMove){
   const inChk = isKingInCheck(boardState, nextSide);
   if(inChk){
    boardWinner = moverSide;
    wonNow = true;
    msgText = '🏆 รุกฆาต (Checkmate)! ' + wName + ' เป็นผู้ชนะตามกติกามาตรฐานสากล!';
   } else {
    msgText = '🤝 เสมอกันตามกติกา (Stalemate)! ไม่มีตาเดินถูกกติกา';
   }
  } else if(isKingInCheck(boardState, nextSide)){
   msgText = '⚠️ รุกคิง! ' + (nextSide === 'w' ? 'ฝ่ายขาว' : 'ฝ่ายดำ') + ' ต้องแก้รุก';
  }
 } else {
  const nextSide = boardTurn === 0 ? 'w' : 'b';
  let hasPiece = false, hasMove = false;
  for(let rr = 0; rr < 8; rr++){
   for(let cc = 0; cc < 8; cc++){
    if(boardState[rr][cc] && boardState[rr][cc][0] === nextSide){
     hasPiece = true;
     const mvs = getCheckersPieceMoves(boardState, rr, cc, false);
     if(mvs.length > 0) hasMove = true;
    }
   }
  }
  if(!hasPiece || !hasMove){
   boardWinner = moverSide;
   wonNow = true;
   const wName = moverSide === 0 ? (playerNames[0] || 'ฝ่ายขาว') : (gameMode === 'ai' ? 'AI' : (playerNames[1] || 'ฝ่ายดำ'));
   msgText = '🏆 จบเกม! ' + wName + ' เป็นฝ่ายชนะ!';
  }
 }

 playBoardMoveSFX(isCapture, !!moveObj.promo, wonNow);
 sayBoard(msgText);
 renderBoardUI();

 if(roomCode){
  stateVersion++;
  await api('/api/board/move', {
   code: roomCode,
   playerId,
   version: stateVersion,
   board: boardState,
   boardTurn,
   boardLastMove,
   boardCaptured,
   boardWinner,
   boardMustContinue,
   message: msgText
  });
 }

 if(gameMode === 'ai' && boardTurn === 1 && boardWinner === null){
  clearTimeout(aiTimeout);
  aiTimeout = setTimeout(aiBoardPlay, 520);
 } else if(proAutoEnabled && isMyBoardTurn() && boardWinner === null){
  scheduleProAutoTick(320);
 }
}

function aiBoardPlay(){
 if(gameMode !== 'ai' || boardTurn !== 1 || boardWinner !== null) return;
 const allMoves = [];
 const mustCap = !!boardMustContinue || (roomGameType === 'checkers' && sideHasAnyCheckersCapture(boardState, 'b'));

 for(let r = 0; r < 8; r++){
  for(let c = 0; c < 8; c++){
   if(boardMustContinue && (boardMustContinue.r !== r || boardMustContinue.c !== c)) continue;
   const p = boardState[r][c];
   if(p && p[0] === 'b'){
    const mvs = roomGameType === 'chess'
     ? getChessMoves(boardState, r, c)
     : getCheckersPieceMoves(boardState, r, c, mustCap);
    for(const m of mvs){
     allMoves.push({fromR: r, fromC: c, move: m});
    }
   }
  }
 }
 if(!allMoves.length){
  boardWinner = 0;
  sayBoard('🏆 AI ไม่มีตาเดินแล้ว คุณชนะ!');
  renderBoardUI();
  return;
 }

 const pieceVal = {P: 10, N: 32, B: 33, R: 50, Q: 90, K: 900, M: 20};
 let bestScore = -9999;
 let bestChoices = [];
 for(const item of allMoves){
  let sc = Math.random() * 6;
  if(item.move.caps && item.move.caps.length){
   for(const [cr, cc] of item.move.caps){
    const cp = boardState[cr][cc];
    sc += (cp ? (pieceVal[cp[1]] || 25) : 25) * 2;
   }
  }
  if(item.move.promo) sc += 40;
  if(sc > bestScore){
   bestScore = sc;
   bestChoices = [item];
  } else if(Math.abs(sc - bestScore) < 3){
   bestChoices.push(item);
  }
 }
 const chosen = bestChoices[Math.floor(Math.random() * bestChoices.length)];
 executeBoardMove(chosen.fromR, chosen.fromC, chosen.move, true);
}

const boardStageEl = $('boardStageWrap');
const btnBoardFs = $('btnBoardFullscreen');

function setBoardFullscreenUI(active){
 isBoardExpanded = active;
 boardStageEl.classList.toggle('is-fullscreen', active);
 btnBoardFs.innerHTML = active ? '✕ ย่อหน้าจอ' : '⛶ ขยายเต็มจอ';
 document.body.style.overflow = active ? 'hidden' : '';
}

btnBoardFs.onclick = async () => {
 ensureAudio();
 if(!isBoardExpanded){
  setBoardFullscreenUI(true);
  try {
   if(boardStageEl.requestFullscreen) await boardStageEl.requestFullscreen();
   else if(boardStageEl.webkitRequestFullscreen) await boardStageEl.webkitRequestFullscreen();
  } catch(e){}
 } else {
  setBoardFullscreenUI(false);
  try {
   if(document.fullscreenElement) await document.exitFullscreen();
   else if(document.webkitExitFullscreen) await document.webkitExitFullscreen();
  } catch(e){}
 }
};

$('btnBoardReset').onclick = async () => {
 if(!roomCode) return;
 matchSettled = false;
 const res = await api('/api/board/reset', {code: roomCode, playerId});
 if(res.ok){
  applyServerState(res.room);
  if(proAutoEnabled) scheduleProAutoTick(350);
 }
};
$('btnBoardFlip').onclick = () => {
 boardFlip = !boardFlip;
 renderBoardUI();
};
$('btnBoardSound').onclick = () => {
 sound = !sound;
 const label = 'เสียง: ' + (sound ? 'เปิด' : 'ปิด');
 $('sound').textContent = label;
 $('btnBoardSound').textContent = label;
 if(sound) ensureAudio();
};
$('btnBoardLeave').onclick = () => leaveRoom(false);

function setPowerValue(val){
 power = Math.max(10, Math.min(100, Math.round(val)));
 $('power').value = power;
 $('pullPowerVal').textContent = power + '%';
 $('aimPowerHudVal').textContent = power + '%';
}

const pullPad = $('pullPowerPad');
let pullDragState = null;

pullPad.addEventListener('pointerdown', e => {
 ensureAudio();
 if(!isMyTurnNow() || moving) return;
 pullDragState = {
  startX: e.clientX,
  startY: e.clientY,
  startPower: power
 };
 pullPad.classList.add('pulling');
 pullPad.setPointerCapture(e.pointerId);
 syncAimPowerHud();
 e.preventDefault();
});

pullPad.addEventListener('pointermove', e => {
 if(!pullDragState) return;
 const forwardUpDelta = (pullDragState.startY - e.clientY) * 0.65;
 setPowerValue(pullDragState.startPower + forwardUpDelta);
});

pullPad.addEventListener('pointerup', () => {
 if(!pullDragState) return;
 pullDragState = null;
 pullPad.classList.remove('pulling');
 syncAimPowerHud();
});

pullPad.addEventListener('pointercancel', () => {
 if(!pullDragState) return;
 pullDragState = null;
 pullPad.classList.remove('pulling');
 syncAimPowerHud();
});

function getRailPointAtAngle(ang){
 const cx = table.x + table.w * 0.5;
 const cy = table.y + table.h * 0.5;
 return {
  x: cx + Math.cos(ang) * railRadiusX,
  y: cy + Math.sin(ang) * railRadiusY,
  z: railHeight
 };
}

function updateCameraStance(dt){
 const myTurn = isMyTurnNow();
 const c = cue();
 const isFreeOrbiting = (drag && drag.mode === 'orbit360') || !!globalOrbitDrag;

 if(moving || !myTurn || !c || isFreeOrbiting){
  if(stancePhase !== 'rail_spectate'){
   stancePhase = 'rail_spectate';
   stanceProgress = 0;
  }
  const railPt = getRailPointAtAngle(railOrbitAngle);
  const lerpK = isFreeOrbiting ? Math.min(1, dt * 28) : Math.min(1, dt * 4.5);
  camPos.x += (railPt.x - camPos.x) * lerpK;
  camPos.y += (railPt.y - camPos.y) * lerpK;
  camPos.z += (railPt.z - camPos.z) * lerpK;

  const focusX = table.x + table.w * 0.5;
  const focusY = table.y + table.h * 0.5;
  const targetYaw = Math.atan2(focusY - camPos.y, focusX - camPos.x);
  let diffYaw = targetYaw - camYaw;
  while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
  while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
  camYaw += diffYaw * lerpK;
  camPitch += (0.44 - camPitch) * lerpK;
  return;
 }

 if(stancePhase === 'rail_spectate'){
  stancePhase = 'walking_to_spot';
  stanceProgress = 0;
  shotStartCam = {x: camPos.x, y: camPos.y, z: camPos.z, yaw: camYaw, pitch: camPitch};
 }

 const cueApproachX = c.x - Math.cos(aimAngle) * 245;
 const cueApproachY = c.y - Math.sin(aimAngle) * 245;
 const cueLowZ = 115;

 if(stancePhase === 'walking_to_spot'){
  stanceProgress = Math.min(1, stanceProgress + dt * 2.4);
  const ease = 1 - Math.pow(1 - stanceProgress, 3);
  const start = shotStartCam || camPos;
  camPos.x = start.x + (cueApproachX - start.x) * ease;
  camPos.y = start.y + (cueApproachY - start.y) * ease;
  camPos.z = start.z + (195 - start.z) * ease;

  let diffYaw = aimAngle - camYaw;
  while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
  while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
  camYaw += diffYaw * Math.min(1, dt * 10);
  camPitch += (0.35 - camPitch) * Math.min(1, dt * 8);

  if(stanceProgress >= 1){
   stancePhase = 'bending_to_cue';
   stanceProgress = 0;
  }
 } else if(stancePhase === 'bending_to_cue'){
  stanceProgress = Math.min(1, stanceProgress + dt * 3.0);
  const ease = 1 - Math.pow(1 - stanceProgress, 2.5);
  camPos.x += (cueApproachX - camPos.x) * Math.min(1, dt * 18);
  camPos.y += (cueApproachY - camPos.y) * Math.min(1, dt * 18);
  camPos.z = 195 + (cueLowZ - 195) * ease;

  let diffYaw = aimAngle - camYaw;
  while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
  while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
  camYaw += diffYaw * Math.min(1, dt * 18);
  camPitch = 0.35 + (0.24 - 0.35) * ease;
 }
}

function updateChalkUI(){
 chalkLevel = Math.max(0, Math.min(100, chalkLevel));
 const pctTxt = Math.round(chalkLevel) + '%';
 $('chalkBar').style.width = chalkLevel + '%';
 $('chalkPct').textContent = pctTxt;
 $('fsChalkPct').textContent = pctTxt;
 if(chalkLevel < 25){
  $('chalkBar').style.background = 'linear-gradient(90deg,#d9534f,#ff8a80)';
 } else if(chalkLevel < 55){
  $('chalkBar').style.background = 'linear-gradient(90deg,#e2bd68,#ffe082)';
 } else {
  $('chalkBar').style.background = 'linear-gradient(90deg,#2c82c9,#68c9ff)';
 }
}

function triggerChalkAction(){
 ensureAudio();
 chalkLevel = 100;
 chalkAnim = 1.0;
 updateChalkUI();
 playChalkSFX();
 say('ฝนหัวไม้คิวเรียบร้อย • หัวคิวคมกริบ แทงแม่นยำ 100%');
}

$('btnChalk').onclick = triggerChalkAction;
$('fsBtnChalk').onclick = triggerChalkAction;

$('btnToggleCam').onclick = () => {
 viewMode = (viewMode === 'cue3d') ? 'top2d' : 'cue3d';
 const btn = $('btnToggleCam');
 if(viewMode === 'cue3d'){
  btn.textContent = '🎱 มุมมอง: ขอบโต๊ะ 3D';
  btn.classList.add('cue-active');
  say('มุมมองขอบโต๊ะ 3D • ลากเลื่อนดูรอบโต๊ะ 360° ได้ทุกจุดบนหน้าจอหลังยิงเสร็จ • ตอนยิงลากเล็งแล้วพุ่งตรงตามเส้นช่วยเล็ง');
 } else {
  btn.textContent = '📐 มุมมอง: มุมสูง 2D';
  btn.classList.remove('cue-active');
  say('มุมมองสูง 2D • ลากหมุนเล็งรอบทิศ 360° ได้ทันทีและแทงพุ่งตรงตามเส้นช่วยเล็ง');
 }
};

const stageEl = $('tableStage');
const btnFs = $('btnFullscreen');

function setFullscreenUI(active){
 isExpanded = active;
 stageEl.classList.toggle('is-fullscreen', active);
 btnFs.innerHTML = active ? '✕ ย่อหน้าจอ' : '⛶ ขยายเต็มจอ';
 document.body.style.overflow = active ? 'hidden' : '';
}

btnFs.onclick = async () => {
 ensureAudio();
 if(!isExpanded){
  setFullscreenUI(true);
  try {
   if(stageEl.requestFullscreen) await stageEl.requestFullscreen();
   else if(stageEl.webkitRequestFullscreen) await stageEl.webkitRequestFullscreen();
  } catch(e){}
 } else {
  setFullscreenUI(false);
  try {
   if(document.fullscreenElement) await document.exitFullscreen();
   else if(document.webkitExitFullscreen) await document.webkitExitFullscreen();
  } catch(e){}
 }
};

document.addEventListener('fullscreenchange', () => {
 if(!document.fullscreenElement){
  if(isExpanded) setFullscreenUI(false);
  if(isBoardExpanded) setBoardFullscreenUI(false);
 }
});

function showScreen(name){
 ['authScreen', 'lobbyScreen', 'waitScreen', 'gameScreen', 'boardGameScreen'].forEach(s => $(s).classList.add('hidden'));
 $(name).classList.remove('hidden');

 const showVaultBar = (name === 'lobbyScreen') && !!currentUser;
 $('vaultBottomBar').classList.toggle('hidden', !showVaultBar);

 const inRoom = (name === 'waitScreen' || name === 'gameScreen' || name === 'boardGameScreen') && !!roomCode;
 if(!inRoom){
  setChatOpen(false);
  $('centerChatPopup').classList.add('hidden');
 } else {
  attachChatDrawerToActiveStage();
 }
 if(name === 'gameScreen' || name === 'boardGameScreen'){
  $('headerRoomInfo').classList.remove('hidden');
  $('topRoomCode').textContent = 'ห้อง: ' + roomCode;
  if(proAutoEnabled) scheduleProAutoTick(400);
 } else {
  clearTimeout(proAutoTimer);
  $('headerRoomInfo').classList.add('hidden');
  if(isExpanded) setFullscreenUI(false);
  if(isBoardExpanded) setBoardFullscreenUI(false);
 }
 syncAimPowerHud();
}

function openActiveGameScreen(){
 if(roomGameType === 'chess' || roomGameType === 'checkers'){
  showScreen('boardGameScreen');
  renderBoardUI();
 } else {
  showScreen('gameScreen');
 }
 updateProButtonsUI();
 attachChatDrawerToActiveStage();
}

async function api(path, payload = null){
 const headers = {'Content-Type': 'application/json'};
 if(authToken) headers['Authorization'] = 'Bearer ' + authToken;
 const opts = payload ? {
  method: 'POST',
  headers,
  body: JSON.stringify(payload)
 } : {method: 'GET', headers};
 const res = await fetch(path, opts);
 return await res.json();
}

const GAME_TYPE_LABELS = {
 snooker: 'สนุกเกอร์',
 chess: 'หมากรุกสากล',
 checkers: 'หมากฮอส'
};

$('btnCreateRoom').onclick = async () => {
 ensureAudio();
 if(!currentUser){ showScreen('authScreen'); return; }
 $('lobbyError').textContent = '';
 rule = $('lobbyRule').value;
 roomGameType = selectedLobbyGameType;
 try {
  const res = await api('/api/create', {
   playerId,
   displayName: currentUser.display_name,
   gameType: roomGameType,
   rule,
   token: authToken
  });
  if(res.ok){
   roomCode = res.code;
   myRole = 0;
   matchSettled = false;
   boardFlip = false;
   playerNames = res.room.playerNames || [currentUser.display_name, 'ผู้เล่น 2'];
   resetChatState();
   const gLabel = GAME_TYPE_LABELS[roomGameType] || 'เกม';
   $('chatRoomTitle').textContent = 'แชท' + gLabel + ' #' + roomCode;
   $('waitGameTitle').textContent = 'รหัสห้อง' + gLabel + 'ของคุณ';
   $('displayRoomCode').textContent = roomCode;
   $('waitStatus').textContent = 'กำลังรอผู้เล่นคนที่ 2... (1/2)';
   $('btnStartFriend').classList.add('hidden');
   showScreen('waitScreen');
   startPolling();
  }
 } catch(e){ $('lobbyError').textContent = 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'; }
};

$('btnJoinRoom').onclick = async () => {
 ensureAudio();
 if(!currentUser){ showScreen('authScreen'); return; }
 const code = $('inputRoomCode').value.trim().toUpperCase();
 if(code.length !== 3){
  $('lobbyError').textContent = 'กรุณาใส่รหัสห้องให้ครบ 3 ตัวอักษร/ตัวเลข';
  return;
 }
 $('lobbyError').textContent = '';
 try {
  const res = await api('/api/join', {
   code,
   playerId,
   displayName: currentUser.display_name,
   token: authToken
  });
  if(res.ok){
   roomCode = code;
   myRole = 1;
   matchSettled = false;
   roomGameType = res.room.gameType || 'snooker';
   boardFlip = (myRole === 1);
   resetChatState();
   const gLabel = GAME_TYPE_LABELS[roomGameType] || 'เกม';
   $('chatRoomTitle').textContent = 'แชท' + gLabel + ' #' + roomCode;
   applyServerState(res.room);
   if(res.room.messages){
    res.room.messages.forEach(m => {
     lastChatId = Math.max(lastChatId, m.id);
     appendChatMessage(m);
    });
   }
   openActiveGameScreen();
   startPolling();
  } else {
   $('lobbyError').textContent = res.error || 'ไม่พบห้องนี้';
  }
 } catch(e){ $('lobbyError').textContent = 'เกิดข้อผิดพลาดในการเข้าห้อง'; }
};

$('btnPlayAI').onclick = async () => {
 ensureAudio();
 aiDifficulty = $('waitAiDiff').value;
 const res = await api('/api/start_ai', {code: roomCode, playerId, difficulty: aiDifficulty});
 if(res.ok){
  boardFlip = false;
  applyServerState(res.room);
  openActiveGameScreen();
 }
};

$('btnStartFriend').onclick = async () => {
 ensureAudio();
 const res = await api('/api/start_game', {code: roomCode, playerId});
 if(res.ok){
  boardFlip = (myRole === 1);
  applyServerState(res.room);
  openActiveGameScreen();
 }
};

function leaveRoom(skipConfirm = false){
 const inActivePlay = !!roomCode && (!$('gameScreen').classList.contains('hidden') || !$('boardGameScreen').classList.contains('hidden')) && !matchSettled;
 if(inActivePlay && !skipConfirm){
  if(!confirm('⚠️ หากกดออกจากห้องตอนนี้ คะแนนที่ยังไม่ได้กด "หยุดเกม" จะหายฟรีและไม่ได้เงิน! ยืนยันออกจากห้องหรือไม่?')){
   return;
  }
 }
 stopPolling();
 clearTimeout(aiTimeout);
 clearTimeout(proAutoTimer);
 roomCode = null;
 moving = false;
 matchSettled = false;
 isActivelyTouchingShot = false;
 drag = null;
 globalOrbitDrag = null;
 pullDragState = null;
 boardSelected = null;
 boardValidMoves = [];
 syncAimPowerHud();
 resetChatState();
 if(isExpanded) setFullscreenUI(false);
 if(isBoardExpanded) setBoardFullscreenUI(false);
 showScreen(currentUser ? 'lobbyScreen' : 'authScreen');
}
$('btnLeaveWait').onclick = () => leaveRoom(true);
$('leaveGame').onclick = () => leaveRoom(false);

function startPolling(){
 stopPolling();
 pollTimer = setInterval(syncTick, 180);
}
function stopPolling(){
 if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
}

async function syncTick(){
 if(!roomCode || isSyncing) return;
 isSyncing = true;
 try {
  const isMyTurn = (roomGameType === 'snooker') && (player === myRole) && !moving && (gameMode === 'online' || myRole === 0);
  const c = cue();
  const currentAimPt = c ? {
   x: c.x + Math.cos(aimAngle) * 250,
   y: c.y + Math.sin(aimAngle) * 250
  } : aim;

  const res = await api('/api/sync', {
   code: roomCode,
   playerId,
   lastChatId,
   aim: isMyTurn ? currentAimPt : null
  });
  if(!res.ok) return;
  const r = res.room;
  roomGameType = r.gameType || roomGameType;
  if(Array.isArray(r.playerNames)) playerNames = r.playerNames;

  if(Array.isArray(res.newMessages) && res.newMessages.length > 0){
   for(const m of res.newMessages){
    lastChatId = Math.max(lastChatId, m.id);
    appendChatMessage(m);
   }
  }

  if(!$('waitScreen').classList.contains('hidden')){
   if(r.status === 'playing'){
    boardFlip = (myRole === 1 && r.mode === 'online');
    applyServerState(r);
    openActiveGameScreen();
    return;
   }
   if(r.players.length >= 2){
    const friendName = (r.playerNames && r.playerNames[1]) ? r.playerNames[1] : 'ผู้เล่น 2';
    $('waitStatus').textContent = 'คุณ ' + friendName + ' เข้าห้องแล้ว! (2/2) พร้อมเริ่มเกม';
    $('waitStatus').style.background = '#1f5e3b';
    $('btnStartFriend').classList.remove('hidden');
   } else {
    $('waitStatus').textContent = 'กำลังรอผู้เล่นคนที่ 2... (1/2)';
    $('btnStartFriend').classList.add('hidden');
   }
   return;
  }

  if(roomGameType === 'chess' || roomGameType === 'checkers'){
   if(r.version > stateVersion){
    applyServerState(r);
    if(proAutoEnabled && isMyBoardTurn() && boardWinner === null){
     scheduleProAutoTick(280);
    }
   }
   return;
  }

  remoteAim = (r.remoteAim && player !== myRole) ? r.remoteAim : null;

  if(r.shotSeq > lastShotSeq && r.lastShot){
   lastShotSeq = r.shotSeq;
   const s = r.lastShot;
   if(s.ballsBefore) balls = JSON.parse(JSON.stringify(s.ballsBefore));
   player = s.player;
   onRed = s.onRed;
   targetColor = s.targetColor;
   executePhysicsShot(s.dx, s.dy, s.power, true);
  } else if(!moving && r.version > stateVersion){
   applyServerState(r);
   if(proAutoEnabled && isMyTurnNow() && !matchSettled){
    scheduleProAutoTick(320);
   }
  }
 } catch(e){} finally {
  isSyncing = false;
 }
}

function applyServerState(r){
 stateVersion = r.version || 0;
 lastShotSeq = r.shotSeq || 0;
 roomGameType = r.gameType || 'snooker';
 gameMode = r.mode || 'online';
 aiDifficulty = r.aiDifficulty || 'medium';
 rule = r.rule || '6';
 if(Array.isArray(r.playerNames)) playerNames = r.playerNames;

 if(roomGameType === 'chess' || roomGameType === 'checkers'){
  const prevTurn = boardTurn;
  boardState = JSON.parse(JSON.stringify(r.board || []));
  boardTurn = r.boardTurn ?? 0;
  boardLastMove = r.boardLastMove || null;
  boardCaptured = r.boardCaptured || [[], []];
  boardWinner = r.boardWinner ?? null;
  boardMustContinue = r.boardMustContinue || null;
  boardSelected = null;
  boardValidMoves = [];
  if(prevTurn !== boardTurn && boardLastMove){
   playBoardMoveSFX(false, false, boardWinner !== null);
  }
  if(r.message) sayBoard(r.message);
  renderBoardUI();
  updateProButtonsUI();
  return;
 }

 balls = JSON.parse(JSON.stringify(r.balls));
 scores = r.scores.slice();
 player = r.turn;
 onRed = r.onRed;
 targetColor = r.targetColor;
 stats = Object.assign({shots:0, pots:0, fouls:0}, r.stats);
 moving = false;
 if(r.message) say(r.message);
 updateUI();
 updateProButtonsUI();
}

async function pushStateToServer(extra = {}){
 if(!roomCode) return;
 stateVersion++;
 await api('/api/update', Object.assign({
  code: roomCode,
  playerId,
  version: stateVersion,
  balls,
  scores,
  turn: player,
  onRed,
  targetColor,
  stats,
  message: $('message').textContent
 }, extra));
}

function updateUI(){
 const name1 = playerNames[0] || 'ผู้เล่น 1';
 const name2 = playerNames[1] || 'ผู้เล่น 2';
 const p1Title = myRole === 0 ? name1 + ' (คุณ)' : name1;
 const p2Title = gameMode === 'ai'
  ? 'AI (' + (aiDifficulty==='easy'?'ง่าย':aiDifficulty==='medium'?'ปานกลาง':'ยาก') + ')'
  : (myRole === 1 ? name2 + ' (คุณ)' : name2);

 $('score1').textContent = scores[0];
 $('score2').textContent = scores[1];
 $('fsScore1').textContent = scores[0];
 $('fsScore2').textContent = scores[1];
 $('p1name').textContent = p1Title;
 $('p2name').textContent = p2Title;
 $('fsP1Label').textContent = name1;
 $('fsP2Label').textContent = gameMode === 'ai' ? 'AI' : name2;

 const myTurn = isMyTurnNow();
 const opponentName = gameMode === 'ai' ? 'AI' : (myRole === 0 ? name2 : name1);
 const turnTxt = myTurn ? 'ตาของคุณ!' : (gameMode === 'ai' ? 'ตาของ AI...' : 'ตาของ ' + opponentName + '...');
 $('turn').textContent = myTurn ? 'ตาของคุณ! (เล็งและแทง)' : (gameMode === 'ai' ? 'ตาของ AI กำลังคิด...' : 'รอ ' + opponentName + ' แทง...');
 $('fsTurn').textContent = turnTxt;
 $('turn').style.borderColor = myTurn ? '#e2bd68' : '#3c4f46';

 $('cardP1').classList.toggle('active-turn', player === 0);
 $('cardP2').classList.toggle('active-turn', player === 1);
 $('fsCardP1').classList.toggle('fs-active', player === 0);
 $('fsCardP2').classList.toggle('fs-active', player === 1);

 $('shots').textContent = stats.shots;
 $('pots').textContent = stats.pots;
 $('fouls').textContent = stats.fouls;
 updateChalkUI();
 syncAimPowerHud();
}

function cue(){ return balls.find(b => b.color === 'white' && b.active); }
function speed(b){ return Math.hypot(b.vx, b.vy); }
function anyMoving(){ return balls.some(b => b.active && speed(b) > 1.2); }

function onBallEnteredPocket(b){
 b.active = false;
 b.vx = 0;
 b.vy = 0;
 playPocketDropSFX();

 if(b.color === 'white'){
  say('ลูกขาวลงหลุม! (ฟาวล์)');
  return;
 }

 potted.push(b.color);
 stats.pots++;

 const pts = values[b.color] || 1;
 const shooterIdx = player;
 scores[shooterIdx] = Number(scores[shooterIdx] || 0) + pts;
 const estCash = (scores[shooterIdx] / 2.0) * 10000.0;
 const shooterLabel = shooterIdx === 0 ? (playerNames[0] || 'ผู้เล่น 1') : (gameMode === 'ai' ? 'AI' : (playerNames[1] || 'ผู้เล่น 2'));
 say('🎯 ' + shooterLabel + ' แทงลง (' + b.color + ') +' + pts + ' แต้ม! (รวม ' + scores[shooterIdx] + ' แต้ม • กด "หยุดเกม" เพื่อรับ ' + fmtMoney(estCash) + ' บาท)');

 updateUI();
}

function onlyWhiteLeftOnTable(){
 const activeBalls = balls.filter(b => b.active);
 if(!activeBalls.length) return true;
 return activeBalls.every(b => b.color === 'white');
}

async function settleMatchWhenCleared(){
 if(matchSettled || rule === 'practice') return;
 matchSettled = true;

 const p1Pts = Number(scores[0] || 0);
 const p2Pts = Number(scores[1] || 0);
 const p1Money = (p1Pts / 2.0) * 10000.0;
 const p2Money = (p2Pts / 2.0) * 10000.0;

 const name1 = playerNames[0] || 'ผู้เล่น 1';
 const name2 = gameMode === 'ai' ? 'AI' : (playerNames[1] || 'ผู้เล่น 2');
 const winnerLabel = p1Pts > p2Pts ? name1 : (p2Pts > p1Pts ? name2 : 'เสมอ');

 const summaryMsg = 'ลูกหมดโต๊ะเหลือแค่ลูกขาว! ผู้ชนะ: ' + winnerLabel + ' • ' + name1 + ' ได้ ' + fmtMoney(p1Money) + ' บาท (' + p1Pts + ' คะแนน) • ' + name2 + ' ได้ ' + fmtMoney(p2Money) + ' บาท (' + p2Pts + ' คะแนน)';
 say(summaryMsg);

 if(currentUser){
  const myPts = (myRole === 0) ? p1Pts : p2Pts;
  try {
   const res = await api('/api/claim_points', {
    token: authToken,
    points: myPts,
    roomCode
   });
   if(res.ok){
    updateBalanceUI(res.balance);
   }
  } catch(e){}
 }
}

function collisions(){
 const active = balls.filter(b => b.active);
 for(let i = 0; i < active.length; i++){
  for(let j = i + 1; j < active.length; j++){
   let a = active[i], b = active[j], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
   if(d < .001 || d >= R * 2) continue;
   let nx = dx / d, ny = dy / d, over = R * 2 - d;
   a.x -= nx * over * .5; a.y -= ny * over * .5;
   b.x += nx * over * .5; b.y += ny * over * .5;
   let rel = (b.vx - a.vx) * nx + (b.vy - a.vy) * ny;
   if(rel < 0){
    let imp = -(1 + .95) * rel / 2;
    a.vx -= imp * nx; a.vy -= imp * ny;
    b.vx += imp * nx; b.vy += imp * ny;
    if(a.color === 'white' && firstHit === null) firstHit = b.color;
    if(b.color === 'white' && firstHit === null) firstHit = a.color;
    playBallHitSFX(Math.min(1, Math.abs(rel) / 650));
   }
  }
 }
}

function isNearPocketMouth(x, y){
 return pockets.some(([px, py]) => Math.hypot(x - px, y - py) < 42);
}

function physics(dt){
 const subSteps = 3;
 const step = Math.min(dt, 0.025) / subSteps;
 for(let sIdx = 0; sIdx < subSteps; sIdx++){
  for(const b of balls){
   if(!b.active) continue;
   let s = speed(b);
   if(s > 0.35){
    b.x += b.vx * step; b.y += b.vy * step;
    let ns = Math.max(0, s - roll * step);
    if(ns < 2.2) ns = 0;
    b.vx = s > 0 ? (b.vx * (ns / s)) : 0;
    b.vy = s > 0 ? (b.vy * (ns / s)) : 0;
   } else {
    b.vx = 0; b.vy = 0;
   }

   let dropped = false;
   for(const [px, py] of pockets){
    if(Math.hypot(b.x - px, b.y - py) <= POCKET_CAPTURE_RADIUS){
     onBallEnteredPocket(b);
     dropped = true;
     break;
    }
   }
   if(dropped) continue;

   for(const [px, py] of pockets){
    const dPocket = Math.hypot(b.x - px, b.y - py);
    if(dPocket < 39 && dPocket > POCKET_CAPTURE_RADIUS){
     b.vx += ((px - b.x) / dPocket) * 260 * step;
     b.vy += ((py - b.y) / dPocket) * 260 * step;
    }
   }

   if(!isNearPocketMouth(b.x, b.y)){
    if(b.x < table.x + R){
     const impact = Math.abs(b.vx) / 700;
     b.x = table.x + R; b.vx = Math.abs(b.vx) * .82;
     if(impact > 0.12) playRailHitSFX(impact);
    }
    if(b.x > table.x + table.w - R){
     const impact = Math.abs(b.vx) / 700;
     b.x = table.x + table.w - R; b.vx = -Math.abs(b.vx) * .82;
     if(impact > 0.12) playRailHitSFX(impact);
    }
    if(b.y < table.y + R){
     const impact = Math.abs(b.vy) / 700;
     b.y = table.y + R; b.vy = Math.abs(b.vy) * .82;
     if(impact > 0.12) playRailHitSFX(impact);
    }
    if(b.y > table.y + table.h - R){
     const impact = Math.abs(b.vy) / 700;
     b.y = table.y + table.h - R; b.vy = -Math.abs(b.vy) * .82;
     if(impact > 0.12) playRailHitSFX(impact);
    }
   } else {
    b.x = Math.max(table.x - 12, Math.min(table.x + table.w + 12, b.x));
    b.y = Math.max(table.y - 12, Math.min(table.y + table.h + 12, b.y));
   }
  }
  collisions();
  for(const b of balls){
   if(!b.active) continue;
   for(const [px, py] of pockets){
    if(Math.hypot(b.x - px, b.y - py) <= POCKET_CAPTURE_RADIUS){
     onBallEnteredPocket(b);
     break;
    }
   }
  }
 }
 if(moving && !anyMoving()) finishShot();
}

function finishShot(){
 moving = false;
 for(const b of balls){ b.vx = 0; b.vy = 0; }
 let cb = cue(), whiteFoul = false;
 if(!cb){
  whiteFoul = true;
  let white = balls.find(b => b.color === 'white');
  white.active = true;
  white.x = table.x + table.w * .25;
  white.y = table.y + table.h / 2;
  white.vx = white.vy = 0;
  scores[1 - player] = Number(scores[1 - player] || 0) + 4;
  stats.fouls++;
 }

 if(whiteFoul){
  if(potted.length > 0){
   const redsLeft = balls.some(b => b.active && b.color === 'red');
   const colsPotted = potted.filter(c => c !== 'red');
   if(redsLeft && colsPotted.length > 0){
    respawnColors(colsPotted);
   }
  }
  player = 1 - player;
  say('ลูกขาวลงหลุม (ฟาวล์ +4 แต้มให้คู่แข่ง) • สลับตา');
 } else {
  if(potted.length > 0 && rule !== 'practice'){
   const redsLeft = balls.some(b => b.active && b.color === 'red');
   const colsPotted = potted.filter(c => c !== 'red');
   if(redsLeft && colsPotted.length > 0){
    respawnColors(colsPotted);
   }
   onRed = redsLeft ? !onRed : false;
   if(!onRed){
    const order = ['yellow','green','brown','blue','pink','black'];
    const nextCol = order.find(c => balls.some(b => b.active && b.color === c));
    if(nextCol) targetColor = nextCol;
   } else {
    targetColor = 'red';
   }
  }
  player = 1 - player;
  if(potted.length > 0){
   const myPts = scores[myRole] || 0;
   say('แทงลงหลุม! (แต้มคุณ: ' + myPts + ' แต้ม = ' + fmtMoney((myPts/2)*10000) + ' บาท) • สลับตา');
  } else {
   say(rule === 'practice' ? 'จบการแทง • สลับตา' : 'ไม่ลงหลุม • สลับตา');
  }
 }

 lastReplay = shotFrames.slice();
 shotFrames = [];
 potted = [];
 firstHit = null;
 updateUI();

 const clearedOnlyWhite = onlyWhiteLeftOnTable();

 if(gameMode === 'ai' && myRole === 0){
  pushStateToServer();
  if(clearedOnlyWhite){
   settleMatchWhenCleared();
  } else if(player === 1){
   clearTimeout(aiTimeout);
   aiTimeout = setTimeout(aiPlay, 850);
  }
 } else if(gameMode === 'online'){
  pushStateToServer();
  if(clearedOnlyWhite){
   settleMatchWhenCleared();
  } else if(proAutoEnabled && isMyTurnNow()){
   scheduleProAutoTick(350);
  }
 }
}

function respawnColors(cols){
 const tx = table.x, ty = table.y, tw = table.w, th = table.h, cy = ty + th / 2;
 const spotMap = {
  yellow: [tx + tw * .25, ty + th * .25],
  green:  [tx + tw * .25, ty + th * .75],
  brown:  [tx + tw * .25, cy],
  blue:   [tx + tw * .50, cy],
  pink:   [tx + tw * .62, cy],
  black:  [tx + tw * .88, cy]
 };
 for(const c of cols){
  const b = balls.find(x => x.color === c);
  if(b && spotMap[c]){
   b.active = true;
   b.x = spotMap[c][0];
   b.y = spotMap[c][1];
   b.vx = 0; b.vy = 0;
  }
 }
}

/* ยิงพุ่งตรงไปตามเส้นช่วยเล็ง (aimAngle) เสมอ ไม่เบี่ยงตามนิ้วตอนปล่อย */
function executePhysicsShot(dx, dy, p, fromRemote = false){
 const b = cue();
 if(!b) return;
 let d = Math.hypot(dx, dy);
 if(d < 0.001) return;

 ensureAudio();
 isActivelyTouchingShot = false;
 drag = null;
 globalOrbitDrag = null;
 pullDragState = null;
 syncAimPowerHud();

 const guideAngle = fromRemote ? Math.atan2(dy, dx) : aimAngle;
 let finalLaunchAngle = guideAngle;
 let actualPower = p;

 if(!fromRemote && !proAutoEnabled){
  const wear = Math.max(0, (100 - chalkLevel) / 100);
  chalkLevel = Math.max(0, chalkLevel - (10 + p * 0.16));
  updateChalkUI();

  if(chalkLevel <= 15 && Math.random() < Math.min(0.75, 0.35 + (15 - chalkLevel) * 0.03)){
   const driftDir = (Math.random() < 0.5 ? -1 : 1);
   finalLaunchAngle = guideAngle + driftDir * (0.14 + wear * 0.24);
   actualPower = Math.max(15, p * (0.72 + Math.random() * 0.2));
   miscueShake = 11;
   playCueStrikeSFX(0.35);
   say('หัวคิวลื่น/ไม่แม่น! ลืมฝนหัวคิว • กด "ฝนหัวไม้คิว" เพื่อให้แทงแม่นเหมือนของจริง');
  } else if(wear > 0.12){
   const scatter = Math.pow(wear, 1.35) * 0.22 * (1 + (p / 100) * 0.6);
   finalLaunchAngle = guideAngle + (Math.random() - 0.5) * 2 * scatter;
  }
 }

 aimAngle = guideAngle;
 aim = {
  x: b.x + Math.cos(guideAngle) * 340,
  y: b.y + Math.sin(guideAngle) * 340
 };
 b.vx = Math.cos(finalLaunchAngle) * (190 + actualPower * 7.2);
 b.vy = Math.sin(finalLaunchAngle) * (190 + actualPower * 7.2);
 moving = true;
 firstHit = null;
 potted = [];
 stats.shots++;
 shotFrames = [];
 playCueStrikeSFX(actualPower / 100);
 updateUI();
}

async function triggerShot(dx, dy, p){
 const b = cue();
 if(!b || moving || !isMyTurnNow()) return;

 const strictAngle = aimAngle;
 const shotDx = Math.cos(strictAngle) * 240;
 const shotDy = Math.sin(strictAngle) * 240;
 const ballsBefore = JSON.parse(JSON.stringify(balls));
 executePhysicsShot(shotDx, shotDy, p, false);

 if(roomCode){
  lastShotSeq++;
  await api('/api/shoot', {
   code: roomCode,
   playerId,
   shotSeq: lastShotSeq,
   shot: {
    dx: shotDx, dy: shotDy, power: p,
    player, onRed, targetColor,
    ballsBefore
   }
  });
 }
}

function aiPlay(){
 if(gameMode !== 'ai' || player !== 1 || moving) return;
 const c = cue();
 if(!c) return;
 let targets = balls.filter(b => b.active && b.color !== 'white');
 if(!targets.length) return;

 let bestScore = -999, bestDx = 0, bestDy = 0;
 for(const t of targets){
  for(const [px, py] of pockets){
   const toPocketX = px - t.x, toPocketY = py - t.y;
   const distP = Math.hypot(toPocketX, toPocketY) || 1;
   const ghostX = t.x - (toPocketX / distP) * (R * 1.95);
   const ghostY = t.y - (toPocketY / distP) * (R * 1.95);
   const shotX = ghostX - c.x, shotY = ghostY - c.y;
   const distC = Math.hypot(shotX, shotY) || 1;
   const align = ((shotX/distC)*(toPocketX/distP)) + ((shotY/distC)*(toPocketY/distP));
   const sc = align * 100 - distP * 0.05 - distC * 0.03;
   if(sc > bestScore){
    bestScore = sc;
    bestDx = shotX;
    bestDy = shotY;
   }
  }
 }

 const err = aiDifficulty === 'easy' ? 0.14 : (aiDifficulty === 'medium' ? 0.055 : 0.015);
 const dist = Math.hypot(bestDx, bestDy) || 100;
 const dx = bestDx + (Math.random() - 0.5) * dist * err;
 const dy = bestDy + (Math.random() - 0.5) * dist * err;
 const pwr = aiDifficulty === 'easy' ? 45 : (aiDifficulty === 'medium' ? 62 : 76);

 aimAngle = Math.atan2(dy, dx);

 setTimeout(() => {
  if(gameMode === 'ai' && player === 1 && !moving){
   executePhysicsShot(dx, dy, pwr, false);
  }
 }, 550);
}

function rounded(x, y, w, h, r, color){
 ctx.fillStyle = color;
 ctx.beginPath();
 ctx.roundRect(x, y, w, h, r);
 ctx.fill();
}

function drawRealistic2DCueStick(c, ang, pullBack, shakeX = 0){
 const nx = Math.cos(ang), ny = Math.sin(ang);
 const px = -ny, py = nx;
 const tipX = c.x - nx * (22 + pullBack) + shakeX;
 const tipY = c.y - ny * (22 + pullBack) + shakeX;
 const buttX = c.x - nx * (240 + pullBack) + shakeX;
 const buttY = c.y - ny * (240 + pullBack) + shakeX;

 ctx.save();
 ctx.strokeStyle = 'rgba(0,0,0,0.42)';
 ctx.lineWidth = 8;
 ctx.lineCap = 'round';
 ctx.beginPath();
 ctx.moveTo(tipX + px * 6, tipY + py * 6 + 5);
 ctx.lineTo(buttX + px * 11, buttY + py * 11 + 5);
 ctx.stroke();

 const woodGrad = ctx.createLinearGradient(tipX, tipY, buttX, buttY);
 woodGrad.addColorStop(0.0, '#f7e6c4');
 woodGrad.addColorStop(0.32, '#ddb073');
 woodGrad.addColorStop(0.35, '#1a232e');
 woodGrad.addColorStop(0.38, '#8d4925');
 woodGrad.addColorStop(0.75, '#5b2a14');
 woodGrad.addColorStop(1.0, '#1e110b');

 ctx.strokeStyle = woodGrad;
 ctx.lineWidth = 7.5;
 ctx.beginPath();
 ctx.moveTo(tipX, tipY);
 ctx.lineTo(buttX, buttY);
 ctx.stroke();

 ctx.strokeStyle = '#fff9eb';
 ctx.lineWidth = 6.5;
 ctx.beginPath();
 ctx.moveTo(tipX - nx * 2, tipY - ny * 2);
 ctx.lineTo(tipX - nx * 8, tipY - ny * 8);
 ctx.stroke();

 ctx.strokeStyle = chalkLevel > 20 ? '#2c94ff' : '#9aa5ad';
 ctx.lineWidth = 6.5;
 ctx.beginPath();
 ctx.moveTo(tipX + nx * 1.5, tipY + ny * 1.5);
 ctx.lineTo(tipX - nx * 2, tipY - ny * 2);
 ctx.stroke();
 ctx.restore();
}

function drawTop2D(){
 ctx.clearRect(0, 0, W, H);
 rounded(48, 25, 1104, 650, 30, '#3b2114');
 rounded(60, 35, 1080, 630, 25, '#9a6136');
 rounded(80, 50, 1040, 600, 15, '#c28b50');
 rounded(table.x, table.y, table.w, table.h, 8, '#126b46');
 ctx.strokeStyle = '#3a9a6a';
 ctx.lineWidth = 5;
 ctx.strokeRect(table.x + 2, table.y + 2, table.w - 4, table.h - 4);

 ctx.strokeStyle = '#c6d9c7';
 ctx.lineWidth = 2;
 ctx.beginPath();
 ctx.moveTo(table.x + table.w * .25, table.y + 4);
 ctx.lineTo(table.x + table.w * .25, table.y + table.h - 4);
 ctx.stroke();
 ctx.beginPath();
 ctx.arc(table.x + table.w * .25, table.y + table.h / 2, table.h * .12, -Math.PI / 2, Math.PI / 2);
 ctx.stroke();

 for(const [x, y] of pockets){
  ctx.fillStyle = '#160e0a';
  ctx.beginPath();
  ctx.arc(x, y, 28, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#50331f';
  ctx.lineWidth = 3;
  ctx.stroke();
 }

 for(const b of balls){
  if(!b.active) continue;
  ctx.shadowColor = '#0009';
  ctx.shadowBlur = 7;
  ctx.shadowOffsetY = 3;
  let grad = ctx.createRadialGradient(b.x - 4, b.y - 5, 1, b.x, b.y, R + 2);
  grad.addColorStop(0, '#fff');
  grad.addColorStop(.22, colors[b.color]);
  grad.addColorStop(1, '#151515');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(b.x, b.y, R, 0, Math.PI * 2);
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
  ctx.strokeStyle = '#ffffff55';
  ctx.lineWidth = 1;
  ctx.stroke();
 }

 const c = cue();
 const myTurn = isMyTurnNow();
 if(c && !moving && myTurn){
  let ang = aimAngle;
  let nx = Math.cos(ang), ny = Math.sin(ang);
  if(guide){
   ctx.save();
   ctx.setLineDash([9, 8]);
   ctx.strokeStyle = '#fff9';
   ctx.lineWidth = 2.4;
   ctx.beginPath();
   ctx.moveTo(c.x, c.y);
   ctx.lineTo(c.x + nx * 460, c.y + ny * 460);
   ctx.stroke();
   ctx.restore();
  }
  let pullBack = drag ? Math.min(85, Math.hypot(c.x - drag.last.x, c.y - drag.last.y) * 0.3) : ((power - 10) / 90) * 35;
  drawRealistic2DCueStick(c, ang, pullBack, 0);
 }
}

function clipSegmentToNearPlane(p1, p2, nearZ){
 const d1 = p1.depth - nearZ;
 const d2 = p2.depth - nearZ;
 if(d1 >= 0 && d2 >= 0) return [p1, p2];
 if(d1 < 0 && d2 < 0) return null;
 const t = d1 / (d1 - d2);
 const mid = {
  x: p1.x + (p2.x - p1.x) * t,
  y: p1.y + (p2.y - p1.y) * t,
  z: p1.z + (p2.z - p1.z) * t,
  depth: nearZ
 };
 return d1 < 0 ? [mid, p2] : [p1, mid];
}

function drawCue3D(){
 const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
 bgGrad.addColorStop(0, '#140b12');
 bgGrad.addColorStop(0.42, '#24131d');
 bgGrad.addColorStop(0.56, '#181016');
 bgGrad.addColorStop(1, '#0c080b');
 ctx.fillStyle = bgGrad;
 ctx.fillRect(0, 0, W, H);

 const lampGlow = ctx.createRadialGradient(W * 0.5, 65, 25, W * 0.5, 210, 660);
 lampGlow.addColorStop(0, 'rgba(255, 216, 128, 0.25)');
 lampGlow.addColorStop(0.5, 'rgba(212, 162, 68, 0.08)');
 lampGlow.addColorStop(1, 'rgba(0, 0, 0, 0)');
 ctx.fillStyle = lampGlow;
 ctx.fillRect(0, 0, W, H * 0.65);

 const c = cue();
 const myTurn = isMyTurnNow();

 const fwdX = Math.cos(camYaw);
 const fwdY = Math.sin(camYaw);
 const rightX = -fwdY;
 const rightY = fwdX;

 const fov = 540;
 const horizonY = H * (0.47 - camPitch * 0.34);
 const nearZ = 18;

 function toCam(wx, wy, wz = 0){
  const dx = wx - camPos.x;
  const dy = wy - camPos.y;
  return {
   x: dx * rightX + dy * rightY,
   y: wz - camPos.z,
   z: wz,
   depth: dx * fwdX + dy * fwdY
  };
 }

 function projectCamPt(pt){
  const z = Math.max(nearZ, pt.depth);
  const scale = fov / z;
  return {
   x: W * 0.5 + pt.x * scale,
   y: horizonY - pt.y * scale,
   scale,
   depth: z
  };
 }

 function drawWorldPoly(worldPts, wz, fillStyle, strokeStyle, lineWidth = 2){
  const camPts = worldPts.map(([wx, wy]) => toCam(wx, wy, wz));
  const clipped = [];
  for(let i = 0; i < camPts.length; i++){
   const a = camPts[i];
   const b = camPts[(i + 1) % camPts.length];
   const da = a.depth - nearZ;
   const db = b.depth - nearZ;
   if(da >= 0 && db >= 0){
    clipped.push(b);
   } else if(da >= 0 && db < 0){
    const t = da / (da - db);
    clipped.push({x: a.x + (b.x - a.x)*t, y: a.y + (b.y - a.y)*t, depth: nearZ});
   } else if(da < 0 && db >= 0){
    const t = da / (da - db);
    clipped.push({x: a.x + (b.x - a.x)*t, y: a.y + (b.y - a.y)*t, depth: nearZ});
    clipped.push(b);
   }
  }
  if(clipped.length < 3) return;
  ctx.beginPath();
  clipped.forEach((pt, idx) => {
   const sp = projectCamPt(pt);
   if(idx === 0) ctx.moveTo(sp.x, sp.y);
   else ctx.lineTo(sp.x, sp.y);
  });
  ctx.closePath();
  if(fillStyle){ ctx.fillStyle = fillStyle; ctx.fill(); }
  if(strokeStyle){ ctx.strokeStyle = strokeStyle; ctx.lineWidth = lineWidth; ctx.stroke(); }
 }

 const floorPoly = [
  [table.x - 1800, table.y - 1600],
  [table.x + table.w + 1800, table.y - 1600],
  [table.x + table.w + 1800, table.y + table.h + 1600],
  [table.x - 1800, table.y + table.h + 1600]
 ];
 drawWorldPoly(floorPoly, -150, '#2a0d16', 'rgba(226,189,104,0.14)', 2);

 ctx.strokeStyle = 'rgba(226, 189, 104, 0.10)';
 ctx.lineWidth = 1.5;
 for(let gx = table.x - 1600; gx <= table.x + table.w + 1600; gx += 200){
  const pA = toCam(gx, table.y - 1600, -149.5);
  const pB = toCam(gx, table.y + table.h + 1600, -149.5);
  const seg = clipSegmentToNearPlane(pA, pB, nearZ);
  if(seg){
   const s1 = projectCamPt(seg[0]), s2 = projectCamPt(seg[1]);
   ctx.beginPath(); ctx.moveTo(s1.x, s1.y); ctx.lineTo(s2.x, s2.y); ctx.stroke();
  }
 }

 const wallY = table.y - 1350;
 const wTL = toCam(table.x - 1700, wallY, 640);
 const wTR = toCam(table.x + table.w + 1700, wallY, 640);
 const wBR = toCam(table.x + table.w + 1700, wallY, -150);
 const wBL = toCam(table.x - 1700, wallY, -150);
 if(wTL.depth >= nearZ && wTR.depth >= nearZ){
  const pTL = projectCamPt(wTL), pTR = projectCamPt(wTR), pBR = projectCamPt(wBR), pBL = projectCamPt(wBL);
  ctx.fillStyle = 'rgba(26, 12, 20, 0.80)';
  ctx.beginPath();
  ctx.moveTo(pTL.x, pTL.y); ctx.lineTo(pTR.x, pTR.y); ctx.lineTo(pBR.x, pBR.y); ctx.lineTo(pBL.x, pBL.y);
  ctx.closePath(); ctx.fill();

  ctx.strokeStyle = 'rgba(226, 189, 104, 0.55)';
  ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(pTL.x, pTL.y + (pBL.y - pTL.y)*0.22); ctx.lineTo(pTR.x, pTR.y + (pBR.y - pTR.y)*0.22); ctx.stroke();

  const signC = toCam(table.x + table.w * 0.5, wallY + 4, 270);
  if(signC.depth >= nearZ){
   const sp = projectCamPt(signC);
   const sw = Math.max(40, 360 * sp.scale);
   const sh = Math.max(16, 80 * sp.scale);
   ctx.fillStyle = 'rgba(15, 9, 13, 0.92)';
   ctx.strokeStyle = '#e2bd68';
   ctx.lineWidth = Math.max(1.5, 3 * sp.scale);
   ctx.beginPath(); ctx.roundRect(sp.x - sw/2, sp.y - sh/2, sw, sh, 8 * sp.scale); ctx.fill(); ctx.stroke();
   ctx.fillStyle = '#e2bd68';
   ctx.font = '900 ' + Math.max(10, Math.round(24 * sp.scale)) + 'px sans-serif';
   ctx.textAlign = 'center';
   ctx.fillText('NEXORA CASINO LOUNGE', sp.x, sp.y + sh * 0.14);
   ctx.textAlign = 'left';
  }
 }

 const pad = 52;
 const outerPoly = [
  [table.x - pad, table.y - pad],
  [table.x + table.w + pad, table.y - pad],
  [table.x + table.w + pad, table.y + table.h + pad],
  [table.x - pad, table.y + table.h + pad]
 ];
 const innerPoly = [
  [table.x, table.y],
  [table.x + table.w, table.y],
  [table.x + table.w, table.y + table.h],
  [table.x, table.y + table.h]
 ];

 drawWorldPoly(outerPoly, -18, '#2b170c', '#140a05', 3);
 drawWorldPoly(outerPoly, 12, '#7d4b24', '#d4a244', 3);

 const feltGrad = ctx.createLinearGradient(0, horizonY - 20, 0, H);
 feltGrad.addColorStop(0, '#0e5838');
 feltGrad.addColorStop(1, '#167c4f');
 drawWorldPoly(innerPoly, 0, feltGrad, '#2ea16e', 3);

 ctx.save();
 ctx.strokeStyle = 'rgba(6, 36, 22, 0.24)';
 ctx.lineWidth = 1;
 for(let fx = table.x + 25; fx < table.x + table.w; fx += 35){
  const fA = toCam(fx, table.y + 4, 0.1);
  const fB = toCam(fx, table.y + table.h - 4, 0.1);
  const segF = clipSegmentToNearPlane(fA, fB, nearZ);
  if(segF){
   const s1 = projectCamPt(segF[0]), s2 = projectCamPt(segF[1]);
   ctx.beginPath(); ctx.moveTo(s1.x, s1.y); ctx.lineTo(s2.x, s2.y); ctx.stroke();
  }
 }
 ctx.restore();

 const bLineA = toCam(table.x + table.w * 0.25, table.y, 0.2);
 const bLineB = toCam(table.x + table.w * 0.25, table.y + table.h, 0.2);
 const segB = clipSegmentToNearPlane(bLineA, bLineB, nearZ);
 if(segB){
  const p1 = projectCamPt(segB[0]), p2 = projectCamPt(segB[1]);
  ctx.strokeStyle = 'rgba(225,245,230,0.45)';
  ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
 }

 const dCenterX = table.x + table.w * 0.25, dCenterY = table.y + table.h / 2, dRad = table.h * 0.12;
 ctx.strokeStyle = 'rgba(225,245,230,0.45)';
 ctx.lineWidth = 2;
 ctx.beginPath();
 let startedArc = false;
 for(let a = -Math.PI/2; a <= Math.PI/2 + 0.01; a += 0.12){
  const ptC = toCam(dCenterX + Math.cos(a)*dRad, dCenterY + Math.sin(a)*dRad, 0.2);
  if(ptC.depth >= nearZ){
   const sp = projectCamPt(ptC);
   if(!startedArc){ ctx.moveTo(sp.x, sp.y); startedArc = true; }
   else ctx.lineTo(sp.x, sp.y);
  }
 }
 ctx.stroke();

 /* แสดงเส้นช่วยเล็งเฉพาะตอนที่ยังไม่ยิงและถึงตาตัวเองเล็งเท่านั้น */
 if(c && !moving && guide && myTurn && !(drag && drag.mode === 'orbit360')){
  const aimFwdX = Math.cos(aimAngle), aimFwdY = Math.sin(aimAngle);
  const gA = toCam(c.x + aimFwdX * 16, c.y + aimFwdY * 16, 0.5);
  const gB = toCam(c.x + aimFwdX * 340, c.y + aimFwdY * 340, 0.5);
  const segG = clipSegmentToNearPlane(gA, gB, nearZ);
  if(segG){
   const p1 = projectCamPt(segG[0]), p2 = projectCamPt(segG[1]);
   ctx.save();
   ctx.setLineDash([8, 8]);
   ctx.strokeStyle = chalkLevel > 25 ? 'rgba(255,255,255,0.82)' : 'rgba(255,150,150,0.45)';
   ctx.lineWidth = 2.2;
   ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
   ctx.restore();
  }
 }

 const renderItems = [];
 for(const [px, py] of pockets){
  const ptC = toCam(px, py, 0.3);
  if(ptC.depth >= nearZ) renderItems.push({type: 'pocket', depth: ptC.depth, proj: projectCamPt(ptC)});
 }
 for(const b of balls){
  if(!b.active) continue;
  const ptC = toCam(b.x, b.y, R);
  if(ptC.depth >= nearZ) renderItems.push({type: 'ball', depth: ptC.depth, proj: projectCamPt(ptC), ball: b});
 }
 renderItems.sort((a, b) => b.depth - a.depth);

 for(const item of renderItems){
  if(item.type === 'pocket'){
   const rad = Math.max(4, 28 * item.proj.scale);
   ctx.fillStyle = '#090605';
   ctx.beginPath();
   ctx.ellipse(item.proj.x, item.proj.y, rad, rad * 0.65, 0, 0, Math.PI * 2);
   ctx.fill();
   ctx.strokeStyle = '#4a2e1b';
   ctx.lineWidth = Math.max(1.5, 3 * item.proj.scale);
   ctx.stroke();
  } else if(item.type === 'ball'){
   const b = item.ball;
   const rad = Math.max(3, R * item.proj.scale);
   ctx.fillStyle = 'rgba(0,0,0,0.45)';
   ctx.beginPath();
   ctx.ellipse(item.proj.x, item.proj.y + rad * 0.75, rad * 1.05, rad * 0.4, 0, 0, Math.PI * 2);
   ctx.fill();

   const g = ctx.createRadialGradient(
    item.proj.x - rad * 0.32,
    item.proj.y - rad * 0.35,
    rad * 0.1,
    item.proj.x,
    item.proj.y,
    rad
   );
   g.addColorStop(0, '#ffffff');
   g.addColorStop(0.24, colors[b.color]);
   g.addColorStop(1, '#121212');
   ctx.fillStyle = g;
   ctx.beginPath();
   ctx.arc(item.proj.x, item.proj.y, rad, 0, Math.PI * 2);
   ctx.fill();
  }
 }

 /* ไม้คิว 3D จะแสดงเฉพาะตอนที่ถึงตาตัวเองยิงและลูกยังไม่วิ่ง (พอยิงเสร็จจะหายไป และกลับมาอีกทีตอนถึงตาคุณยิง) */
 if(myTurn && !moving && c){
  const pullFromPower = ((power - 10) / 90) * 34;
  const pullFromDrag = (drag && drag.mode !== 'orbit360') ? Math.min(48, Math.hypot(drag.last.x - drag.start.x, drag.last.y - drag.start.y) * 0.25) : 0;
  const cuePullY = Math.max(pullFromPower, pullFromDrag);
  const shakeX = miscueShake > 0 ? (Math.random() - 0.5) * miscueShake : 0;
  const cueCenterX = W * 0.5 + shakeX;
  const cueTipY = H - 152 + cuePullY;
  const cueButtY = H + 28 + cuePullY;

  ctx.save();
  ctx.lineCap = 'round';
  ctx.strokeStyle = 'rgba(0,0,0,0.45)';
  ctx.lineWidth = 22;
  ctx.beginPath(); ctx.moveTo(cueCenterX + 14, cueTipY + 18); ctx.lineTo(cueCenterX + 26, cueButtY + 18); ctx.stroke();

  const shaftGrad = ctx.createLinearGradient(cueCenterX - 18, cueTipY, cueCenterX + 18, cueTipY);
  shaftGrad.addColorStop(0.0, '#7a451c');
  shaftGrad.addColorStop(0.25, '#f5deb3');
  shaftGrad.addColorStop(0.55, '#e0b377');
  shaftGrad.addColorStop(0.85, '#9c5b28');
  shaftGrad.addColorStop(1.0, '#4a260c');

  ctx.strokeStyle = shaftGrad;
  ctx.lineWidth = 17;
  ctx.beginPath(); ctx.moveTo(cueCenterX, cueTipY); ctx.lineTo(cueCenterX, cueButtY); ctx.stroke();

  ctx.strokeStyle = '#fffdf7';
  ctx.lineWidth = 14;
  ctx.beginPath(); ctx.moveTo(cueCenterX, cueTipY + 6); ctx.lineTo(cueCenterX, cueTipY); ctx.stroke();

  ctx.strokeStyle = chalkLevel > 20 ? '#2994ff' : '#9aa5ad';
  ctx.lineWidth = 14;
  ctx.beginPath(); ctx.moveTo(cueCenterX, cueTipY); ctx.lineTo(cueCenterX, cueTipY - 5.5); ctx.stroke();

  if(chalkAnim > 0){
   ctx.strokeStyle = 'rgba(77, 171, 255, ' + (chalkAnim * 0.85) + ')';
   ctx.lineWidth = 3;
   ctx.beginPath(); ctx.arc(cueCenterX, cueTipY - 4, 18 + (1 - chalkAnim) * 18, 0, Math.PI * 2); ctx.stroke();
  }
  ctx.restore();
 }
}

function draw(){
 if(viewMode === 'top2d') drawTop2D();
 else drawCue3D();
}

function pos(e){
 let r = canvas.getBoundingClientRect();
 let clientX = e.touches ? e.touches[0].clientX : e.clientX;
 let clientY = e.touches ? e.touches[0].clientY : e.clientY;
 return {
  x: (clientX - r.left) * W / Math.max(1, r.width),
  y: (clientY - r.top) * H / Math.max(1, r.height)
 };
}

/* เลื่อนมุมมองรอบโต๊ะ 360° ได้ทุกจุดบนหน้าจอหลังยิงเสร็จ (ทั้งบนแคนวาสและรอบนอกบนหน้าจอ) */
window.addEventListener('pointerdown', e => {
 if(e.target.closest('button, input, select, .chat-header, .in-stage-chat-box, .center-chat-popup, .modal-card, .pull-power-pad')) return;
 if(e.target === canvas) return;
 if(!canOrbitTable360Now()) return;

 ensureAudio();
 globalOrbitDrag = {
  lastClientX: e.clientX,
  lastClientY: e.clientY
 };
});

window.addEventListener('pointermove', e => {
 if(!globalOrbitDrag) return;
 if(!canOrbitTable360Now()){
  globalOrbitDrag = null;
  return;
 }
 const dx = e.clientX - globalOrbitDrag.lastClientX;
 const dy = e.clientY - globalOrbitDrag.lastClientY;
 globalOrbitDrag.lastClientX = e.clientX;
 globalOrbitDrag.lastClientY = e.clientY;

 railOrbitAngle -= dx * 0.0085;
 railHeight = Math.max(140, Math.min(1150, railHeight + dy * 2.2));
});

window.addEventListener('pointerup', () => {
 globalOrbitDrag = null;
});
window.addEventListener('pointercancel', () => {
 globalOrbitDrag = null;
});

function onCanvasPointerDown(e){
 ensureAudio();
 const p = pos(e);
 const myTurn = isMyTurnNow();

 /* หลังยิงเสร็จแล้วหรือยังไม่ถึงตาตัวเอง: ลากตรงไหนบนโต๊ะก็หมุนดูรอบโต๊ะ 360° ได้หมด */
 if(moving || !myTurn){
  isActivelyTouchingShot = false;
  drag = {mode: 'orbit360', last: p};
  syncAimPowerHud();
  return;
 }

 /* ถึงตาตัวเองและลูกหยุดนิ่ง: ลากซ้าย-ขวาหมุนเล็งรอบทิศ 360° และลากขึ้น-ลงปรับแรงแทง โดยลูกจะพุ่งตรงตามเส้นช่วยเล็งเสมอ */
 isActivelyTouchingShot = true;
 drag = {mode: 'aim3d', start: p, last: p, startAngle: aimAngle, startPower: power};
 syncAimPowerHud();
}

function onCanvasPointerMove(e){
 if(!drag) return;
 const p = pos(e);
 if(drag.mode === 'orbit360'){
  const dx = p.x - drag.last.x;
  const dy = p.y - drag.last.y;
  railOrbitAngle -= dx * 0.0075;
  railHeight = Math.max(140, Math.min(1150, railHeight + dy * 1.9));
  drag.last = p;
  return;
 }
 if(!isMyTurnNow() || moving) return;
 isActivelyTouchingShot = true;
 syncAimPowerHud();

 if(viewMode === 'top2d'){
  let c = cue();
  if(!c) return;
  let dx = p.x - c.x, dy = p.y - c.y;
  if(Math.hypot(dx, dy) > 8){
   aimAngle = Math.atan2(dy, dx);
  }
  const dist = Math.hypot(dx, dy);
  setPowerValue(10 + Math.min(90, dist * 0.35));
  aim = {x: c.x + Math.cos(aimAngle) * 340, y: c.y + Math.sin(aimAngle) * 340};
  drag.last = p;
 } else {
  const deltaX = p.x - drag.start.x;
  const deltaY = p.y - drag.start.y;
  aimAngle = drag.startAngle + deltaX * 0.0055;
  const nextPower = drag.startPower - deltaY * 0.24;
  setPowerValue(nextPower);
  const c = cue();
  if(c){
   aim = {x: c.x + Math.cos(aimAngle) * 340, y: c.y + Math.sin(aimAngle) * 340};
  }
  drag.last = p;
 }
}

function onCanvasPointerUp(){
 isActivelyTouchingShot = false;
 syncAimPowerHud();
 if(!drag) return;
 if(drag.mode === 'orbit360'){
  drag = null;
  return;
 }
 drag = null;
 let c = cue();
 if(!c || moving || !isMyTurnNow()) return;

 /* พุ่งตรงไปตามเส้นช่วยเล็ง (aimAngle) เสมอ */
 const shotDx = Math.cos(aimAngle) * 240;
 const shotDy = Math.sin(aimAngle) * 240;
 triggerShot(shotDx, shotDy, power);
}

canvas.addEventListener('pointerdown', onCanvasPointerDown);
canvas.addEventListener('pointermove', onCanvasPointerMove);
canvas.addEventListener('pointerup', onCanvasPointerUp);
canvas.addEventListener('pointercancel', onCanvasPointerUp);

$('power').oninput = e => setPowerValue(parseFloat(e.target.value));
$('guide').onchange = e => guide = e.target.checked;

$('rack').onclick = async () => {
 if(!roomCode) return;
 matchSettled = false;
 const res = await api('/api/reset', {code: roomCode, playerId});
 if(res.ok){
  applyServerState(res.room);
  if(proAutoEnabled) scheduleProAutoTick(350);
 }
};

$('replay').onclick = () => {
 if(!lastReplay.length){ say('ยังไม่มีรีเพลย์การแทงล่าสุด'); return; }
 moving = false;
 clearInterval(replayTimer);
 let i = 0;
 say('กำลังเล่นรีเพลย์การแทงล่าสุด...');
 replayTimer = setInterval(() => {
  if(i >= lastReplay.length){ clearInterval(replayTimer); say('จบริเพลย์'); return; }
  balls = JSON.parse(JSON.stringify(lastReplay[i++]));
 }, 22);
};

$('sound').onclick = () => {
 sound = !sound;
 const label = 'เสียง: ' + (sound ? 'เปิด' : 'ปิด');
 $('sound').textContent = label;
 $('btnBoardSound').textContent = label;
 if(sound) ensureAudio();
};

let last = performance.now();
function loop(now){
 let dt = Math.min(.05, (now - last) / 1000);
 last = now;
 if(chalkAnim > 0) chalkAnim = Math.max(0, chalkAnim - dt * 2.2);
 if(miscueShake > 0) miscueShake = Math.max(0, miscueShake - dt * 36);

 updateCameraStance(dt);
 if(moving){
  physics(dt);
  if(shotFrames.length < 320){
   shotFrames.push(JSON.parse(JSON.stringify(balls)));
  }
 }
 draw();
 requestAnimationFrame(loop);
}

restoreSession();
requestAnimationFrame(loop);
})();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return Response(HTML, mimetype="text/html; charset=utf-8")


@app.route("/api/gold/market", methods=["GET", "POST"])
def api_gold_market():
    market = get_live_gold_market()
    return jsonify({"ok": True, "market": market})


def _get_user_vault(conn, username):
    rows = conn.execute(
        "SELECT id, label, weight_val, unit, purity, stamp_code, serial_no, price, created_at FROM gold_inventory WHERE username = ? ORDER BY id DESC",
        (username,)
    ).fetchall()
    return [
        {
            "id": r[0],
            "label": r[1],
            "weight_val": r[2],
            "unit": r[3],
            "purity": r[4],
            "stamp": r[5],
            "serial_no": r[6],
            "price": r[7],
            "created_at": r[8],
        }
        for r in rows
    ]


@app.route("/api/gold/vault", methods=["GET", "POST"])
def api_gold_vault():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user:
        return jsonify({"ok": False, "error": "กรุณาเข้าสู่ระบบก่อน"}), 401
    market = get_live_gold_market()
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            vault = _get_user_vault(conn, user["username"])
            return jsonify({"ok": True, "balance": user["balance"], "vault": vault, "market": market})
        finally:
            conn.close()


@app.route("/api/gold/buy", methods=["POST"])
def api_gold_buy():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user:
        return jsonify({"ok": False, "error": "กรุณาเข้าสู่ระบบก่อนซื้อทอง"}), 401

    item = data.get("item") or {}
    label = str(item.get("label") or "").strip()
    unit = str(item.get("unit") or "").strip()
    purity = str(item.get("purity") or "96.5%").strip()
    stamp = str(item.get("stamp") or "NEXORA BULLION").strip()
    try:
        weight_val = float(item.get("weight"))
    except (TypeError, ValueError):
        weight_val = 0.0

    if not label or unit not in ("กรัม", "บาท") or weight_val <= 0 or weight_val > 100:
        return jsonify({"ok": False, "error": "ข้อมูลทองคำไม่ถูกต้อง"}), 400

    market = get_live_gold_market()
    baht_buy = float(market["baht_buy"])
    grams_per_baht = 15.244
    if unit == "บาท":
        price = round(baht_buy * weight_val, 2)
    else:
        price = max(1.0, round((baht_buy / grams_per_baht) * weight_val, 2))

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute("SELECT balance FROM users WHERE username = ?", (user["username"],)).fetchone()
            if not row:
                return jsonify({"ok": False, "error": "ไม่พบบัญชีผู้ใช้"}), 404
            bal = float(row[0] or 0.0)
            if bal < price:
                return jsonify({"ok": False, "error": f"ยอดเงินไม่เพียงพอ (ต้องใช้ {price:,.2f} บาท)"}), 400

            new_bal = round(bal - price, 2)
            serial_no = "NXG-" + secrets.token_hex(4).upper()
            now = time.time()
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_bal, user["username"]))
            conn.execute(
                "INSERT INTO gold_inventory (username, label, weight_val, unit, purity, stamp_code, serial_no, price, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user["username"], label, weight_val, unit, purity, stamp, serial_no, price, now)
            )
            conn.commit()
            vault = _get_user_vault(conn, user["username"])
            return jsonify({"ok": True, "balance": new_bal, "vault": vault, "market": market})
        finally:
            conn.close()


@app.route("/api/gold/sell", methods=["POST"])
def api_gold_sell():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user:
        return jsonify({"ok": False, "error": "กรุณาเข้าสู่ระบบก่อนขายทอง"}), 401

    gold_id = data.get("goldId")
    if gold_id is None:
        return jsonify({"ok": False, "error": "ไม่ระบุรายการทอง"}), 400

    market = get_live_gold_market()
    baht_sell = float(market["baht_sell"])
    grams_per_baht = 15.244

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            g_row = conn.execute(
                "SELECT id, weight_val, unit FROM gold_inventory WHERE id = ? AND username = ?",
                (gold_id, user["username"])
            ).fetchone()
            if not g_row:
                return jsonify({"ok": False, "error": "ไม่พบทองรายการนี้ในคลัง"}), 404

            w_val = float(g_row[1] or 0.0)
            u_str = str(g_row[2] or "กรัม")
            if u_str == "บาท":
                sell_amount = round(baht_sell * w_val, 2)
            else:
                sell_amount = max(1.0, round((baht_sell / grams_per_baht) * w_val, 2))

            u_row = conn.execute("SELECT balance FROM users WHERE username = ?", (user["username"],)).fetchone()
            cur_bal = float(u_row[0] or 0.0) if u_row else 0.0
            new_bal = round(cur_bal + sell_amount, 2)

            conn.execute("DELETE FROM gold_inventory WHERE id = ? AND username = ?", (gold_id, user["username"]))
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_bal, user["username"]))
            conn.commit()
            vault = _get_user_vault(conn, user["username"])
            return jsonify({"ok": True, "balance": new_bal, "soldAmount": sell_amount, "vault": vault, "market": market})
        finally:
            conn.close()


@app.route("/api/claim_points", methods=["POST"])
def api_claim_points():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user:
        return jsonify({"ok": False, "error": "กรุณาเข้าสู่ระบบ"}), 401

    try:
        pts = float(data.get("points") or 0)
    except (TypeError, ValueError):
        pts = 0.0

    if pts < 0 or pts > 10000:
        return jsonify({"ok": False, "error": "คะแนนไม่ถูกต้อง"}), 400

    earned_money = round((pts / 2.0) * 10000.0, 2)
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute("SELECT balance FROM users WHERE username = ?", (user["username"],)).fetchone()
            cur_bal = float(row[0] or 0.0) if row else 0.0
            new_bal = round(cur_bal + earned_money, 2)
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_bal, user["username"]))
            conn.commit()
            return jsonify({"ok": True, "earnedMoney": earned_money, "balance": new_bal})
        finally:
            conn.close()


@app.route("/api/admin/users", methods=["POST", "GET"])
def api_admin_users():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user or not user["is_admin"]:
        return jsonify({"ok": False, "error": "เฉพาะผู้ดูแลระบบ (ADMIN) เท่านั้น"}), 403
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            rows = conn.execute("SELECT username, display_name, balance, is_pro, is_admin FROM users ORDER BY id ASC").fetchall()
            users_list = [
                {
                    "username": r[0],
                    "display_name": r[1],
                    "balance": float(r[2] or 0.0),
                    "is_pro": bool(r[3]),
                    "is_admin": bool(r[4]),
                }
                for r in rows
            ]
            return jsonify({"ok": True, "users": users_list})
        finally:
            conn.close()


@app.route("/api/admin/spawn_money", methods=["POST"])
def api_admin_spawn_money():
    data = request.get_json(silent=True) or {}
    admin = _get_current_user(data)
    if not admin or not admin["is_admin"]:
        return jsonify({"ok": False, "error": "เฉพาะผู้ดูแลระบบ (ADMIN) เท่านั้น"}), 403

    target = str(data.get("targetUsername") or "").strip().lower()
    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0.0

    if not target or amount <= 0 or amount > 100_000_000_000:
        return jsonify({"ok": False, "error": "ระบุชื่อผู้ใช้และจำนวนเงินให้ถูกต้อง"}), 400

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute("SELECT balance FROM users WHERE username = ?", (target,)).fetchone()
            if not row:
                return jsonify({"ok": False, "error": f"ไม่พบผู้ใช้ @{target}"}), 404
            new_bal = round(float(row[0] or 0.0) + amount, 2)
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_bal, target))
            conn.commit()
            return jsonify({
                "ok": True,
                "targetBalance": new_bal,
                "message": f"เสกเงิน +{amount:,.2f} บาท ให้ @{target} สำเร็จ (ยอดใหม่: {new_bal:,.2f} บาท)"
            })
        finally:
            conn.close()


@app.route("/api/admin/transfer_money", methods=["POST"])
def api_admin_transfer_money():
    data = request.get_json(silent=True) or {}
    admin = _get_current_user(data)
    if not admin or not admin["is_admin"]:
        return jsonify({"ok": False, "error": "เฉพาะผู้ดูแลระบบ (ADMIN) เท่านั้น"}), 403

    target = str(data.get("targetUsername") or "").strip().lower()
    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0.0

    if not target or amount <= 0:
        return jsonify({"ok": False, "error": "ระบุชื่อผู้ใช้และจำนวนเงินให้ถูกต้อง"}), 400

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            t_row = conn.execute("SELECT balance FROM users WHERE username = ?", (target,)).fetchone()
            if not t_row:
                return jsonify({"ok": False, "error": f"ไม่พบผู้ใช้ @{target}"}), 404
            a_row = conn.execute("SELECT balance FROM users WHERE username = ?", (admin["username"],)).fetchone()
            admin_bal = float(a_row[0] or 0.0) if a_row else 0.0
            if admin_bal < amount:
                return jsonify({"ok": False, "error": "ยอดเงินของแอดมินไม่เพียงพอสำหรับโอน"}), 400

            new_admin_bal = round(admin_bal - amount, 2)
            new_target_bal = round(float(t_row[0] or 0.0) + amount, 2)
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_admin_bal, admin["username"]))
            conn.execute("UPDATE users SET balance = ? WHERE username = ?", (new_target_bal, target))
            conn.commit()
            return jsonify({
                "ok": True,
                "adminBalance": new_admin_bal,
                "targetBalance": new_target_bal,
                "message": f"โอนเงิน {amount:,.2f} บาท ให้ @{target} สำเร็จ"
            })
        finally:
            conn.close()


@app.route("/api/admin/set_pro", methods=["POST"])
def api_admin_set_pro():
    data = request.get_json(silent=True) or {}
    admin = _get_current_user(data)
    if not admin or not admin["is_admin"]:
        return jsonify({"ok": False, "error": "เฉพาะผู้ดูแลระบบ (ADMIN) เท่านั้น"}), 403

    target = str(data.get("targetUsername") or "").strip().lower()
    password = str(data.get("password") or "")
    is_pro = 1 if data.get("isPro") else 0

    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,20}", target):
        return jsonify({"ok": False, "error": "ชื่อผู้ใช้ต้องเป็น a-z, 0-9, _ หรือ - ความยาว 3-20 ตัว"}), 400

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute("SELECT id FROM users WHERE username = ?", (target,)).fetchone()
            if row:
                conn.execute("UPDATE users SET is_pro = ? WHERE username = ?", (is_pro, target))
                if password:
                    salt = secrets.token_hex(16)
                    pw_hash = _hash_password(password, salt)
                    conn.execute("UPDATE users SET salt = ?, password_hash = ? WHERE username = ?", (salt, pw_hash, target))
                conn.commit()
                status_txt = "เปิดใช้งานบัญชี PRO" if is_pro else "ถอดสถานะ PRO"
                return jsonify({"ok": True, "message": f"{status_txt} สำหรับ @{target} เรียบร้อยแล้ว"})
            else:
                if len(password) < 4:
                    return jsonify({"ok": False, "error": "หากสร้างบัญชีโปรใหม่ กรุณากรอกรหัสผ่านอย่างน้อย 4 ตัว"}), 400
                salt = secrets.token_hex(16)
                pw_hash = _hash_password(password, salt)
                conn.execute(
                    "INSERT INTO users (username, display_name, salt, password_hash, balance, is_pro, is_admin, created_at) VALUES (?, ?, ?, ?, 0.0, ?, 0, ?)",
                    (target, f"PRO {target}", salt, pw_hash, is_pro, time.time())
                )
                conn.commit()
                return jsonify({"ok": True, "message": f"สร้างบัญชี PRO ใหม่ @{target} สำเร็จแล้ว"})
        finally:
            conn.close()


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip().lower()
    display_name = str(data.get("display_name") or "").strip()
    password = str(data.get("password") or "")

    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,20}", username):
        return jsonify({"ok": False, "error": "ชื่อผู้ใช้ต้องเป็นตัวอักษรภาษาอังกฤษหรือตัวเลข 3-20 ตัว"}), 400
    if len(display_name) < 2 or len(display_name) > 24:
        return jsonify({"ok": False, "error": "ชื่อที่แสดงต้องยาว 2-24 ตัวอักษร"}), 400
    if len(password) < 4:
        return jsonify({"ok": False, "error": "รหัสผ่านต้องมีอย่างน้อย 4 ตัวอักษร"}), 400

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            exists = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if exists:
                return jsonify({"ok": False, "error": "ชื่อผู้ใช้นี้ถูกใช้งานแล้ว"}), 400
            salt = secrets.token_hex(16)
            pw_hash = _hash_password(password, salt)
            conn.execute(
                "INSERT INTO users (username, display_name, salt, password_hash, balance, is_pro, is_admin, created_at) VALUES (?, ?, ?, ?, 0.0, 0, 0, ?)",
                (username, display_name, salt, pw_hash, time.time())
            )
            conn.commit()
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = {"username": username, "created": time.time()}
            return jsonify({
                "ok": True,
                "token": token,
                "user": {"username": username, "display_name": display_name, "balance": 0.0, "is_pro": False, "is_admin": False, "vault": []},
                "market": get_live_gold_market(),
            })
        finally:
            conn.close()


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip().lower()
    password = str(data.get("password") or "")

    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT username, display_name, salt, password_hash, balance, is_pro, is_admin FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            if not row:
                return jsonify({"ok": False, "error": "ไม่พบชื่อผู้ใช้นี้"}), 401
            calc_hash = _hash_password(password, row[2])
            if not secrets.compare_digest(calc_hash, row[3]):
                return jsonify({"ok": False, "error": "รหัสผ่านไม่ถูกต้อง"}), 401
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = {"username": row[0], "created": time.time()}
            vault = _get_user_vault(conn, row[0])
            return jsonify({
                "ok": True,
                "token": token,
                "user": {
                    "username": row[0],
                    "display_name": row[1],
                    "balance": float(row[4] or 0.0),
                    "is_pro": bool(row[5]),
                    "is_admin": bool(row[6]),
                    "vault": vault,
                },
                "market": get_live_gold_market(),
            })
        finally:
            conn.close()


@app.route("/api/me", methods=["POST", "GET"])
def api_me():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    if not user:
        return jsonify({"ok": False}), 401
    with DB_LOCK:
        conn = sqlite3.connect(DB_PATH)
        try:
            user["vault"] = _get_user_vault(conn, user["username"])
        finally:
            conn.close()
    return jsonify({"ok": True, "user": user, "market": get_live_gold_market()})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    data = request.get_json(silent=True) or {}
    token = data.get("token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
    with DB_LOCK:
        if token and token in SESSIONS:
            del SESSIONS[token]
    return jsonify({"ok": True})


@app.route("/api/create", methods=["POST"])
def api_create():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    pid = data.get("playerId", "anon")
    display_name = (user["display_name"] if user else str(data.get("displayName") or "ผู้เล่น 1")).strip() or "ผู้เล่น 1"
    gtype = data.get("gameType", "snooker")
    if gtype not in ("snooker", "chess", "checkers"):
        gtype = "snooker"
    r = data.get("rule", "6")
    if r not in ("15", "6", "practice"):
        r = "6"
    now = time.time()
    with ROOMS_LOCK:
        _cleanup_expired_rooms(now)
        code = generate_room_code()
        board_init = create_initial_chess_board() if gtype == "chess" else (create_initial_checkers_board() if gtype == "checkers" else [])
        ROOMS[code] = {
            "code": code,
            "gameType": gtype,
            "status": "waiting",
            "mode": "online",
            "aiDifficulty": "medium",
            "rule": r,
            "players": [pid],
            "playerNames": [display_name, "ผู้เล่น 2"],
            "balls": create_initial_rack(r),
            "scores": [0, 0],
            "turn": 0,
            "onRed": True,
            "targetColor": "red",
            "stats": {"shots": 0, "pots": 0, "fouls": 0},
            "board": board_init,
            "boardTurn": 0,
            "boardLastMove": None,
            "boardCaptured": [[], []],
            "boardWinner": None,
            "boardMustContinue": None,
            "message": "พร้อมเริ่มเกม!",
            "version": 1,
            "shotSeq": 0,
            "lastShot": None,
            "remoteAim": None,
            "messages": [],
            "chatSeq": 0,
            "created": now,
            "updated": now,
        }
        return jsonify({"ok": True, "code": code, "room": ROOMS[code]})


@app.route("/api/join", methods=["POST"])
def api_join():
    data = request.get_json(silent=True) or {}
    user = _get_current_user(data)
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "anon")
    display_name = (user["display_name"] if user else str(data.get("displayName") or "ผู้เล่น 2")).strip() or "ผู้เล่น 2"
    now = time.time()
    with ROOMS_LOCK:
        _cleanup_expired_rooms(now)
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้องรหัสนี้ (หรือห้องหมดอายุแล้ว)"}), 404
        if pid not in room["players"]:
            if len(room["players"]) >= 2:
                return jsonify({"ok": False, "error": "ห้องนี้ผู้เล่นครบ 2 คนแล้ว"}), 400
            room["players"].append(pid)
            if len(room["playerNames"]) < 2:
                room["playerNames"].append(display_name)
            else:
                room["playerNames"][1] = display_name
        room["status"] = "playing"
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.route("/api/start_ai", methods=["POST"])
def api_start_ai():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    diff = data.get("difficulty", "medium")
    if diff not in ("easy", "medium", "hard"):
        diff = "medium"
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        room["mode"] = "ai"
        room["aiDifficulty"] = diff
        room["status"] = "playing"
        if len(room["playerNames"]) < 2:
            room["playerNames"].append("AI")
        else:
            room["playerNames"][1] = "AI"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.route("/api/start_game", methods=["POST"])
def api_start_game():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        room["status"] = "playing"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.route("/api/sync", methods=["POST"])
def api_sync():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "")
    last_chat_id = int(data.get("lastChatId") or 0)
    aim = data.get("aim")
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        room["updated"] = now
        if aim and isinstance(aim, dict) and "x" in aim and "y" in aim:
            if room["players"] and room["players"][0] == pid:
                room["remoteAim"] = {"from": 0, "x": aim["x"], "y": aim["y"]}
            elif len(room["players"]) > 1 and room["players"][1] == pid:
                room["remoteAim"] = {"from": 1, "x": aim["x"], "y": aim["y"]}
        new_msgs = [m for m in room.get("messages", []) if m["id"] > last_chat_id]
        return jsonify({"ok": True, "room": room, "newMessages": new_msgs})


@app.route("/api/chat_send", methods=["POST"])
def api_chat_send():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    sender_id = str(data.get("senderId") or "")
    sender_name = str(data.get("senderName") or "ผู้เล่น").strip()[:24]
    text = str(data.get("text") or "").strip()[:300]
    image = data.get("image")
    if image and (not isinstance(image, str) or not image.startswith("data:image/") or len(image) > 1_100_000):
        image = None
    if not text and not image:
        return jsonify({"ok": False, "error": "ข้อความว่างเปล่า"}), 400
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        room["chatSeq"] = room.get("chatSeq", 0) + 1
        msg = {
            "id": room["chatSeq"],
            "senderId": sender_id,
            "senderName": sender_name,
            "text": text,
            "image": image,
            "time": time.strftime("%H:%M", time.localtime(now)),
        }
        room.setdefault("messages", []).append(msg)
        if len(room["messages"]) > 60:
            room["messages"] = room["messages"][-60:]
        room["updated"] = now
        return jsonify({"ok": True, "msg": msg})


@app.route("/api/shoot", methods=["POST"])
def api_shoot():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        room["shotSeq"] = int(data.get("shotSeq") or (room["shotSeq"] + 1))
        room["lastShot"] = data.get("shot")
        room["updated"] = now
        return jsonify({"ok": True, "shotSeq": room["shotSeq"]})


@app.route("/api/update", methods=["POST"])
def api_update():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        inc_ver = int(data.get("version") or (room["version"] + 1))
        if inc_ver > room["version"]:
            room["version"] = inc_ver
        if "balls" in data:
            room["balls"] = data["balls"]
        if "scores" in data:
            room["scores"] = data["scores"]
        if "turn" in data:
            room["turn"] = data["turn"]
        if "onRed" in data:
            room["onRed"] = data["onRed"]
        if "targetColor" in data:
            room["targetColor"] = data["targetColor"]
        if "stats" in data:
            room["stats"] = data["stats"]
        if "message" in data:
            room["message"] = data["message"]
        room["updated"] = now
        return jsonify({"ok": True, "version": room["version"]})


@app.route("/api/reset", methods=["POST"])
def api_reset():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        r = room.get("rule", "6")
        room["balls"] = create_initial_rack(r)
        room["scores"] = [0, 0]
        room["turn"] = 0
        room["onRed"] = True
        room["targetColor"] = "red"
        room["stats"] = {"shots": 0, "pots": 0, "fouls": 0}
        room["message"] = "จัดลูกใหม่เรียบร้อยแล้ว"
        room["lastShot"] = None
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.route("/api/board/move", methods=["POST"])
def api_board_move():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        inc_ver = int(data.get("version") or (room["version"] + 1))
        if inc_ver > room["version"]:
            room["version"] = inc_ver
        if "board" in data:
            room["board"] = data["board"]
        if "boardTurn" in data:
            room["boardTurn"] = data["boardTurn"]
        if "boardLastMove" in data:
            room["boardLastMove"] = data["boardLastMove"]
        if "boardCaptured" in data:
            room["boardCaptured"] = data["boardCaptured"]
        if "boardWinner" in data:
            room["boardWinner"] = data["boardWinner"]
        if "boardMustContinue" in data:
            room["boardMustContinue"] = data["boardMustContinue"]
        if "message" in data:
            room["message"] = data["message"]
        room["updated"] = now
        return jsonify({"ok": True, "version": room["version"]})


@app.route("/api/board/reset", methods=["POST"])
def api_board_reset():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    now = time.time()
    with ROOMS_LOCK:
        room = ROOMS.get(code)
        if not room:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"}), 404
        gtype = room.get("gameType", "chess")
        room["board"] = create_initial_chess_board() if gtype == "chess" else create_initial_checkers_board()
        room["boardTurn"] = 0
        room["boardLastMove"] = None
        room["boardCaptured"] = [[], []]
        room["boardWinner"] = None
        room["boardMustContinue"] = None
        room["message"] = "เริ่มกระดานใหม่เรียบร้อยแล้ว"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


if __name__ == "__main__":
    print(f"NEXORA Lounge running at http://127.0.0.1:{PORT}")
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
