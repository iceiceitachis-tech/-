#!/usr/bin/env python3
# NEXORA Snooker Online Multiplayer, Spectator & AI - Flask Edition (Port 5000)
# Run directly: python nexora_snooker_flask.txt  -> http://127.0.0.1:5000
# PythonAnywhere WSGI: import `app` or `application` from this file.

import hashlib
import json
import os
import random
import string
import threading
import time
from flask import Flask, Response, jsonify, request

# ==============================================================================
# VIP / PRO ACCOUNT CREDENTIALS (EDIT USERNAME & PASSWORD HERE AT THE TOP)
# ==============================================================================
PRO_ACCOUNT_USERNAME = "vip_pro"
PRO_ACCOUNT_PASSWORD = "pro_password_123"
# ==============================================================================

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexora_data")
os.makedirs(DATA_DIR, exist_ok=True)
USERS_FILE = os.path.join(DATA_DIR, "users.json")

app = Flask(__name__)
application = app

USERS = {}
USERS_LOCK = threading.Lock()
ROOMS = {}
ROOMS_LOCK = threading.Lock()


def _hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()


def load_users():
    global USERS
    with USERS_LOCK:
        if os.path.exists(USERS_FILE):
            try:
                with open(USERS_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        USERS = loaded
            except Exception:
                USERS = {}
        pro_key = PRO_ACCOUNT_USERNAME.strip().lower()
        if pro_key:
            if pro_key not in USERS:
                USERS[pro_key] = {
                    "username": PRO_ACCOUNT_USERNAME.strip(),
                    "password_hash": _hash_pw(PRO_ACCOUNT_PASSWORD),
                    "best_score": 0,
                    "total_points": 0,
                    "wins": 0,
                    "games": 0,
                    "banned": False,
                    "ban_reason": "",
                    "is_pro_account": True,
                }
            else:
                USERS[pro_key]["username"] = PRO_ACCOUNT_USERNAME.strip()
                USERS[pro_key]["password_hash"] = _hash_pw(PRO_ACCOUNT_PASSWORD)
                USERS[pro_key]["banned"] = False
                USERS[pro_key]["ban_reason"] = ""
                USERS[pro_key]["is_pro_account"] = True
        save_users_unlocked()


def save_users_unlocked():
    try:
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(USERS, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def generate_room_code():
    chars = string.digits + string.ascii_uppercase
    while True:
        code = "".join(random.choices(chars, k=3))
        if code not in ROOMS:
            return code


def create_initial_rack(rule="6"):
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


def _cleanup_expired_rooms(now):
    expired = [k for k, v in ROOMS.items() if now - v.get("updated", now) > 7200]
    for k in expired:
        del ROOMS[k]


load_users()

HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>NEXORA Casino Snooker • Real-Time</title>
<style>
:root{color-scheme:dark;--gold:#f2c14e;--neon-pink:#ff2a85;--neon-cyan:#00f0ff;--panel:#19121e;--muted:#c7bfd4;--chalk:#2c82c9}
*{box-sizing:border-box}
body{
 margin:0;
 background:radial-gradient(circle at 20% 10%, #3a1233 0%, #160c1d 45%, #09060e 100%);
 color:#f8f5ff;font-family:system-ui,-apple-system,sans-serif;touch-action:pan-y;min-height:100vh;
}
header{
 padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;
 background:rgba(14,8,22,0.85);border-bottom:1px solid rgba(242,193,78,0.28);backdrop-filter:blur(8px);
}
.brand{font-size:clamp(22px,4vw,30px);font-weight:900;letter-spacing:3px;color:var(--gold);text-shadow:0 0 18px rgba(242,193,78,0.45)}
.sub{font-size:12px;color:var(--muted)}
main{max-width:1200px;margin:auto;padding:12px 12px 24px}

.auth-box, .lobby-box{
 max-width:470px;margin:24px auto;background:linear-gradient(160deg,#23132c,#130b19);
 border:1.5px solid rgba(242,193,78,0.45);border-radius:18px;padding:24px;
 box-shadow:0 22px 60px rgba(0,0,0,0.75), 0 0 25px rgba(255,42,133,0.12);text-align:center;
}
.auth-field{width:100%;padding:12px 14px;margin-bottom:12px;background:#0b0610;border:1.5px solid #49335c;border-radius:10px;color:#fff;font-size:15px}
.auth-field:focus{outline:none;border-color:var(--gold)}

.lobby-title{font-size:22px;font-weight:900;color:var(--gold);margin-bottom:6px}
.lobby-desc{font-size:13px;color:var(--muted);margin-bottom:18px}
.lobby-section{background:rgba(10,6,16,0.75);border:1px solid #392447;border-radius:12px;padding:16px;margin-bottom:16px}
.code-display{font-size:44px;font-weight:900;letter-spacing:10px;color:#fff;background:#08050c;border:2px dashed var(--gold);border-radius:12px;padding:12px;margin:12px 0;font-family:monospace}
.code-input{width:160px;text-align:center;font-size:28px;font-weight:900;letter-spacing:8px;text-transform:uppercase;background:#08050c;color:var(--gold);border:2px solid #6a4c7d;border-radius:10px;padding:10px;font-family:monospace}
.code-input:focus{outline:none;border-color:var(--gold)}
.btn-group{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:12px}
.status-badge{display:inline-block;padding:4px 12px;border-radius:20px;font-size:12px;font-weight:700;background:#2e183d;color:#ffd875;margin-bottom:10px}

.hidden{display:none!important}
.scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;margin:5px 0 10px}
.score{background:linear-gradient(145deg,#251530,#140b1b);border:1.5px solid #4c335e;border-radius:12px;padding:10px;text-align:center;transition:all .18s}
.score.active-turn{border-color:var(--gold);box-shadow:0 0 18px rgba(242,193,78,0.45)}
.score strong{display:block;font-size:clamp(24px,4vw,36px);color:var(--gold)}
.score small{color:var(--muted)}
.turn{align-self:center;text-align:center;color:#ffe49c;font-weight:800;font-size:14px;background:#1d1026;padding:8px 14px;border-radius:10px;border:1px solid #593b6e}

.stage{background:#120b18;border:1.5px solid #523666;border-radius:16px;padding:8px;box-shadow:0 18px 50px rgba(0,0,0,0.85);position:relative;transition:all .25s ease}
canvas{display:block;width:100%;height:auto;aspect-ratio:1.72/1;border-radius:10px;touch-action:none}

.top-table-actions{
 position:absolute;top:14px;right:14px;z-index:20;
 display:flex;gap:8px;align-items:center;flex-wrap:wrap;
}
.cam-pill-btn, .fs-btn{
 background:rgba(18,10,25,0.92);backdrop-filter:blur(6px);
 border:1.5px solid var(--gold);color:var(--gold);
 border-radius:10px;padding:7px 12px;font-size:12px;font-weight:800;
 min-height:34px;cursor:pointer;box-shadow:0 4px 15px rgba(0,0,0,0.65);
 display:flex;align-items:center;gap:6px;
}
.cam-pill-btn.cue-active{background:linear-gradient(135deg,#8c1d56,#4f0e30);border-color:#ff75b5;color:#fff}
.cam-pill-btn:hover, .fs-btn:hover{background:#2d193d;color:#fff}

.fs-score-left, .fs-score-right, .fs-turn-topleft, .fs-chalk-left{
 display:none;position:fixed;z-index:25;
 background:rgba(16,9,24,0.9);backdrop-filter:blur(8px);
 border:1.5px solid #65457d;border-radius:10px;padding:6px 13px;
 font-size:12px;font-weight:700;color:#fff;pointer-events:none;
 align-items:center;gap:6px;box-shadow:0 4px 16px rgba(0,0,0,0.75);
}
.fs-turn-topleft{top:10px;left:12px;border-color:rgba(242,193,78,0.75);color:#ffe49c;white-space:nowrap}
.fs-chalk-left{
 top:50%;left:10px;transform:translateY(-50%);
 pointer-events:auto;flex-direction:column;padding:8px 9px;gap:5px;
 background:linear-gradient(145deg,#1976d2,#0d47a1)!important;
 border:1.5px solid #64b5f6!important;color:#fff!important;
 cursor:pointer;box-shadow:0 4px 16px rgba(13,71,161,0.75);
}
.fs-chalk-left:active{transform:translateY(-50%) scale(.96)}
.fs-chalk-pct{font-size:11px;font-weight:900;color:#dff3ff}

.fs-score-left{bottom:10px;left:12px;border-color:rgba(242,193,78,0.65)}
.fs-score-right{bottom:10px;right:12px;border-color:rgba(242,193,78,0.65)}
.fs-score-left b, .fs-score-right b{color:var(--gold);font-size:16px;font-weight:900}
.fs-active{border-color:var(--gold)!important;box-shadow:0 0 16px rgba(242,193,78,0.45)}

.stage.is-fullscreen{
 position:fixed!important;inset:0!important;z-index:9999!important;
 width:100vw!important;height:100vh!important;margin:0!important;
 padding:42px 84px 42px 84px!important;
 border-radius:0!important;border:none!important;background:#08050d!important;
 display:flex!important;align-items:center!important;justify-content:center!important;
}
.stage.is-fullscreen canvas{
 width:auto!important;height:auto!important;
 max-width:100%!important;max-height:100%!important;
 aspect-ratio:1.72/1!important;
 box-shadow:0 0 45px rgba(0,0,0,0.95);
}
.stage.is-fullscreen .fs-score-left,
.stage.is-fullscreen .fs-score-right,
.stage.is-fullscreen .fs-turn-topleft,
.stage.is-fullscreen .fs-chalk-left{display:flex}

.spectator-mode .compact-dock,
.spectator-mode #rack,
.spectator-mode .fs-chalk-left{display:none!important}

.compact-dock{
 display:flex;justify-content:space-between;align-items:center;gap:10px;
 flex-wrap:wrap;margin-top:10px;background:#1a1024;border:1px solid #432b57;
 border-radius:12px;padding:10px 12px;
}
.compact-left{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.compact-right{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-left:auto}
.blue-chalk-btn{
 background:linear-gradient(135deg,#1976d2,#0d47a1)!important;
 border:1.5px solid #64b5f6!important;color:#fff!important;
 font-weight:800;padding:10px 14px;border-radius:10px;cursor:pointer;
 box-shadow:0 4px 14px rgba(25,118,210,0.4);
}
.blue-chalk-btn:hover{background:linear-gradient(135deg,#2196f3,#1565c0)!important}
.pull-power-pad{
 display:flex;align-items:center;gap:8px;background:#0f0816;
 border:1.5px solid var(--gold);border-radius:10px;padding:7px 12px;
 user-select:none;touch-action:none;cursor:ns-resize;
}
.pull-power-pad.pulling{background:#2d1c10;box-shadow:0 0 14px rgba(242,193,78,0.45)}

.controls{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px}
button,select{background:#291938;color:#fff;border:1px solid #65457d;border-radius:10px;padding:11px 10px;font-size:13px;font-weight:700;min-height:44px;cursor:pointer;transition:transform .1s,background .15s}
button:hover{background:#3a244f}
button:active{transform:scale(.97)}
button.primary{background:linear-gradient(135deg,#b58724,#7c5910);border-color:var(--gold);color:#fff}
button.ai-btn{background:linear-gradient(135deg,#9e1f5a,#5c0f33);border-color:#ff69b0;color:#fff}
button.danger{background:#661f2c;border-color:#b83b50}

.panel{margin-top:10px;background:#1b1026;border:1px solid #442b59;border-radius:12px;padding:12px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.row label{font-size:13px;color:var(--muted)}
input[type=range]{width:min(190px,42vw);accent-color:var(--gold)}

.chalk-meter-wrap{display:flex;align-items:center;gap:8px;background:#100917;padding:5px 10px;border-radius:9px;border:1px solid #3c274f}
.chalk-bar-bg{width:80px;height:9px;background:#08050c;border-radius:99px;overflow:hidden;border:1px solid #4b3261}
.chalk-bar-fill{height:100%;width:100%;background:linear-gradient(90deg,#2c82c9,#5ec2ff);transition:width .2s}

#message{color:#ffe082;min-height:24px;font-weight:700;font-size:15px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}
.stat{background:#100917;border-radius:8px;padding:8px;text-align:center;font-size:12px;color:var(--muted)}
.stat b{display:block;color:#fff;font-size:18px}
.pill{background:#150b21;border:1px solid var(--gold);color:var(--gold);padding:4px 10px;border-radius:8px;font-family:monospace;font-weight:800;font-size:13px}
.pro-tag{background:linear-gradient(135deg,#ff2a85,#ff9900);color:#fff;padding:3px 9px;border-radius:99px;font-size:11px;font-weight:900;letter-spacing:1px}
.spec-tag{background:linear-gradient(135deg,#00b4d8,#0077b6);color:#fff;padding:3px 9px;border-radius:99px;font-size:11px;font-weight:900;letter-spacing:1px}

.winner-modal{
 position:fixed;inset:0;z-index:10000;background:rgba(6,3,10,0.88);backdrop-filter:blur(8px);
 display:flex;align-items:center;justify-content:center;padding:16px;
}
.winner-card{
 max-width:440px;width:100%;background:linear-gradient(160deg,#2b1538,#140a1c);
 border:2px solid var(--gold);border-radius:20px;padding:26px;text-align:center;
 box-shadow:0 0 50px rgba(242,193,78,0.35);
}

@media(max-width:780px){
 .controls{grid-template-columns:repeat(2,minmax(0,1fr))}
 .compact-right{width:100%;margin-left:0;justify-content:space-between}
}
@media(max-width:650px){
 .stage{padding:4px}
 button,select{font-size:13px;padding:9px 8px}
 .top-table-actions{top:8px;right:8px;gap:5px}
 .cam-pill-btn, .fs-btn{padding:5px 9px;font-size:11px;min-height:30px}
 .stage.is-fullscreen{padding:38px 68px 38px 68px!important}
 .fs-chalk-left{left:6px;padding:7px 7px;font-size:10px}
 .fs-turn-topleft{top:8px;left:10px;padding:5px 10px;font-size:11px}
 .fs-score-left, .fs-score-right{bottom:8px;padding:5px 10px;font-size:11px}
 .fs-score-left{left:10px}
 .fs-score-right{right:10px}
 .fs-score-left b, .fs-score-right b{font-size:14px}
}
</style>
</head>
<body>
<header>
 <div>
  <div class="brand">NEXORA CASINO</div>
  <div class="sub">REAL-TIME SNOOKER • PORT 5000 • SPECTATOR, IN-GAME ANTI-CHEAT & PRO SYSTEM</div>
 </div>
 <div id="headerUserBar" class="hidden" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
  <span class="pill" id="topUserInfo">ผู้ใช้: --- • แต้มสูงสุด: 0</span>
  <span class="pro-tag hidden" id="topProBadge">★ PRO AUTO-AIM</span>
  <span class="spec-tag hidden" id="topSpecBadge">👁 ผู้ชม 3D</span>
  <span class="pill hidden" id="topRoomCode">ห้อง: ---</span>
  <button id="btnLogout" style="min-height:34px;padding:5px 10px;font-size:12px">ออกจากระบบ</button>
 </div>
</header>

<main>
 <div id="authScreen" class="auth-box">
  <div class="lobby-title">NEXORA VIP CASINO LOUNGE</div>
  <div class="lobby-desc">เข้าสู่ระบบเพื่อบันทึกแต้มสูงสุดและเข้าเล่นแบบเรียลไทม์</div>

  <div id="loginForm">
   <input id="loginUser" class="auth-field" placeholder="ชื่อผู้ใช้" autocomplete="off">
   <input id="loginPass" type="password" class="auth-field" placeholder="รหัสผ่าน">
   <button class="primary" id="btnDoLogin" style="width:100%;font-size:16px">เข้าสู่ระบบ</button>
  </div>

  <div id="authError" style="color:#ff6e8a;font-size:13px;font-weight:700;margin-top:12px;min-height:20px"></div>
 </div>

 <div id="lobbyScreen" class="lobby-box hidden">
  <div class="lobby-title">เข้าสู่โต๊ะสนุกเกอร์คาสิโน</div>
  <div class="lobby-desc">สร้างห้องรหัส 3 ตัวเล่นกับเพื่อนแบบเรียลไทม์ หรือเล่นกับ AI ได้ทันที</div>

  <div class="lobby-section">
   <div style="font-weight:700;margin-bottom:8px;color:#fff">1. สร้างห้องใหม่ (ฝั่ง 1)</div>
   <div class="row" style="justify-content:center;margin-bottom:10px">
    <label>กติกา:</label>
    <select id="lobbyRule">
     <option value="15">15 ลูกแดง</option>
     <option value="6" selected>6 ลูกแดง (จบไว)</option>
     <option value="practice">ฝึกซ้อม</option>
    </select>
   </div>
   <button class="primary" id="btnCreateRoom" style="width:100%">+ สร้างห้องเกมใหม่</button>
  </div>

  <div class="lobby-section" style="margin-bottom:0">
   <div style="font-weight:700;margin-bottom:8px;color:#fff">2. เข้าร่วมห้องเพื่อน (ฝั่ง 2 / ผู้ชม)</div>
   <div style="display:flex;gap:8px;justify-content:center;align-items:center">
    <input id="inputRoomCode" class="code-input" maxlength="3" placeholder="รหัส" autocomplete="off">
    <button class="primary" id="btnJoinRoom">เข้าห้อง</button>
   </div>
   <div style="font-size:11px;color:var(--muted);margin-top:8px">หากห้องมีผู้เล่นครบ 2 คนแล้ว จะเข้าสู่ฐานะผู้ชม (เลื่อนดู 3 มิติได้อิสระ)</div>
   <div id="lobbyError" style="color:#ff7b93;font-size:13px;margin-top:6px;min-height:18px"></div>
  </div>
 </div>

 <div id="waitScreen" class="lobby-box hidden">
  <div class="status-badge" id="waitStatus">กำลังรอฝั่งที่ 2...</div>
  <div class="lobby-title">รหัสห้องของคุณ</div>
  <div class="code-display" id="displayRoomCode">---</div>
  <div class="lobby-desc" id="waitDesc">ส่งรหัส 3 ตัวนี้ให้เพื่อนกรอกในหน้าแรก เพื่อเข้าเล่นแบบเรียลไทม์</div>

  <div class="lobby-section">
   <div style="font-size:13px;color:var(--muted);margin-bottom:8px">เริ่มแข่งกับ AI ได้ทันทีโดยไม่ต้องรอครบ 2 คน</div>
   <div class="row" style="justify-content:center;margin-bottom:10px">
    <label>ระดับ AI:</label>
    <select id="waitAiDiff">
     <option value="easy">ง่าย</option>
     <option value="medium" selected>ปานกลาง</option>
     <option value="hard">ยาก</option>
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
   <div class="score" id="cardP1"><small id="p1name">ฝั่ง 1</small><strong id="score1">0</strong><small>คะแนนเรียลไทม์</small></div>
   <div class="turn" id="turn">ตาฝั่ง 1</div>
   <div class="score" id="cardP2"><small id="p2name">ฝั่ง 2</small><strong id="score2">0</strong><small>คะแนนเรียลไทม์</small></div>
  </div>

  <div class="stage" id="tableStage">
   <div class="fs-turn-topleft" id="fsTurn">ตาของคุณ!</div>
   <button class="fs-chalk-left" id="fsBtnChalk" title="ฝนหัวไม้คิว">
    <span>🟦 ฝนหัว</span>
    <span class="fs-chalk-pct" id="fsChalkPct">100%</span>
   </button>
   <div class="fs-score-left" id="fsCardP1">
    <span id="fsP1Label">ฝั่ง 1</span>: <b id="fsScore1">0</b>
   </div>
   <div class="fs-score-right" id="fsCardP2">
    <span id="fsP2Label">ฝั่ง 2</span>: <b id="fsScore2">0</b>
   </div>

   <div class="top-table-actions">
    <button class="cam-pill-btn cue-active" id="btnToggleCam" title="สลับมุมมองโต๊ะ">🎱 มุมมอง: ขอบโต๊ะ & ก้มแทง 3D</button>
    <button class="fs-btn" id="btnFullscreen" title="ขยายโต๊ะเต็มหน้าจอ">⛶ ขยายเต็มจอ</button>
   </div>
   <canvas id="table" width="1200" height="700"></canvas>
  </div>

  <div class="compact-dock" id="compactDock">
   <div class="compact-left">
    <button class="blue-chalk-btn" id="btnChalk">🟦 ฝนหัวไม้คิว</button>
    <div class="chalk-meter-wrap" title="ความพร้อมของหัวคิวหลังฝนชอล์ก">
     <span style="font-size:12px;color:#8fd3ff;font-weight:700">หัวคิว</span>
     <div class="chalk-bar-bg"><div class="chalk-bar-fill" id="chalkBar"></div></div>
     <span id="chalkPct" style="font-size:12px;font-weight:800;color:#bce6ff">100%</span>
    </div>
   </div>

   <div class="compact-right">
    <div class="pull-power-pad" id="pullPowerPad" title="ลากถอยหลังเพื่อเพิ่มขนาดแรงแทง">
     <span style="font-size:12px;color:#ffe082;font-weight:800">↕ ลากถอยหลังเพิ่มแรง:</span>
     <b id="pullPowerVal" style="color:#ffd56b;font-size:15px;min-width:42px;text-align:right">55%</b>
    </div>
    <label for="power" style="font-size:12px;color:var(--muted)">แรงแทง</label>
    <input id="power" type="range" min="10" max="100" value="55">
    <label style="font-size:12px;color:var(--muted)"><input id="guide" type="checkbox" checked> เส้นช่วยเล็ง</label>
   </div>
  </div>

  <div class="controls">
   <button class="primary" id="rack">จัดลูกใหม่</button>
   <button id="replay">ดูรีเพลย์ล่าสุด</button>
   <button id="sound">เสียง: เปิด</button>
   <button class="danger" id="leaveGame">ออกจากห้อง</button>
  </div>

  <div class="panel">
   <div id="message">บรรยากาศแสงสีคาสิโนเรียลไทม์ • คะแนนและตำแหน่งลูกอัปเดตตรงกันทั้งสองฝั่ง</div>
   <div class="stats">
    <div class="stat">จำนวนครั้งที่แทง<b id="shots">0</b></div>
    <div class="stat">ลูกลงหลุม<b id="pots">0</b></div>
    <div class="stat">ฟาวล์<b id="fouls">0</b></div>
   </div>
  </div>
 </div>
</main>

<div id="winnerModal" class="winner-modal hidden">
 <div class="winner-card">
  <div style="font-size:13px;color:#ff85be;font-weight:800;letter-spacing:2px">CLEAR TABLE • GAME OVER</div>
  <div class="lobby-title" id="winnerTitle" style="font-size:26px;margin-top:6px">ผู้ชนะคือ ---</div>
  <div id="winnerScoresText" style="font-size:18px;font-weight:800;color:#ffe082;margin:12px 0">ฝั่ง 1: 0 | ฝั่ง 2: 0</div>
  <div id="winnerSubText" style="font-size:13px;color:var(--muted);margin-bottom:18px">แต้มสูงสุดของบัญชีถูกบันทึกเรียบร้อยแล้ว</div>
  <div class="btn-group">
   <button class="primary" id="btnPlayAgainAfterWin" style="flex:1">เล่นรอบใหม่บนโต๊ะนี้</button>
   <button id="btnCloseWinnerModal" style="flex:1">ดูโต๊ะต่อ</button>
  </div>
 </div>
</div>

<script>
(()=>{
"use strict";
const canvas = document.getElementById('table'), ctx = canvas.getContext('2d');
const W = 1200, H = 700, table = {x:95, y:65, w:1010, h:570}, R = 11, roll = 13.5;
const pockets = [[95,65],[600,65],[1105,65],[95,635],[600,635],[1105,635]];
const values = {red:1, yellow:2, green:3, brown:4, blue:5, pink:6, black:7};
const colors = {white:'#f5f2df', red:'#d72d32', yellow:'#f5d33d', green:'#16854c', brown:'#8a522f', blue:'#347bd0', pink:'#ed9ab5', black:'#17191b'};

let currentUser = null;
let isProAccount = false;
let isSpectator = false;
let roomCode = null;
let myRole = 0;
let playerId = 'p_' + Math.random().toString(36).slice(2, 10);
let gameMode = 'online';
let aiDifficulty = 'medium';
let rule = '6';
let pollTimer = null;
let liveSyncTimer = null;
let lastShotSeq = 0;
let stateVersion = 0;
let isExpanded = false;
let viewMode = 'cue3d';
let gameEndedShown = false;

let railOrbitAngle = Math.PI / 2;
let railHeight = 530;
let railRadiusX = 1180;
let railRadiusY = 920;
let camPos = {x: table.x + table.w * 0.5, y: table.y + table.h + 920, z: 530};
let camYaw = -Math.PI / 2;
let camPitch = 0.44;
let stanceState = 'rail';
let bendFactor = 0;

let chalkLevel = 100;
let chalkAnim = 0;
let miscueShake = 0;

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
function isMyTurnNow(){
 if(isSpectator) return false;
 return (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
}
function isInActiveMatch(){
 return Boolean(roomCode) && !isSpectator && !$('gameScreen').classList.contains('hidden');
}

async function reportCheatBan(reason){
 if(!currentUser || isProAccount || !isInActiveMatch()) return;
 try{
  const res = await api('/api/anticheat/ban', {
   username: currentUser.username,
   reason
  });
  if(res.banned){
   stopPolling();
   stopLiveSync();
   currentUser = null;
   isProAccount = false;
   isSpectator = false;
   roomCode = null;
   showScreen('authScreen');
   $('authError').textContent = 'บัญชีถูกแบนถาวรจากระบบกันโปรขณะแข่งขัน: ' + (res.reason || reason);
  }
 }catch(e){}
}

function installAntiCheatGuard(){
 window.addEventListener('keydown', e => {
  if(!isInActiveMatch() || isProAccount) return;
  if(e.key === 'F12' || (e.ctrlKey && e.shiftKey && ['I','J','C'].includes(e.key.toUpperCase())) || (e.metaKey && e.altKey && e.key.toUpperCase() === 'I')){
   reportCheatBan('ตรวจพบความพยายามเปิดเครื่องมือช่วยเล่น/DevTools ระหว่างแข่ง');
  }
 });

 let lastCheatCheck = performance.now();
 setInterval(() => {
  const now = performance.now();
  const elapsed = now - lastCheatCheck;
  lastCheatCheck = now;
  if(!isInActiveMatch() || isProAccount) return;
  if(elapsed < 320 || elapsed > 5000){
   reportCheatBan('ตรวจพบความผิดปกติของความเร็วเวลา/สคริปต์ช่วยเล่นระหว่างแข่ง');
  }
  if(typeof window.__NEXORA_AUTO_AIM__ !== 'undefined' || typeof window.cheat !== 'undefined' || typeof window.aimbot !== 'undefined'){
   reportCheatBan('ตรวจพบตัวแปรหรือสคริปต์ช่วยแทงภายนอกระหว่างแข่ง');
  }
 }, 1000);
}
installAntiCheatGuard();

function setPowerValue(val){
 if(isSpectator) return;
 if(!currentUser) return;
 const num = Number(val);
 if(!Number.isFinite(num)){
  if(!isProAccount && isInActiveMatch()) reportCheatBan('ตรวจพบค่าความแรงผิดปกติจากภายนอก');
  return;
 }
 power = Math.max(10, Math.min(100, Math.round(num)));
 $('power').value = power;
 $('pullPowerVal').textContent = power + '%';
}

const pullPad = $('pullPowerPad');
let pullDragState = null;

pullPad.addEventListener('pointerdown', e => {
 if(isSpectator) return;
 ensureAudio();
 pullDragState = { startX: e.clientX, startY: e.clientY, startPower: power };
 pullPad.classList.add('pulling');
 pullPad.setPointerCapture(e.pointerId);
 e.preventDefault();
});

pullPad.addEventListener('pointermove', e => {
 if(!pullDragState || isSpectator) return;
 const pullBackDelta = (e.clientY - pullDragState.startY) * 0.65 + (pullDragState.startX - e.clientX) * 0.65;
 setPowerValue(pullDragState.startPower + pullBackDelta);
});

pullPad.addEventListener('pointerup', () => {
 if(!pullDragState) return;
 pullDragState = null;
 pullPad.classList.remove('pulling');
});

pullPad.addEventListener('pointercancel', () => {
 pullDragState = null;
 pullPad.classList.remove('pulling');
});

function ensureAudio(){
 if(!sound) return null;
 try{
  if(!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if(audioCtx.state === 'suspended') audioCtx.resume();
  if(!noiseBuffer){
   const len = Math.floor(audioCtx.sampleRate * 1.0);
   noiseBuffer = audioCtx.createBuffer(1, len, audioCtx.sampleRate);
   const data = noiseBuffer.getChannelData(0);
   for(let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
  }
  return audioCtx;
 }catch(e){ return null; }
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
  gain.gain.linearRampToValueAtTime(0.45, now + offset + 0.015);
  gain.gain.exponentialRampToValueAtTime(0.005, now + offset + 0.075);
  src.connect(filter); filter.connect(gain); gain.connect(ctxA.destination);
  src.start(now + offset); src.stop(now + offset + 0.08);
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
 osc.connect(gain); gain.connect(ctxA.destination);
 osc.start(now); osc.stop(now + 0.1);

 const snap = ctxA.createBufferSource();
 snap.buffer = noiseBuffer;
 const hp = ctxA.createBiquadFilter();
 hp.type = 'highpass'; hp.frequency.setValueAtTime(1100, now);
 const snapGain = ctxA.createGain();
 snapGain.gain.setValueAtTime(vol * 0.65, now);
 snapGain.gain.exponentialRampToValueAtTime(0.002, now + 0.035);
 snap.connect(hp); hp.connect(snapGain); snapGain.connect(ctxA.destination);
 snap.start(now); snap.stop(now + 0.04);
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
 osc.connect(gain); gain.connect(ctxA.destination);
 osc.start(now); osc.stop(now + 0.055);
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
 osc.connect(gain); gain.connect(ctxA.destination);
 osc.start(now); osc.stop(now + 0.08);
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
 sub.connect(subGain); subGain.connect(ctxA.destination);
 sub.start(now); sub.stop(now + 0.26);

 const rollNoise = ctxA.createBufferSource();
 rollNoise.buffer = noiseBuffer;
 const lp = ctxA.createBiquadFilter();
 lp.type = 'lowpass'; lp.frequency.setValueAtTime(520, now + 0.03);
 const rGain = ctxA.createGain();
 rGain.gain.setValueAtTime(0.55, now + 0.03);
 rGain.gain.exponentialRampToValueAtTime(0.002, now + 0.28);
 rollNoise.connect(lp); lp.connect(rGain); rGain.connect(ctxA.destination);
 rollNoise.start(now + 0.03); rollNoise.stop(now + 0.29);
}

function getRailPointAtAngle(ang){
 const cx = table.x + table.w * 0.5;
 const cy = table.y + table.h * 0.5;
 return {
  x: cx + Math.cos(ang) * railRadiusX,
  y: cy + Math.sin(ang) * railRadiusY,
  z: railHeight
 };
}

function updateStanceCamera(dt){
 const myTurn = isMyTurnNow();
 const c = cue();

 if(isSpectator || moving || !myTurn || !c){
  stanceState = 'rail';
  bendFactor += (0 - bendFactor) * Math.min(1, dt * 8);
  const railPt = getRailPointAtAngle(railOrbitAngle);
  const lerpK = Math.min(1, dt * 4.5);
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

 stanceState = 'bent_cue';
 bendFactor += (1 - bendFactor) * Math.min(1, dt * 7);
 const cueApproachX = c.x - Math.cos(aimAngle) * 245;
 const cueApproachY = c.y - Math.sin(aimAngle) * 245;
 const cueLowZ = 115;

 const moveK = Math.min(1, dt * 7.5);
 camPos.x += (cueApproachX - camPos.x) * moveK;
 camPos.y += (cueApproachY - camPos.y) * moveK;
 camPos.z += (cueLowZ - camPos.z) * moveK;

 let diffYaw = aimAngle - camYaw;
 while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
 while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
 camYaw += diffYaw * Math.min(1, dt * 11);
 camPitch += (0.24 - camPitch) * Math.min(1, dt * 9);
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
  $('chalkBar').style.background = 'linear-gradient(90deg,#2c82c9,#5ec2ff)';
 }
}

function triggerChalkAction(){
 if(isSpectator) return;
 ensureAudio();
 chalkLevel = 100;
 chalkAnim = 1.0;
 updateChalkUI();
 playChalkSFX();
 say('ฝนหัวไม้คิวเรียบร้อย • หัวคิวพร้อมแทงแม่นยำ 100%');
}

$('btnChalk').onclick = triggerChalkAction;
$('fsBtnChalk').onclick = triggerChalkAction;

$('btnToggleCam').onclick = () => {
 viewMode = (viewMode === 'cue3d') ? 'top2d' : 'cue3d';
 const btn = $('btnToggleCam');
 if(viewMode === 'cue3d'){
  btn.textContent = '🎱 มุมมอง: ขอบโต๊ะ & ก้มแทง 3D';
  btn.classList.add('cue-active');
  say(isSpectator ? 'โหมดผู้ชม 3 มิติ • ลากเลื่อนดูรอบโต๊ะได้อิสระ' : 'มุมมองแสงสีคาสิโน • ไม่มีตัวละครบังทาง');
 } else {
  btn.textContent = '📐 มุมมอง: มุมสูง 2D';
  btn.classList.remove('cue-active');
  say('เปลี่ยนเป็นมุมมองสูง 2D • เห็นภาพรวมทั้งโต๊ะชัดเจน');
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
 if(!document.fullscreenElement && isExpanded) setFullscreenUI(false);
});

function showScreen(name){
 ['authScreen', 'lobbyScreen', 'waitScreen', 'gameScreen'].forEach(s => $(s).classList.add('hidden'));
 $(name).classList.remove('hidden');
 if(name === 'authScreen'){
  $('headerUserBar').classList.add('hidden');
  if(isExpanded) setFullscreenUI(false);
 } else if(currentUser){
  $('headerUserBar').classList.remove('hidden');
  $('topUserInfo').textContent = `ผู้ใช้: ${currentUser.username} • แต้มสูงสุด: ${currentUser.best_score || 0}`;
  $('topProBadge').classList.toggle('hidden', !isProAccount || isSpectator);
  $('topSpecBadge').classList.toggle('hidden', !isSpectator);
  if(name === 'gameScreen'){
   $('topRoomCode').classList.remove('hidden');
   $('topRoomCode').textContent = 'ห้อง: ' + roomCode;
  } else {
   $('topRoomCode').classList.add('hidden');
   if(isExpanded) setFullscreenUI(false);
  }
 }
}

async function api(path, payload = null){
 const opts = payload ? {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify(payload)
 } : {method: 'GET'};
 const res = await fetch(path, opts);
 return await res.json();
}

$('btnDoLogin').onclick = async () => {
 ensureAudio();
 const username = $('loginUser').value.trim();
 const password = $('loginPass').value;
 $('authError').textContent = '';
 const res = await api('/api/auth/login', {username, password});
 if(res.ok){
  currentUser = res.user;
  isProAccount = !!res.user.is_pro_account;
  isSpectator = false;
  showScreen('lobbyScreen');
 } else {
  $('authError').textContent = res.error || 'เข้าสู่ระบบไม่สำเร็จ';
 }
};

$('loginPass').addEventListener('keydown', e => {
 if(e.key === 'Enter') $('btnDoLogin').click();
});

$('btnLogout').onclick = () => {
 stopPolling();
 stopLiveSync();
 clearTimeout(aiTimeout);
 currentUser = null;
 isProAccount = false;
 isSpectator = false;
 $('gameScreen').classList.remove('spectator-mode');
 roomCode = null;
 moving = false;
 $('loginUser').value = '';
 $('loginPass').value = '';
 showScreen('authScreen');
};

$('btnCreateRoom').onclick = async () => {
 ensureAudio();
 $('lobbyError').textContent = '';
 rule = $('lobbyRule').value;
 isSpectator = false;
 $('gameScreen').classList.remove('spectator-mode');
 try {
  const res = await api('/api/create', {playerId, username: currentUser.username, rule});
  if(res.ok){
   roomCode = res.code;
   myRole = 0;
   $('displayRoomCode').textContent = roomCode;
   $('waitStatus').textContent = 'กำลังรอฝั่งที่ 2... (1/2)';
   $('btnStartFriend').classList.add('hidden');
   showScreen('waitScreen');
   startPolling();
  }
 } catch(e){ $('lobbyError').textContent = 'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'; }
};

$('btnJoinRoom').onclick = async () => {
 ensureAudio();
 const code = $('inputRoomCode').value.trim().toUpperCase();
 if(code.length !== 3){
  $('lobbyError').textContent = 'กรุณาใส่รหัสห้องให้ครบ 3 ตัวอักษร/ตัวเลข';
  return;
 }
 $('lobbyError').textContent = '';
 try {
  const res = await api('/api/join', {code, playerId, username: currentUser.username});
  if(res.ok){
   roomCode = code;
   isSpectator = !!res.spectator;
   myRole = isSpectator ? -1 : 1;
   $('gameScreen').classList.toggle('spectator-mode', isSpectator);
   viewMode = 'cue3d';
   $('btnToggleCam').textContent = '🎱 มุมมอง: ขอบโต๊ะ & ก้มแทง 3D';
   $('btnToggleCam').classList.add('cue-active');
   gameEndedShown = false;
   applyServerState(res.room);
   showScreen('gameScreen');
   startPolling();
   if(!isSpectator) startLiveSync();
  } else {
   $('lobbyError').textContent = res.error || 'ไม่พบห้องนี้';
  }
 } catch(e){ $('lobbyError').textContent = 'เกิดข้อผิดพลาดในการเข้าห้อง'; }
};

$('btnPlayAI').onclick = async () => {
 if(isSpectator) return;
 ensureAudio();
 aiDifficulty = $('waitAiDiff').value;
 const res = await api('/api/start_ai', {code: roomCode, playerId, difficulty: aiDifficulty});
 if(res.ok){
  gameEndedShown = false;
  applyServerState(res.room);
  showScreen('gameScreen');
  startLiveSync();
 }
};

$('btnStartFriend').onclick = async () => {
 if(isSpectator) return;
 ensureAudio();
 const res = await api('/api/start_game', {code: roomCode, playerId});
 if(res.ok){
  gameEndedShown = false;
  applyServerState(res.room);
  showScreen('gameScreen');
  startLiveSync();
 }
};

function leaveRoom(){
 stopPolling();
 stopLiveSync();
 clearTimeout(aiTimeout);
 roomCode = null;
 isSpectator = false;
 $('gameScreen').classList.remove('spectator-mode');
 moving = false;
 $('winnerModal').classList.add('hidden');
 if(isExpanded) setFullscreenUI(false);
 showScreen('lobbyScreen');
}
$('btnLeaveWait').onclick = leaveRoom;
$('leaveGame').onclick = leaveRoom;

function startPolling(){
 stopPolling();
 pollTimer = setInterval(syncTick, 140);
}
function stopPolling(){
 if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
}

function startLiveSync(){
 stopLiveSync();
 if(isSpectator) return;
 liveSyncTimer = setInterval(async () => {
  if(!roomCode || !currentUser || isSpectator) return;
  if(moving || (gameMode === 'online' && player === myRole) || (gameMode === 'ai' && myRole === 0 && player === 0)){
   try{
    await api('/api/live_frame', {
     code: roomCode,
     playerId,
     balls,
     scores,
     turn: player,
     onRed,
     targetColor,
     stats,
     moving
    });
   }catch(e){}
  }
 }, 120);
}
function stopLiveSync(){
 if(liveSyncTimer){ clearInterval(liveSyncTimer); liveSyncTimer = null; }
}

async function syncTick(){
 if(!roomCode) return;
 try {
  const isMyTurn = isMyTurnNow() && !moving;
  const c = cue();
  const currentAimPt = c ? {
   x: c.x + Math.cos(aimAngle) * 250,
   y: c.y + Math.sin(aimAngle) * 250
  } : aim;

  const res = await api('/api/sync', {
   code: roomCode,
   playerId,
   aim: isMyTurn ? currentAimPt : null
  });
  if(!res.ok) return;
  const r = res.room;

  if(!$('waitScreen').classList.contains('hidden')){
   if(r.status === 'playing'){
    applyServerState(r);
    showScreen('gameScreen');
    startLiveSync();
    return;
   }
   if(r.players.length >= 2){
    $('waitStatus').textContent = 'ฝั่งที่ 2 เข้าห้องแล้ว! (2/2) พร้อมเริ่มเกม';
    $('waitStatus').style.background = '#1f5e3b';
    $('btnStartFriend').classList.remove('hidden');
   } else {
    $('waitStatus').textContent = 'กำลังรอฝั่งที่ 2... (1/2)';
    $('btnStartFriend').classList.add('hidden');
   }
   return;
  }

  remoteAim = (r.remoteAim && !isMyTurnNow()) ? r.remoteAim : null;

  if(Array.isArray(r.scores)){
   scores = r.scores.slice();
   updateScoreboardOnly();
  }

  if(isSpectator || !isMyTurnNow() || !moving){
   if(Array.isArray(r.balls) && r.balls.length){
    const remoteMoving = !!r.liveMoving;
    if(remoteMoving || r.version > stateVersion || isSpectator){
     balls = JSON.parse(JSON.stringify(r.balls));
     if(typeof r.turn === 'number') player = r.turn;
     if(typeof r.onRed === 'boolean') onRed = r.onRed;
     if(r.targetColor) targetColor = r.targetColor;
     if(r.stats) stats = Object.assign({shots:0, pots:0, fouls:0}, r.stats);
     if(r.message && !moving && !isSpectator) say(r.message);
     if(r.version > stateVersion) stateVersion = r.version;
     updateUI();
     checkBoardCleared();
    }
   }
  }
 } catch(e){}
}

function updateScoreboardOnly(){
 $('score1').textContent = scores[0];
 $('score2').textContent = scores[1];
 $('fsScore1').textContent = scores[0];
 $('fsScore2').textContent = scores[1];
}

function applyServerState(r){
 stateVersion = r.version || 0;
 lastShotSeq = r.shotSeq || 0;
 gameMode = r.mode || 'online';
 aiDifficulty = r.aiDifficulty || 'medium';
 rule = r.rule || '6';
 balls = JSON.parse(JSON.stringify(r.balls));
 scores = r.scores.slice();
 player = r.turn;
 onRed = r.onRed;
 targetColor = r.targetColor;
 stats = Object.assign({shots:0, pots:0, fouls:0}, r.stats);
 moving = false;
 if(isSpectator){
  say('ฐานะผู้ชม (3 มิติ) • กำลังรับชมการแข่งขันแบบเรียลไทม์ • ลากเลื่อนดูรอบโต๊ะได้');
 } else if(r.message){
  say(r.message);
 }
 updateUI();
 checkBoardCleared();
}

async function pushStateToServer(extra = {}){
 if(!roomCode || isSpectator) return;
 stateVersion++;
 const res = await api('/api/update', Object.assign({
  code: roomCode,
  playerId,
  version: stateVersion,
  balls,
  scores,
  turn: player,
  onRed,
  targetColor,
  stats,
  liveMoving: moving,
  message: $('message').textContent
 }, extra));
 if(res && res.user && currentUser){
  currentUser = res.user;
  $('topUserInfo').textContent = `ผู้ใช้: ${currentUser.username} • แต้มสูงสุด: ${currentUser.best_score || 0}`;
 }
}

function updateUI(){
 const p1Title = (!isSpectator && myRole === 0) ? 'ฝั่ง 1 (คุณ)' : 'ฝั่ง 1';
 const p2Title = gameMode === 'ai'
  ? 'AI (' + (aiDifficulty==='easy'?'ง่าย':aiDifficulty==='medium'?'ปานกลาง':'ยาก') + ')'
  : ((!isSpectator && myRole === 1) ? 'ฝั่ง 2 (คุณ)' : 'ฝั่ง 2');

 updateScoreboardOnly();
 $('p1name').textContent = p1Title;
 $('p2name').textContent = p2Title;
 $('fsP1Label').textContent = (!isSpectator && myRole === 0) ? 'คุณ (ฝั่ง 1)' : 'ฝั่ง 1';
 $('fsP2Label').textContent = gameMode === 'ai' ? 'AI' : ((!isSpectator && myRole === 1) ? 'คุณ (ฝั่ง 2)' : 'ฝั่ง 2');

 const myTurn = isMyTurnNow();
 let turnTxt = '';
 let turnDetail = '';
 if(isSpectator){
  turnTxt = '👁 โหมดผู้ชม 3D';
  turnDetail = `ผู้ชม • ${player === 0 ? 'กำลังแข่งฝั่ง 1' : 'กำลังแข่งฝั่ง 2'}`;
 } else {
  turnTxt = myTurn ? (isProAccount ? 'ตาของคุณ! (★ PRO AUTO-AIM)' : 'ตาของคุณ!') : (gameMode === 'ai' ? 'ตาของ AI...' : 'รออีกฝั่ง...');
  turnDetail = myTurn ? (isProAccount ? 'ตาของคุณ! • PRO เข้าทุกลูก' : 'ตาของคุณ! (เล็งและแทง)') : (gameMode === 'ai' ? 'ตาของ AI...' : 'รออีกฝั่งแทง...');
 }
 $('turn').textContent = turnDetail;
 $('fsTurn').textContent = turnTxt;
 $('turn').style.borderColor = myTurn ? '#f2c14e' : '#593b6e';

 $('cardP1').classList.toggle('active-turn', player === 0);
 $('cardP2').classList.toggle('active-turn', player === 1);
 $('fsCardP1').classList.toggle('fs-active', player === 0);
 $('fsCardP2').classList.toggle('fs-active', player === 1);

 $('shots').textContent = stats.shots;
 $('pots').textContent = stats.pots;
 $('fouls').textContent = stats.fouls;
 updateChalkUI();
}

function cue(){ return balls.find(b => b.color === 'white' && b.active); }
function speed(b){ return Math.hypot(b.vx, b.vy); }
function anyMoving(){ return balls.some(b => b.active && speed(b) > 0.8); }

function checkBoardCleared(){
 if(moving || gameEndedShown) return;
 const remainingObjectBalls = balls.filter(b => b.active && b.color !== 'white');
 if(remainingObjectBalls.length === 0){
  gameEndedShown = true;
  const s1 = scores[0], s2 = scores[1];
  let winnerText = '';
  if(s1 > s2) winnerText = 'ผู้ชนะคือ ฝั่ง 1 (' + s1 + ' แต้ม)';
  else if(s2 > s1) winnerText = 'ผู้ชนะคือ ฝั่ง 2 (' + s2 + ' แต้ม)';
  else winnerText = 'เสมอกัน! (' + s1 + ' - ' + s2 + ')';

  $('winnerTitle').textContent = winnerText;
  $('winnerScoresText').textContent = `คะแนนรวม • ฝั่ง 1: ${s1}  |  ฝั่ง 2: ${s2}`;
  $('winnerSubText').textContent = isSpectator
   ? 'ไม่มีลูกเหลือบนกระดานแล้ว • ตัดสินผู้ชนะจากคะแนนสูงสุดเรียบร้อย'
   : `ไม่มีลูกเหลือบนกระดานแล้ว • บันทึกแต้มสูงสุดของ ${currentUser ? currentUser.username : 'ผู้เล่น'} เรียบร้อย`;
  $('winnerModal').classList.remove('hidden');
  say('จบเกม! ไม่เหลือลูกบนกระดานแล้ว • ' + winnerText);
  if(currentUser && !isSpectator){
   api('/api/record_match', {
    username: currentUser.username,
    score: scores[myRole] || 0,
    won: (myRole === 0 && s1 >= s2) || (myRole === 1 && s2 >= s1)
   }).then(res => {
    if(res && res.user){
     currentUser = res.user;
     $('topUserInfo').textContent = `ผู้ใช้: ${currentUser.username} • แต้มสูงสุด: ${currentUser.best_score || 0}`;
    }
   }).catch(()=>{});
  }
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
    let imp = -(1 + .965) * rel / 2;
    a.vx -= imp * nx; a.vy -= imp * ny;
    b.vx += imp * nx; b.vy += imp * ny;
    if(a.color === 'white' && firstHit === null) firstHit = b.color;
    if(b.color === 'white' && firstHit === null) firstHit = a.color;
    playBallHitSFX(Math.min(1, Math.abs(rel) / 650));
   }
  }
 }
}

function physics(dt){
 const subSteps = 3;
 const step = Math.min(dt, 0.025) / subSteps;
 for(let sIdx = 0; sIdx < subSteps; sIdx++){
  for(const b of balls){
   if(!b.active) continue;
   let s = speed(b);
   if(s > .01){
    b.x += b.vx * step; b.y += b.vy * step;
    let ns = Math.max(0, s - roll * step);
    b.vx *= ns / s; b.vy *= ns / s;
   }
   if(b.x < table.x + R){
    const impact = Math.abs(b.vx) / 700;
    b.x = table.x + R; b.vx = Math.abs(b.vx) * .87;
    if(impact > 0.12) playRailHitSFX(impact);
   }
   if(b.x > table.x + table.w - R){
    const impact = Math.abs(b.vx) / 700;
    b.x = table.x + table.w - R; b.vx = -Math.abs(b.vx) * .87;
    if(impact > 0.12) playRailHitSFX(impact);
   }
   if(b.y < table.y + R){
    const impact = Math.abs(b.vy) / 700;
    b.y = table.y + R; b.vy = Math.abs(b.vy) * .87;
    if(impact > 0.12) playRailHitSFX(impact);
   }
   if(b.y > table.y + table.h - R){
    const impact = Math.abs(b.vy) / 700;
    b.y = table.y + table.h - R; b.vy = -Math.abs(b.vy) * .87;
    if(impact > 0.12) playRailHitSFX(impact);
   }
  }
  collisions();
  for(const b of balls){
   if(!b.active) continue;
   for(const [px, py] of pockets){
    if(Math.hypot(b.x - px, b.y - py) < 26){
     b.active = false;
     b.vx = 0; b.vy = 0;
     if(b.color !== 'white'){
      potted.push(b.color);
      stats.pots++;
      const pts = values[b.color] || 1;
      scores[player] += pts;
      updateScoreboardOnly();
      pushStateToServer({liveMoving: true});
     }
     playPocketDropSFX();
     break;
    }
   }
  }
 }
 if(moving && !anyMoving()) finishShot();
}

function legal(c){
 if(rule === 'practice') return true;
 return onRed ? c === 'red' : c === targetColor;
}

function finishShot(){
 moving = false;
 let cb = cue(), foul = '';
 if(!cb){
  foul = 'ลูกขาวลงหลุม';
  let white = balls.find(b => b.color === 'white');
  white.active = true;
  white.x = table.x + table.w * .25;
  white.y = table.y + table.h / 2;
  white.vx = white.vy = 0;
 }

 const ptsEarnedThisShot = potted.reduce((s, c) => s + (c !== 'white' ? (values[c] || 0) : 0), 0);

 if(rule !== 'practice'){
  if(firstHit === null) foul = 'ไม่ได้สัมผัสลูก';
  else if(!legal(firstHit)) foul = 'แทงโดนลูกผิดสี';

  if(foul){
   scores[player] = Math.max(0, scores[player] - ptsEarnedThisShot);
   let pen = Math.max(4, values[firstHit] || 0, values[targetColor] || 0);
   scores[1 - player] += pen;
   stats.fouls++;
   player = 1 - player;
   say('ฟาวล์: ' + foul + ' • ฝั่งตรงข้ามได้ +' + pen + ' คะแนน');
  } else if(potted.length){
   if(onRed && potted.includes('red')){
    let n = potted.filter(c => c === 'red').length;
    onRed = false;
    targetColor = 'yellow';
    say('ลงลูกแดง +' + n + ' คะแนน • แทงลูกสีต่อ');
   } else if(!onRed){
    let cols = potted.filter(c => c !== 'red');
    if(cols.length){
     let pts = cols.reduce((s, c) => s + (values[c] || 0), 0);
     const redsLeft = balls.some(b => b.active && b.color === 'red');
     if(redsLeft){
      respawnColors(cols);
      onRed = true;
      targetColor = 'red';
     } else {
      const order = ['yellow','green','brown','blue','pink','black'];
      const nextCol = order.find(c => balls.some(b => b.active && b.color === c));
      if(nextCol) targetColor = nextCol;
     }
     say('ลงลูกสี +' + pts + ' คะแนน');
    }
   } else {
    scores[player] = Math.max(0, scores[player] - ptsEarnedThisShot);
    player = 1 - player;
    say('ลงลูกผิดสี เปลี่ยนตา');
   }
  } else {
   player = 1 - player;
   say('ไม่ลงหลุม เปลี่ยนตา');
  }
 } else {
  say('จบการแทง');
 }

 lastReplay = shotFrames.slice();
 shotFrames = [];
 potted = [];
 firstHit = null;
 updateUI();
 checkBoardCleared();

 if(gameMode === 'ai' && myRole === 0){
  pushStateToServer({liveMoving: false});
  if(!gameEndedShown && player === 1){
   clearTimeout(aiTimeout);
   aiTimeout = setTimeout(aiPlay, 900);
  }
 } else if(gameMode === 'online'){
  pushStateToServer({liveMoving: false});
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

function computeProGuaranteedShot(){
 const c = cue();
 if(!c) return null;
 let candidates = balls.filter(b => b.active && b.color === (onRed ? 'red' : targetColor));
 if(!candidates.length) candidates = balls.filter(b => b.active && b.color !== 'white');
 if(!candidates.length) return null;

 let best = null;
 for(const t of candidates){
  for(const [px, py] of pockets){
   const toPocketX = px - t.x, toPocketY = py - t.y;
   const distP = Math.hypot(toPocketX, toPocketY) || 1;
   const ghostX = t.x - (toPocketX / distP) * (R * 1.98);
   const ghostY = t.y - (toPocketY / distP) * (R * 1.98);
   const shotX = ghostX - c.x, shotY = ghostY - c.y;
   const distC = Math.hypot(shotX, shotY) || 1;
   const align = ((shotX / distC) * (toPocketX / distP)) + ((shotY / distC) * (toPocketY / distP));
   const score = align * 120 - distP * 0.04 - distC * 0.025;
   if(!best || score > best.score){
    best = {
     score,
     dx: shotX,
     dy: shotY,
     power: Math.max(48, Math.min(82, 42 + (distC + distP) * 0.045)),
     targetBall: t,
     pocket: [px, py]
    };
   }
  }
 }
 return best;
}

function executePhysicsShot(dx, dy, p, isProUser = false){
 if(isSpectator) return;
 const b = cue();
 if(!b) return;
 let d = Math.hypot(dx, dy);
 if(d < 4) return;

 ensureAudio();
 let actualAngle = Math.atan2(dy, dx);
 let actualPower = p;

 if(isProUser){
  const proPlan = computeProGuaranteedShot();
  if(proPlan){
   actualAngle = Math.atan2(proPlan.dy, proPlan.dx);
   actualPower = proPlan.power;
  }
 } else {
  const wear = Math.max(0, (100 - chalkLevel) / 100);
  chalkLevel = Math.max(0, chalkLevel - (6 + p * 0.14));
  updateChalkUI();

  if(chalkLevel <= 5 && p > 45 && Math.random() < 0.35){
   actualAngle += (Math.random() - 0.5) * 0.45;
   actualPower = p * 0.35;
   miscueShake = 12;
   playCueStrikeSFX(0.25);
   say('หัวคิวลื่น! ลืมฝนหัวคิวตอนแทงแรง • กด "ฝนหัวไม้คิว" เพื่อเพิ่มความแม่นยำ');
  } else if(wear > 0.2){
   actualAngle += (Math.random() - 0.5) * wear * 0.09;
  }
 }

 aimAngle = actualAngle;
 b.vx = Math.cos(actualAngle) * (220 + actualPower * 8.5);
 b.vy = Math.sin(actualAngle) * (220 + actualPower * 8.5);
 moving = true;
 drag = null;
 firstHit = null;
 potted = [];
 stats.shots++;
 shotFrames = [];
 playCueStrikeSFX(actualPower / 100);
 updateUI();
 pushStateToServer({liveMoving: true});
}

async function triggerShot(dx, dy, p){
 if(isSpectator) return;
 const b = cue();
 if(!b || moving || !isMyTurnNow()) return;
 executePhysicsShot(dx, dy, p, isProAccount);
}

function aiPlay(){
 if(gameMode !== 'ai' || player !== 1 || moving || gameEndedShown) return;
 const c = cue();
 if(!c) return;
 let targets = balls.filter(b => b.active && b.color === (onRed ? 'red' : targetColor));
 if(!targets.length) targets = balls.filter(b => b.active && b.color !== 'white');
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
   if(sc > bestScore){ bestScore = sc; bestDx = shotX; bestDy = shotY; }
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
 }, 500);
}

function rounded(x, y, w, h, r, color){
 ctx.fillStyle = color;
 ctx.beginPath();
 ctx.roundRect(x, y, w, h, r);
 ctx.fill();
}

function drawTop2D(){
 ctx.clearRect(0, 0, W, H);
 rounded(48, 25, 1104, 650, 30, '#3b2114');
 rounded(60, 35, 1080, 630, 25, '#9a6136');
 rounded(80, 50, 1040, 600, 15, '#c28b50');
 rounded(table.x, table.y, table.w, table.h, 8, '#126b46');
 ctx.strokeStyle = '#3a9a6a'; ctx.lineWidth = 5;
 ctx.strokeRect(table.x + 2, table.y + 2, table.w - 4, table.h - 4);

 ctx.strokeStyle = '#c6d9c7'; ctx.lineWidth = 2;
 ctx.beginPath();
 ctx.moveTo(table.x + table.w * .25, table.y + 4);
 ctx.lineTo(table.x + table.w * .25, table.y + table.h - 4);
 ctx.stroke();
 ctx.beginPath();
 ctx.arc(table.x + table.w * .25, table.y + table.h / 2, table.h * .12, -Math.PI / 2, Math.PI / 2);
 ctx.stroke();

 for(const [x, y] of pockets){
  ctx.fillStyle = '#160e0a';
  ctx.beginPath(); ctx.arc(x, y, 28, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = '#50331f'; ctx.lineWidth = 3; ctx.stroke();
 }

 for(const b of balls){
  if(!b.active) continue;
  ctx.shadowColor = '#0009'; ctx.shadowBlur = 7; ctx.shadowOffsetY = 3;
  let grad = ctx.createRadialGradient(b.x - 4, b.y - 5, 1, b.x, b.y, R + 2);
  grad.addColorStop(0, '#fff'); grad.addColorStop(.22, colors[b.color]); grad.addColorStop(1, '#151515');
  ctx.fillStyle = grad;
  ctx.beginPath(); ctx.arc(b.x, b.y, R, 0, Math.PI * 2); ctx.fill();
  ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;
  ctx.strokeStyle = '#ffffff55'; ctx.lineWidth = 1; ctx.stroke();
 }

 const c = cue();
 const myTurn = isMyTurnNow();
 if(c && !moving){
  let ang = myTurn ? aimAngle : (remoteAim ? Math.atan2(remoteAim.y - c.y, remoteAim.x - c.x) : aimAngle);
  let nx = Math.cos(ang), ny = Math.sin(ang);
  if(guide && myTurn && !isSpectator){
   ctx.save(); ctx.setLineDash([9, 8]);
   ctx.strokeStyle = isProAccount ? '#00f0ff' : '#fff9';
   ctx.lineWidth = 2.5;
   ctx.beginPath(); ctx.moveTo(c.x, c.y); ctx.lineTo(c.x + nx * 680, c.y + ny * 680); ctx.stroke();
   ctx.restore();
  }
  let pullBack = (drag && !isSpectator) ? Math.min(85, Math.hypot(c.x - drag.last.x, c.y - drag.last.y) * 0.3) : 0;
  ctx.strokeStyle = '#d5a56b'; ctx.lineWidth = 8;
  ctx.beginPath();
  ctx.moveTo(c.x - nx * (145 + pullBack), c.y - ny * (145 + pullBack));
  ctx.lineTo(c.x - nx * (22 + pullBack), c.y - ny * (22 + pullBack));
  ctx.stroke();
  ctx.strokeStyle = '#2c82c9'; ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(c.x - nx * (25 + pullBack), c.y - ny * (25 + pullBack));
  ctx.lineTo(c.x - nx * (21 + pullBack), c.y - ny * (21 + pullBack));
  ctx.stroke();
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

function drawCue3D(nowSec){
 const pulse = 0.5 + 0.5 * Math.sin(nowSec * 4.2);
 const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
 bgGrad.addColorStop(0, '#14051c');
 bgGrad.addColorStop(0.38, '#2b092e');
 bgGrad.addColorStop(0.55, '#19081c');
 bgGrad.addColorStop(1, '#08030c');
 ctx.fillStyle = bgGrad;
 ctx.fillRect(0, 0, W, H);

 for(let i = 0; i < 6; i++){
  const beamAngle = Math.sin(nowSec * 1.3 + i * 1.1) * 0.55;
  const bx = W * (0.12 + i * 0.15) + Math.sin(nowSec * 0.9 + i) * 60;
  const beamColors = [
   'rgba(255, 42, 133, 0.16)',
   'rgba(0, 240, 255, 0.15)',
   'rgba(242, 193, 78, 0.16)',
   'rgba(157, 78, 221, 0.16)',
   'rgba(0, 245, 160, 0.14)',
   'rgba(255, 107, 53, 0.15)'
  ];
  ctx.save();
  ctx.translate(bx, 10);
  ctx.rotate(beamAngle);
  const gradB = ctx.createLinearGradient(0, 0, 0, 380);
  gradB.addColorStop(0, beamColors[i % beamColors.length]);
  gradB.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = gradB;
  ctx.beginPath();
  ctx.moveTo(-28, 0); ctx.lineTo(28, 0); ctx.lineTo(145, 380); ctx.lineTo(-145, 380);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
 }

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
  [table.x - 1900, table.y - 1600],
  [table.x + table.w + 1900, table.y - 1600],
  [table.x + table.w + 1900, table.y + table.h + 1600],
  [table.x - 1900, table.y + table.h + 1600]
 ];
 drawWorldPoly(floorPoly, -150, '#2e091b', 'rgba(255,42,133,0.22)', 2);

 ctx.strokeStyle = `rgba(0, 240, 255, ${0.12 + pulse * 0.08})`;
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
 const wTL = toCam(table.x - 1800, wallY, 660);
 const wTR = toCam(table.x + table.w + 1800, wallY, 660);
 const wBR = toCam(table.x + table.w + 1800, wallY, -150);
 const wBL = toCam(table.x - 1800, wallY, -150);
 if(wTL.depth >= nearZ && wTR.depth >= nearZ){
  const pTL = projectCamPt(wTL), pTR = projectCamPt(wTR), pBR = projectCamPt(wBR), pBL = projectCamPt(wBL);
  ctx.fillStyle = 'rgba(24, 7, 30, 0.85)';
  ctx.beginPath();
  ctx.moveTo(pTL.x, pTL.y); ctx.lineTo(pTR.x, pTR.y); ctx.lineTo(pBR.x, pBR.y); ctx.lineTo(pBL.x, pBL.y);
  ctx.closePath(); ctx.fill();

  const neonCol = Math.floor(nowSec * 2) % 2 === 0 ? '#ff2a85' : '#00f0ff';
  ctx.strokeStyle = neonCol;
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.moveTo(pTL.x, pTL.y + (pBL.y - pTL.y)*0.22);
  ctx.lineTo(pTR.x, pTR.y + (pBR.y - pTR.y)*0.22);
  ctx.stroke();

  const signC = toCam(table.x + table.w * 0.5, wallY + 4, 280);
  if(signC.depth >= nearZ){
   const sp = projectCamPt(signC);
   const sw = Math.max(46, 410 * sp.scale);
   const sh = Math.max(18, 86 * sp.scale);
   ctx.fillStyle = 'rgba(12, 5, 18, 0.94)';
   ctx.strokeStyle = neonCol;
   ctx.lineWidth = Math.max(1.5, 3.5 * sp.scale);
   ctx.beginPath(); ctx.roundRect(sp.x - sw/2, sp.y - sh/2, sw, sh, 10 * sp.scale); ctx.fill(); ctx.stroke();
   ctx.fillStyle = '#f2c14e';
   ctx.font = `900 ${Math.max(10, Math.round(25 * sp.scale))}px sans-serif`;
   ctx.textAlign = 'center';
   ctx.fillText('NEXORA CASINO • LIVE', sp.x, sp.y + sh * 0.14);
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

 drawWorldPoly(outerPoly, -18, '#2b120a', '#140704', 3);
 drawWorldPoly(outerPoly, 12, '#874c22', '#f2c14e', 3);

 const feltGrad = ctx.createLinearGradient(0, horizonY - 20, 0, H);
 feltGrad.addColorStop(0, '#0f613e');
 feltGrad.addColorStop(1, '#1d8f5d');
 drawWorldPoly(innerPoly, 0, feltGrad, '#38bd81', 3);

 const bLineA = toCam(table.x + table.w * 0.25, table.y, 0.2);
 const bLineB = toCam(table.x + table.w * 0.25, table.y + table.h, 0.2);
 const segB = clipSegmentToNearPlane(bLineA, bLineB, nearZ);
 if(segB){
  const p1 = projectCamPt(segB[0]), p2 = projectCamPt(segB[1]);
  ctx.strokeStyle = 'rgba(225,245,230,0.45)'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.lineTo(p2.x, p2.y); ctx.stroke();
 }

 const dCenterX = table.x + table.w * 0.25, dCenterY = table.y + table.h / 2, dRad = table.h * 0.12;
 ctx.strokeStyle = 'rgba(225,245,230,0.45)'; ctx.lineWidth = 2;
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

 if(c && !moving && guide && myTurn && !isSpectator && bendFactor > 0.65){
  const proPlan = isProAccount ? computeProGuaranteedShot() : null;
  const gAng = proPlan ? Math.atan2(proPlan.dy, proPlan.dx) : aimAngle;
  const aimFwdX = Math.cos(gAng), aimFwdY = Math.sin(gAng);
  const gA = toCam(c.x + aimFwdX * 16, c.y + aimFwdY * 16, 0.5);
  const gB = toCam(c.x + aimFwdX * 640, c.y + aimFwdY * 640, 0.5);
  const segG = clipSegmentToNearPlane(gA, gB, nearZ);
  if(segG){
   const p1 = projectCamPt(segG[0]), p2 = projectCamPt(segG[1]);
   ctx.save();
   ctx.setLineDash([10, 10]);
   ctx.strokeStyle = isProAccount ? '#00f0ff' : 'rgba(255,255,255,0.78)';
   ctx.lineWidth = isProAccount ? 3 : 2.5;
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
   ctx.beginPath(); ctx.ellipse(item.proj.x, item.proj.y, rad, rad * 0.65, 0, 0, Math.PI * 2); ctx.fill();
   ctx.strokeStyle = '#4a2e1b'; ctx.lineWidth = Math.max(1.5, 3 * item.proj.scale); ctx.stroke();
  } else if(item.type === 'ball'){
   const b = item.ball;
   const rad = Math.max(3, R * item.proj.scale);
   ctx.fillStyle = 'rgba(0,0,0,0.45)';
   ctx.beginPath(); ctx.ellipse(item.proj.x, item.proj.y + rad * 0.75, rad * 1.05, rad * 0.4, 0, 0, Math.PI * 2); ctx.fill();
   const g = ctx.createRadialGradient(item.proj.x - rad * 0.32, item.proj.y - rad * 0.35, rad * 0.1, item.proj.x, item.proj.y, rad);
   g.addColorStop(0, '#ffffff'); g.addColorStop(0.24, colors[b.color]); g.addColorStop(1, '#121212');
   ctx.fillStyle = g;
   ctx.beginPath(); ctx.arc(item.proj.x, item.proj.y, rad, 0, Math.PI * 2); ctx.fill();
  }
 }

 const showMyCueStick = c && !moving && myTurn && !isSpectator && bendFactor > 0.65;
 if(showMyCueStick){
  const stickAng = isProAccount ? (() => {
   const plan = computeProGuaranteedShot();
   return plan ? Math.atan2(plan.dy, plan.dx) : aimAngle;
  })() : aimAngle;

  const sFwdX = Math.cos(stickAng), sFwdY = Math.sin(stickAng);
  const pullFromPower = ((power - 10) / 90) * 65;
  const pullFromDrag = drag ? Math.min(95, Math.hypot(c.x - drag.last.x, c.y - drag.last.y) * 0.32) : 0;
  const pullBack = Math.max(pullFromPower, pullFromDrag);
  const shakeX = miscueShake > 0 ? (Math.random() - 0.5) * miscueShake : 0;
  const tipDist = 24 + pullBack;
  const buttDist = 360 + pullBack;

  const pTipC = toCam(c.x - sFwdX * tipDist + shakeX, c.y - sFwdY * tipDist, R + 2);
  const pButtC = toCam(c.x - sFwdX * buttDist + shakeX, c.y - sFwdY * buttDist, R + 32);
  const segCue = clipSegmentToNearPlane(pTipC, pButtC, nearZ);

  if(segCue){
   const pTip = projectCamPt(segCue[0]);
   const pButt = projectCamPt(segCue[1]);
   ctx.save();
   ctx.lineCap = 'round';
   const shaftGrad = ctx.createLinearGradient(pTip.x, pTip.y, pButt.x, pButt.y);
   shaftGrad.addColorStop(0, '#f3dcb3');
   shaftGrad.addColorStop(0.35, '#d6a468');
   shaftGrad.addColorStop(0.75, '#8a4f26');
   shaftGrad.addColorStop(1, '#3b1e0d');
   ctx.strokeStyle = shaftGrad;
   ctx.lineWidth = Math.max(5, 16 * pTip.scale);
   ctx.beginPath(); ctx.moveTo(pTip.x, pTip.y); ctx.lineTo(pButt.x, pButt.y); ctx.stroke();

   ctx.strokeStyle = chalkLevel > 20 ? '#3aa0ff' : '#9aa5ad';
   ctx.lineWidth = Math.max(5, 15 * pTip.scale);
   ctx.beginPath(); ctx.moveTo(pTip.x, pTip.y); ctx.lineTo(pTip.x + (pButt.x - pTip.x) * 0.04, pTip.y + (pButt.y - pTip.y) * 0.04); ctx.stroke();
   ctx.restore();
  }
 }

 ctx.save();
 ctx.fillStyle = 'rgba(14, 7, 22, 0.84)';
 ctx.beginPath(); ctx.roundRect(16, H - 42, 435, 28, 8); ctx.fill();
 ctx.fillStyle = isSpectator ? '#64dfdf' : (isProAccount ? '#00f0ff' : '#ffe082');
 ctx.font = 'bold 12px sans-serif';
 let statusLine = 'แสงสีคาสิโน • ไม่มีตัวละคร • เสียงเอฟเฟกต์ครบ';
 if(isSpectator) statusLine = '👁 ผู้ชม 3 มิติ • ลากเลื่อนดูรอบโต๊ะได้อิสระ • แข่งขันไม่ได้';
 else if(isProAccount && myTurn && !moving) statusLine = '★ PRO AUTO-AIM เปิดใช้งาน • แทงยังไงก็ลงหลุมทุกลูก!';
 else if(moving) statusLine = 'ลูกกำลังวิ่ง • อัปเดตคะแนนเรียลไทม์ทั้งสองฝั่ง';
 else if(!myTurn) statusLine = 'รออีกฝั่งแทง • ลากเลื่อนดูบรรยากาศรอบโต๊ะได้';
 else statusLine = `ก้มแทง • แรง ${power}% • ลากซ้าย-ขวาเล็ง / ถอยหลังเพิ่มแรง`;
 ctx.fillText(statusLine, 26, H - 23);
 ctx.restore();
}

function drawChalkOverlay(){
 if(chalkAnim <= 0 || isSpectator) return;
 chalkAnim = Math.max(0, chalkAnim - 0.03);
 ctx.save();
 ctx.globalAlpha = Math.min(1, chalkAnim * 1.4);
 ctx.fillStyle = 'rgba(12, 24, 36, 0.82)';
 ctx.fillRect(W * 0.5 - 150, H * 0.5 - 52, 300, 104);
 ctx.strokeStyle = '#5ec2ff'; ctx.lineWidth = 2;
 ctx.strokeRect(W * 0.5 - 150, H * 0.5 - 52, 300, 104);

 const cx = W * 0.5 - 88, cy = H * 0.5 - 14 + Math.sin(chalkAnim * 24) * 6;
 ctx.fillStyle = '#2c82c9'; ctx.fillRect(cx, cy, 32, 28);
 ctx.strokeStyle = '#9cd8ff'; ctx.strokeRect(cx, cy, 32, 28);

 ctx.fillStyle = '#dff3ff'; ctx.font = 'bold 18px sans-serif';
 ctx.fillText('ฝนหัวไม้คิวเรียบร้อย!', W * 0.5 - 42, H * 0.5 + 6);
 ctx.restore();
}

function draw(dt = 0.016, nowSec = 0){
 if(viewMode === 'cue3d'){
  updateStanceCamera(dt);
  drawCue3D(nowSec);
 } else {
  drawTop2D();
 }
 drawChalkOverlay();
 if(miscueShake > 0) miscueShake = Math.max(0, miscueShake - 1.2);

 if(moving){
  shotFrames.push(balls.map(b => ({x:b.x, y:b.y, active:b.active, color:b.color})));
  if(shotFrames.length > 500) shotFrames.shift();
 }
}

function pointer(e){
 const r = canvas.getBoundingClientRect();
 return {x: (e.clientX - r.left) * W / r.width, y: (e.clientY - r.top) * H / r.height};
}

canvas.addEventListener('pointerdown', e => {
 ensureAudio();
 const p = pointer(e);
 const canAim = !isSpectator && !moving && isMyTurnNow() && bendFactor > 0.55;
 if(canAim){
  const c = cue();
  if(!c) return;
  drag = {start: p, last: p, mode: 'aim', basePower: power};
 } else {
  drag = {start: p, last: p, mode: 'rail_pan'};
 }
 canvas.setPointerCapture(e.pointerId);
 e.preventDefault();
});

canvas.addEventListener('pointermove', e => {
 if(!drag) return;
 const p = pointer(e);
 const dxMove = p.x - drag.last.x;
 const dyMove = p.y - drag.last.y;

 if(drag.mode === 'rail_pan'){
  railOrbitAngle -= dxMove * 0.0055;
  railHeight = Math.max(360, Math.min(680, railHeight + dyMove * 0.9));
 } else if(!isSpectator && drag.mode === 'aim' && viewMode === 'cue3d'){
  const c = cue();
  if(!c) return;
  aimAngle += dxMove * 0.0042;
  const pullDist = Math.max(0, p.y - drag.start.y);
  if(pullDist > 4) setPowerValue(drag.basePower + pullDist * 0.45);
  aim = {x: c.x + Math.cos(aimAngle) * 240, y: c.y + Math.sin(aimAngle) * 240};
 } else if(!isSpectator && drag.mode === 'aim' && viewMode === 'top2d'){
  const c = cue();
  if(!c) return;
  aimAngle = Math.atan2(c.y - p.y, c.x - p.x);
  const pullBackDist = Math.hypot(p.x - drag.start.x, p.y - drag.start.y);
  if(pullBackDist > 4) setPowerValue(drag.basePower + pullBackDist * 0.35);
  aim = {x: c.x + Math.cos(aimAngle) * 240, y: c.y + Math.sin(aimAngle) * 240};
 }
 drag.last = p;
});

canvas.addEventListener('pointerup', e => {
 if(!drag) return;
 const p = pointer(e);
 if(!isSpectator && drag.mode === 'aim' && !moving && isMyTurnNow()){
  const c = cue();
  if(c){
   if(isProAccount){
    triggerShot(Math.cos(aimAngle) * 120, Math.sin(aimAngle) * 120, power);
   } else if(viewMode === 'cue3d'){
    const pullDist = p.y - drag.start.y;
    if(pullDist > 16){
     triggerShot(Math.cos(aimAngle) * 120, Math.sin(aimAngle) * 120, Math.max(15, Math.min(100, power)));
    }
   } else {
    const dx = c.x - p.x, dy = c.y - p.y;
    if(Math.hypot(dx, dy) > 12){
     triggerShot(dx, dy, Math.max(15, Math.min(100, power)));
    }
   }
  }
 }
 drag = null;
});

$('power').addEventListener('input', e => setPowerValue(+e.target.value));
$('guide').onchange = e => guide = e.target.checked;
$('sound').onclick = () => {
 sound = !sound;
 $('sound').textContent = 'เสียง: ' + (sound ? 'เปิด' : 'ปิด');
 if(sound) ensureAudio();
};

$('rack').onclick = async () => {
 if(!roomCode || isSpectator) return;
 gameEndedShown = false;
 $('winnerModal').classList.add('hidden');
 const res = await api('/api/reset_rack', {code: roomCode, playerId});
 if(res.ok) applyServerState(res.room);
};

$('btnPlayAgainAfterWin').onclick = async () => {
 $('winnerModal').classList.add('hidden');
 if(!roomCode || isSpectator) return;
 gameEndedShown = false;
 const res = await api('/api/reset_rack', {code: roomCode, playerId});
 if(res.ok) applyServerState(res.room);
};

$('btnCloseWinnerModal').onclick = () => {
 $('winnerModal').classList.add('hidden');
};

$('replay').onclick = () => {
 if(!lastReplay.length){ say('ยังไม่มีรีเพลย์ • แทงอย่างน้อยหนึ่งครั้งก่อน'); return; }
 const prevView = viewMode;
 viewMode = 'top2d';
 let i = 0;
 clearInterval(replayTimer);
 replayTimer = setInterval(() => {
  if(i >= lastReplay.length){ clearInterval(replayTimer); viewMode = prevView; return; }
  const frame = lastReplay[i++];
  ctx.clearRect(0, 0, W, H);
  rounded(48, 25, 1104, 650, 30, '#3b2114');
  rounded(60, 35, 1080, 630, 25, '#9a6136');
  rounded(80, 50, 1040, 600, 15, '#c28b50');
  rounded(table.x, table.y, table.w, table.h, 8, '#126b46');
  for(const [x, y] of pockets){ ctx.fillStyle = '#100'; ctx.beginPath(); ctx.arc(x, y, 28, 0, 7); ctx.fill(); }
  for(const b of frame) if(b.active){
   ctx.fillStyle = colors[b.color]; ctx.beginPath(); ctx.arc(b.x, b.y, R, 0, Math.PI * 2); ctx.fill();
   ctx.strokeStyle = '#222'; ctx.stroke();
  }
 }, 30);
 say('กำลังเล่นรีเพลย์การแทงล่าสุด');
};

let last = performance.now();
function loop(now){
 let dt = Math.min(0.05, (now - last) / 1000);
 last = now;
 if(moving) physics(dt);
 draw(dt, now / 1000);
 requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
})();
</script>
</body>
</html>"""


def _safe_user_view(u: dict) -> dict:
    return {
        "username": u.get("username", ""),
        "best_score": u.get("best_score", 0),
        "total_points": u.get("total_points", 0),
        "wins": u.get("wins", 0),
        "games": u.get("games", 0),
        "banned": bool(u.get("banned", False)),
        "is_pro_account": bool(u.get("is_pro_account", False)),
    }


@app.get("/")
@app.get("/index.html")
def index_page():
    resp = Response(HTML, status=200, mimetype="text/html; charset=utf-8")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/health")
def health_check():
    with ROOMS_LOCK, USERS_LOCK:
        return jsonify({
            "name": "NEXORA Casino Snooker Flask",
            "status": "running",
            "port": PORT,
            "rooms": len(ROOMS),
            "users": len(USERS),
        })


@app.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if len(username) < 2 or len(password) < 2:
        return jsonify({"ok": False, "error": "กรุณากรอกชื่อผู้ใช้และรหัสผ่านให้ครบถ้วน"})
    key = username.lower()
    with USERS_LOCK:
        u = USERS.get(key)
        if not u:
            u = {
                "username": username,
                "password_hash": _hash_pw(password),
                "best_score": 0,
                "total_points": 0,
                "wins": 0,
                "games": 0,
                "banned": False,
                "ban_reason": "",
                "is_pro_account": False,
            }
            USERS[key] = u
            save_users_unlocked()
            return jsonify({"ok": True, "user": _safe_user_view(u)})

        if u.get("password_hash") != _hash_pw(password):
            return jsonify({"ok": False, "error": "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"})
        if u.get("banned"):
            return jsonify({"ok": False, "error": "บัญชีนี้ถูกแบนถาวร: " + (u.get("ban_reason") or "ตรวจพบการโกงระหว่างเล่น")})
        return jsonify({"ok": True, "user": _safe_user_view(u)})


@app.post("/api/anticheat/ban")
def api_anticheat_ban():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    reason = str(data.get("reason", "ตรวจพบอุปกรณ์หรือสคริปต์ช่วยเล่นระหว่างแข่ง")).strip()
    key = username.lower()
    with USERS_LOCK:
        u = USERS.get(key)
        if not u:
            return jsonify({"ok": False, "banned": False})
        if u.get("is_pro_account"):
            return jsonify({"ok": True, "banned": False})
        u["banned"] = True
        u["ban_reason"] = reason
        save_users_unlocked()
        return jsonify({"ok": True, "banned": True, "reason": reason})


@app.post("/api/record_match")
def api_record_match():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    score = max(0, int(data.get("score", 0)))
    won = bool(data.get("won", False))
    key = username.lower()
    with USERS_LOCK:
        u = USERS.get(key)
        if not u:
            return jsonify({"ok": False})
        u["games"] = int(u.get("games", 0)) + 1
        u["total_points"] = int(u.get("total_points", 0)) + score
        if score > int(u.get("best_score", 0)):
            u["best_score"] = score
        if won:
            u["wins"] = int(u.get("wins", 0)) + 1
        save_users_unlocked()
        return jsonify({"ok": True, "user": _safe_user_view(u)})


@app.post("/api/create")
def api_create():
    data = request.get_json(silent=True) or {}
    now = time.time()
    with ROOMS_LOCK:
        _cleanup_expired_rooms(now)
        code = generate_room_code()
        rule = data.get("rule", "6")
        pid = data.get("playerId", "p1")
        room = {
            "code": code,
            "status": "waiting",
            "mode": "online",
            "aiDifficulty": "medium",
            "rule": rule,
            "players": [pid],
            "spectators": [],
            "balls": create_initial_rack(rule),
            "scores": [0, 0],
            "turn": 0,
            "onRed": True,
            "targetColor": "red",
            "stats": {"shots": 0, "pots": 0, "fouls": 0},
            "message": "จัดลูกเรียบร้อย • ฝั่ง 1 เริ่มแทง",
            "shotSeq": 0,
            "lastShot": None,
            "remoteAim": None,
            "liveMoving": False,
            "version": 1,
            "updated": now,
        }
        ROOMS[code] = room
        return jsonify({"ok": True, "code": code, "room": room})


@app.post("/api/join")
def api_join():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "p2")
    with ROOMS_LOCK:
        _cleanup_expired_rooms(now)
        if code not in ROOMS:
            return jsonify({"ok": False, "error": "ไม่พบรหัสห้อง " + code})
        room = ROOMS[code]
        if "spectators" not in room:
            room["spectators"] = []

        if pid in room["players"]:
            room["updated"] = now
            return jsonify({"ok": True, "spectator": False, "room": room})

        if room["mode"] == "ai" or len(room["players"]) >= 2:
            if pid not in room["spectators"]:
                room["spectators"].append(pid)
            room["updated"] = now
            return jsonify({"ok": True, "spectator": True, "room": room})

        room["players"].append(pid)
        room["status"] = "playing"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "spectator": False, "room": room})


@app.post("/api/start_game")
def api_start_game():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"})
        room = ROOMS[code]
        room["status"] = "playing"
        room["mode"] = "online"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.post("/api/start_ai")
def api_start_ai():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False, "error": "ไม่พบห้อง"})
        room = ROOMS[code]
        room["status"] = "playing"
        room["mode"] = "ai"
        room["aiDifficulty"] = data.get("difficulty", "medium")
        room["message"] = "เริ่มเกมกับ AI • ฝั่ง 1 เริ่มแทงก่อน"
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.post("/api/sync")
def api_sync():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "")
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False, "error": "Room closed"})
        room = ROOMS[code]
        is_spec = pid in room.get("spectators", []) and pid not in room.get("players", [])
        if not is_spec and data.get("aim") is not None:
            room["remoteAim"] = data["aim"]
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


@app.post("/api/live_frame")
def api_live_frame():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "")
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False})
        room = ROOMS[code]
        if pid in room.get("spectators", []) and pid not in room.get("players", []):
            return jsonify({"ok": False, "error": "Spectators cannot modify room state"})
        if "balls" in data and isinstance(data["balls"], list):
            room["balls"] = data["balls"]
        if "scores" in data and isinstance(data["scores"], list) and len(data["scores"]) == 2:
            room["scores"] = [int(data["scores"][0]), int(data["scores"][1])]
        if "turn" in data:
            room["turn"] = data["turn"]
        if "onRed" in data:
            room["onRed"] = data["onRed"]
        if "targetColor" in data:
            room["targetColor"] = data["targetColor"]
        if "stats" in data and isinstance(data["stats"], dict):
            room["stats"] = data["stats"]
        room["liveMoving"] = bool(data.get("moving", False))
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True})


@app.post("/api/update")
def api_update():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "")
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False})
        room = ROOMS[code]
        if pid in room.get("spectators", []) and pid not in room.get("players", []):
            return jsonify({"ok": False, "error": "Spectators cannot modify room state"})
        for field in ("balls", "scores", "turn", "onRed", "targetColor", "stats", "message", "liveMoving"):
            if field in data:
                room[field] = data[field]
        if isinstance(room.get("scores"), list) and len(room["scores"]) == 2:
            room["scores"] = [int(room["scores"][0]), int(room["scores"][1])]
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True})


@app.post("/api/reset_rack")
def api_reset_rack():
    data = request.get_json(silent=True) or {}
    now = time.time()
    code = str(data.get("code", "")).strip().upper()
    pid = data.get("playerId", "")
    with ROOMS_LOCK:
        if code not in ROOMS:
            return jsonify({"ok": False})
        room = ROOMS[code]
        if pid in room.get("spectators", []) and pid not in room.get("players", []):
            return jsonify({"ok": False, "error": "Spectators cannot reset rack"})
        room["balls"] = create_initial_rack(room["rule"])
        room["scores"] = [0, 0]
        room["turn"] = 0
        room["onRed"] = True
        room["targetColor"] = "red"
        room["stats"] = {"shots": 0, "pots": 0, "fouls": 0}
        room["message"] = "จัดลูกใหม่เรียบร้อย • ฝั่ง 1 เริ่มแทง"
        room["lastShot"] = None
        room["liveMoving"] = False
        room["version"] += 1
        room["updated"] = now
        return jsonify({"ok": True, "room": room})


if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=False, threaded=True)