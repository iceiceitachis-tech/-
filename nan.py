#!/usr/bin/env python3
# NEXORA Snooker Online Multiplayer & AI - Standard Library Only
# Run: python nexora_snooker_online.txt  (or rename to nexora.py)
# Open: http://127.0.0.1:5000

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import json
import random
import string
import threading
import time

HOST = "0.0.0.0"
PORT = 5000

ROOMS = {}
ROOMS_LOCK = threading.Lock()

def generate_room_code():
    chars = string.digits + string.ascii_uppercase
    while True:
        code = ''.join(random.choices(chars, k=3))
        if code not in ROOMS:
            return code

def create_initial_rack(rule="15"):
    tx, ty, tw, th = 95, 65, 1010, 570
    cx = tx + tw * 0.72
    cy = ty + th / 2.0
    R = 11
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
    sp = R * 2.08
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

HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>NEXORA Snooker 3D Cue & Online</title>
<style>
:root{color-scheme:dark;--gold:#e2bd68;--panel:#202a2a;--muted:#b9c7c0;--chalk:#2c82c9}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(ellipse at top,#263b34,#101715 70%);color:#f4f3eb;font-family:system-ui,-apple-system,sans-serif;touch-action:pan-y;min-height:100vh}
header{padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;border-bottom:1px solid #2e4039}
.brand{font-size:clamp(22px,4vw,32px);font-weight:900;letter-spacing:3px;color:var(--gold)}
.sub{font-size:12px;color:var(--muted)}
main{max-width:1200px;margin:auto;padding:12px 12px 24px}

.lobby-box{max-width:480px;margin:30px auto;background:#1a2521;border:1px solid #44594e;border-radius:18px;padding:24px;box-shadow:0 20px 50px #0009;text-align:center}
.lobby-title{font-size:22px;font-weight:800;color:var(--gold);margin-bottom:6px}
.lobby-desc{font-size:13px;color:var(--muted);margin-bottom:20px}
.lobby-section{background:#121a17;border:1px solid #31423a;border-radius:12px;padding:16px;margin-bottom:16px}
.code-display{font-size:44px;font-weight:900;letter-spacing:10px;color:#fff;background:#0c1210;border:2px dashed var(--gold);border-radius:12px;padding:12px;margin:12px 0;font-family:monospace}
.code-input{width:160px;text-align:center;font-size:28px;font-weight:900;letter-spacing:8px;text-transform:uppercase;background:#0c1210;color:var(--gold);border:2px solid #5b7064;border-radius:10px;padding:10px;font-family:monospace}
.code-input:focus{outline:none;border-color:var(--gold)}
.btn-group{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:12px}
.status-badge{display:inline-block;padding:4px 12px;border-radius:20px;font-size:12px;font-weight:700;background:#2b3b34;color:#a8e6cf;margin-bottom:10px}

.hidden{display:none!important}
.scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;margin:5px 0 10px}
.score{background:linear-gradient(145deg,#26332f,#18211f);border:1px solid #53665b;border-radius:12px;padding:10px;text-align:center;transition:all .2s}
.score.active-turn{border-color:var(--gold);box-shadow:0 0 15px #e2bd6844}
.score strong{display:block;font-size:clamp(23px,4vw,34px);color:var(--gold)}
.score small{color:var(--muted)}
.turn{align-self:center;text-align:center;color:#f3dfa9;font-weight:700;font-size:14px;background:#18221e;padding:8px 14px;border-radius:10px;border:1px solid #3c4f46}

.stage{background:#151d1b;border:1px solid #43534b;border-radius:16px;padding:8px;box-shadow:0 18px 50px #0008;position:relative;transition:all .25s ease}
canvas{display:block;width:100%;height:auto;aspect-ratio:1.72/1;border-radius:10px;touch-action:none}

.top-table-actions{
 position:absolute;top:14px;right:14px;z-index:20;
 display:flex;gap:8px;align-items:center;flex-wrap:wrap;
}
.cam-pill-btn, .fs-btn{
 background:rgba(16,24,21,0.9);backdrop-filter:blur(6px);
 border:1.5px solid var(--gold);color:var(--gold);
 border-radius:10px;padding:7px 12px;font-size:12px;font-weight:800;
 min-height:34px;cursor:pointer;box-shadow:0 4px 15px #0008;
 display:flex;align-items:center;gap:6px;
}
.cam-pill-btn.cue-active{background:linear-gradient(135deg,#2f6f4e,#1f4d35);border-color:#6be6a5;color:#fff}
.cam-pill-btn:hover, .fs-btn:hover{background:#2a3b34;color:#fff}

.fs-score-left, .fs-score-right, .fs-turn-topleft, .fs-chalk-left{
 display:none;position:fixed;z-index:25;
 background:rgba(16,24,21,0.88);backdrop-filter:blur(8px);
 border:1.5px solid #53665b;border-radius:10px;padding:6px 13px;
 font-size:12px;font-weight:700;color:#f4f3eb;pointer-events:none;
 align-items:center;gap:6px;box-shadow:0 4px 16px #0009;
}
.fs-turn-topleft{top:10px;left:12px;border-color:rgba(226,189,104,0.65);color:#f3dfa9;white-space:nowrap}
.fs-chalk-left{
 top:50%;left:10px;transform:translateY(-50%);
 pointer-events:auto;flex-direction:column;padding:8px 9px;gap:5px;
 background:linear-gradient(145deg,#1976d2,#0d47a1)!important;
 border:1.5px solid #64b5f6!important;color:#fff!important;
 cursor:pointer;box-shadow:0 4px 16px rgba(13,71,161,0.65);
}
.fs-chalk-left:active{transform:translateY(-50%) scale(.96)}
.fs-chalk-pct{font-size:11px;font-weight:900;color:#dff3ff}

.fs-score-left{bottom:10px;left:12px;border-color:rgba(226,189,104,0.6)}
.fs-score-right{bottom:10px;right:12px;border-color:rgba(226,189,104,0.6)}
.fs-score-left b, .fs-score-right b{color:var(--gold);font-size:16px;font-weight:900}
.fs-active{border-color:var(--gold)!important;box-shadow:0 0 14px rgba(226,189,104,0.35)}

.stage.is-fullscreen{
 position:fixed!important;inset:0!important;z-index:9999!important;
 width:100vw!important;height:100vh!important;margin:0!important;
 padding:42px 84px 42px 84px!important;
 border-radius:0!important;border:none!important;background:#0b110f!important;
 display:flex!important;align-items:center!important;justify-content:center!important;
}
.stage.is-fullscreen canvas{
 width:auto!important;height:auto!important;
 max-width:100%!important;max-height:100%!important;
 aspect-ratio:1.72/1!important;
 box-shadow:0 0 40px #000c;
}
.stage.is-fullscreen .fs-score-left,
.stage.is-fullscreen .fs-score-right,
.stage.is-fullscreen .fs-turn-topleft,
.stage.is-fullscreen .fs-chalk-left{display:flex}

.compact-dock{
 display:flex;justify-content:space-between;align-items:center;gap:10px;
 flex-wrap:wrap;margin-top:10px;background:#16201c;border:1px solid #35473f;
 border-radius:12px;padding:10px 12px;
}
.compact-left{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.compact-right{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-left:auto}
.blue-chalk-btn{
 background:linear-gradient(135deg,#1976d2,#0d47a1)!important;
 border:1.5px solid #64b5f6!important;color:#fff!important;
 font-weight:800;padding:10px 14px;border-radius:10px;cursor:pointer;
 box-shadow:0 4px 14px rgba(25,118,210,0.35);
}
.blue-chalk-btn:hover{background:linear-gradient(135deg,#2196f3,#1565c0)!important}
.pull-power-pad{
 display:flex;align-items:center;gap:8px;background:#0e1613;
 border:1.5px solid #e2bd68;border-radius:10px;padding:7px 12px;
 user-select:none;touch-action:none;cursor:ns-resize;
}
.pull-power-pad.pulling{background:#262010;box-shadow:0 0 14px rgba(226,189,104,0.4)}

.controls{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px}
button,select{background:#293631;color:#fff;border:1px solid #5b7064;border-radius:10px;padding:11px 10px;font-size:13px;font-weight:700;min-height:44px;cursor:pointer;transition:transform .1s,background .15s}
button:hover{background:#34453e}
button:active{transform:scale(.97)}
button.primary{background:linear-gradient(135deg,#9e7932,#78591e);border-color:#e2bd68;color:#fff}
button.ai-btn{background:linear-gradient(135deg,#236b48,#174a31);border-color:#4cd192;color:#fff}
button.danger{background:#5e2626;border-color:#a84444}

.panel{margin-top:10px;background:#1c2723;border:1px solid #3e5147;border-radius:12px;padding:12px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.row label{font-size:13px;color:var(--muted)}
input[type=range]{width:min(190px,42vw);accent-color:var(--gold)}

.chalk-meter-wrap{display:flex;align-items:center;gap:8px;background:#111a17;padding:5px 10px;border-radius:9px;border:1px solid #2d4239}
.chalk-bar-bg{width:80px;height:9px;background:#0a0f0d;border-radius:99px;overflow:hidden;border:1px solid #3b5248}
.chalk-bar-fill{height:100%;width:100%;background:linear-gradient(90deg,#2c82c9,#5ec2ff);transition:width .2s}

#message{color:#f4d88d;min-height:24px;font-weight:700;font-size:15px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}
.stat{background:#111a17;border-radius:8px;padding:8px;text-align:center;font-size:12px;color:var(--muted)}
.stat b{display:block;color:#fff;font-size:18px}
.room-pill{background:#121a17;border:1px solid var(--gold);color:var(--gold);padding:4px 10px;border-radius:8px;font-family:monospace;font-weight:900;font-size:14px}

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
  <div class="brand">NEXORA</div>
  <div class="sub">SNOOKER • CASINO LOUNGE • OUTSIDE CHARACTER STANCE</div>
 </div>
 <div id="headerRoomInfo" class="hidden">
  <span class="room-pill" id="topRoomCode">ห้อง: ---</span>
 </div>
</header>

<main>
 <!-- SCREEN 1: LOBBY -->
 <div id="lobbyScreen" class="lobby-box">
  <div class="lobby-title">เข้าสู่สนามสนุกเกอร์ออนไลน์</div>
  <div class="lobby-desc">สร้างห้องเพื่อเล่นกับเพื่อนแบบเรียลไทม์ หรือกดเล่นกับ AI ได้ทันที</div>
  
  <div class="lobby-section">
   <div style="font-weight:700;margin-bottom:8px;color:#e8efe9">1. สร้างห้องใหม่ (ผู้เล่น 1)</div>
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
   <div style="font-weight:700;margin-bottom:8px;color:#e8efe9">2. เข้าร่วมห้องเพื่อน (ผู้เล่น 2)</div>
   <div style="display:flex;gap:8px;justify-content:center;align-items:center">
    <input id="inputRoomCode" class="code-input" maxlength="3" placeholder="รหัส" autocomplete="off">
    <button class="primary" id="btnJoinRoom">เข้าห้อง</button>
   </div>
   <div id="lobbyError" style="color:#ff7b7b;font-size:13px;margin-top:8px;min-height:18px"></div>
  </div>
 </div>

 <!-- SCREEN 2: WAITING ROOM -->
 <div id="waitScreen" class="lobby-box hidden">
  <div class="status-badge" id="waitStatus">กำลังรอผู้เล่นคนที่ 2...</div>
  <div class="lobby-title">รหัสห้องของคุณ</div>
  <div class="code-display" id="displayRoomCode">---</div>
  <div class="lobby-desc" id="waitDesc">ส่งรหัส 3 ตัวนี้ให้เพื่อนกรอกในหน้าแรก เพื่อเข้ามาดวลกันแบบเรียลไทม์</div>
  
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

 <!-- SCREEN 3: GAME ARENA -->
 <div id="gameScreen" class="hidden">
  <div class="scoreboard">
   <div class="score" id="cardP1"><small id="p1name">ผู้เล่น 1 (คุณ)</small><strong id="score1">0</strong><small>คะแนน</small></div>
   <div class="turn" id="turn">ตาผู้เล่น 1</div>
   <div class="score" id="cardP2"><small id="p2name">ผู้เล่น 2</small><strong id="score2">0</strong><small>คะแนน</small></div>
  </div>

  <div class="stage" id="tableStage">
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
    <button class="cam-pill-btn cue-active" id="btnToggleCam" title="สลับมุมมองโต๊ะ">🎱 มุมมอง: ขอบโต๊ะ & ก้มแทง 3D</button>
    <button class="fs-btn" id="btnFullscreen" title="ขยายโต๊ะเต็มหน้าจอ">⛶ ขยายเต็มจอ</button>
   </div>
   <canvas id="table" width="1200" height="700"></canvas>
  </div>

  <!-- แถบควบคุมในมุมมองย่อ: ปุ่มฝนหัวสีน้ำเงินฝั่งซ้าย + เพิ่มแรงแทงแบบลากถอยหลัง -->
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
    <div class="pull-power-pad" id="pullPowerPad" title="ลากถอยหลัง (ลงหรือซ้าย) เพื่อเพิ่มขนาดแรงแทง">
     <span style="font-size:12px;color:#f3dfa9;font-weight:800">↕ ลากถอยหลังเพิ่มแรง:</span>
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
   <div id="message">ลากถอยหลังเพื่อเพิ่มขนาดแรงแทง • กดปุ่มสีน้ำเงินด้านซ้ายเพื่อฝนหัวไม้คิว</div>
   <div class="stats">
    <div class="stat">จำนวนครั้งที่แทง<b id="shots">0</b></div>
    <div class="stat">ลูกลงหลุม<b id="pots">0</b></div>
    <div class="stat">ฟาวล์<b id="fouls">0</b></div>
   </div>
  </div>
 </div>
</main>

<script>
(()=>{
"use strict";
const canvas = document.getElementById('table'), ctx = canvas.getContext('2d');
const W = 1200, H = 700, table = {x:95, y:65, w:1010, h:570}, R = 11, roll = 13.5;
const pockets = [[95,65],[600,65],[1105,65],[95,635],[600,635],[1105,635]];
const values = {red:1, yellow:2, green:3, brown:4, blue:5, pink:6, black:7};
const colors = {white:'#f5f2df', red:'#d72d32', yellow:'#f5d33d', green:'#16854c', brown:'#8a522f', blue:'#347bd0', pink:'#ed9ab5', black:'#17191b'};

// Multiplayer & Room State
let roomCode = null;
let myRole = 0;
let playerId = 'p_' + Math.random().toString(36).slice(2, 10);
let gameMode = 'online';
let aiDifficulty = 'medium';
let rule = '6';
let pollTimer = null;
let lastShotSeq = 0;
let stateVersion = 0;
let isExpanded = false;
let viewMode = 'cue3d';

// Far Rail Walk & Character Stance State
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

// ตัวละครจำลองนอกขอบโต๊ะ
let simChar = {
 x: table.x + table.w * 0.5,
 y: table.y + table.h + 150,
 z: 0,
 angle: -Math.PI / 2,
 bend: 0,
 walkPhase: 0,
 strikeKick: 0,
 roleLabel: 'ผู้เล่น'
};

// Chalk & Cue State
let chalkLevel = 100;
let chalkAnim = 0;
let miscueShake = 0;

// Physics & Game State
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
 return (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
}

function setPowerValue(val){
 power = Math.max(10, Math.min(100, Math.round(val)));
 $('power').value = power;
 $('pullPowerVal').textContent = power + '%';
}

const pullPad = $('pullPowerPad');
let pullDragState = null;

pullPad.addEventListener('pointerdown', e => {
 ensureAudio();
 pullDragState = {
  startX: e.clientX,
  startY: e.clientY,
  startPower: power
 };
 pullPad.classList.add('pulling');
 pullPad.setPointerCapture(e.pointerId);
 e.preventDefault();
});

pullPad.addEventListener('pointermove', e => {
 if(!pullDragState) return;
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

function clampOutsideTable(wx, wy){
 const pad = 128;
 const minX = table.x - pad;
 const maxX = table.x + table.w + pad;
 const minY = table.y - pad;
 const maxY = table.y + table.h + pad;

 if(wx > minX && wx < maxX && wy > minY && wy < maxY){
  const dLeft = Math.abs(wx - minX);
  const dRight = Math.abs(maxX - wx);
  const dTop = Math.abs(wy - minY);
  const dBot = Math.abs(maxY - wy);
  const m = Math.min(dLeft, dRight, dTop, dBot);
  if(m === dLeft) wx = minX;
  else if(m === dRight) wx = maxX;
  else if(m === dTop) wy = minY;
  else wy = maxY;
 }
 return {x: wx, y: wy};
}

// =========================================================================
// LOUD & CRISP WEB AUDIO SFX
// =========================================================================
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

function getRailPointAtAngle(ang){
 const cx = table.x + table.w * 0.5;
 const cy = table.y + table.h * 0.5;
 return {
  x: cx + Math.cos(ang) * railRadiusX,
  y: cy + Math.sin(ang) * railRadiusY,
  z: railHeight
 };
}

function updateCharacterAndStance(dt){
 const myTurn = isMyTurnNow();
 const c = cue();
 const activeShooterRole = player;

 if(gameMode === 'ai'){
  simChar.roleLabel = activeShooterRole === 1 ? 'ตัวละคร AI' : 'ตัวละครของคุณ';
 } else {
  simChar.roleLabel = activeShooterRole === myRole ? 'ตัวละครของคุณ' : (activeShooterRole === 0 ? 'ตัวละครเพื่อน (P1)' : 'ตัวละครเพื่อน (P2)');
 }

 if(c && !moving){
  const activeAng = myTurn ? aimAngle : (remoteAim ? Math.atan2(remoteAim.y - c.y, remoteAim.x - c.x) : aimAngle);
  const perpAng = activeAng + Math.PI * 0.52;
  const rawX = c.x - Math.cos(activeAng) * 185 + Math.cos(perpAng) * 145;
  const rawY = c.y - Math.sin(activeAng) * 185 + Math.sin(perpAng) * 145;
  const outsidePt = clampOutsideTable(rawX, rawY);

  const distToSpot = Math.hypot(outsidePt.x - simChar.x, outsidePt.y - simChar.y);
  if(distToSpot > 6){
   const moveK = Math.min(1, dt * 5.0);
   simChar.x += (outsidePt.x - simChar.x) * moveK;
   simChar.y += (outsidePt.y - simChar.y) * moveK;
   simChar.walkPhase += dt * 13;
   simChar.bend += (0.2 - simChar.bend) * Math.min(1, dt * 8);
  } else {
   simChar.walkPhase = 0;
   simChar.bend += (0.85 - simChar.bend) * Math.min(1, dt * 6);
  }

  let diffA = activeAng - simChar.angle;
  while(diffA > Math.PI) diffA -= Math.PI * 2;
  while(diffA < -Math.PI) diffA += Math.PI * 2;
  simChar.angle += diffA * Math.min(1, dt * 9);
 } else {
  const rawRestX = table.x + table.w * 0.5 + Math.cos(activeShooterRole === 0 ? Math.PI * 0.65 : -Math.PI * 0.35) * 680;
  const rawRestY = table.y + table.h * 0.5 + Math.sin(activeShooterRole === 0 ? Math.PI * 0.65 : -Math.PI * 0.35) * 460;
  const restPt = clampOutsideTable(rawRestX, rawRestY);
  simChar.x += (restPt.x - simChar.x) * Math.min(1, dt * 4.0);
  simChar.y += (restPt.y - simChar.y) * Math.min(1, dt * 4.0);
  simChar.bend += (0.0 - simChar.bend) * Math.min(1, dt * 6);
 }
 const safeChar = clampOutsideTable(simChar.x, simChar.y);
 simChar.x = safeChar.x;
 simChar.y = safeChar.y;

 if(simChar.strikeKick > 0) simChar.strikeKick = Math.max(0, simChar.strikeKick - dt * 4.5);

 if(moving || !myTurn || !c){
  if(stancePhase !== 'rail_spectate'){
   stancePhase = 'rail_spectate';
   stanceProgress = 0;
  }
  const railPt = getRailPointAtAngle(railOrbitAngle);
  const lerpK = Math.min(1, dt * 4.2);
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
  stanceProgress = Math.min(1, stanceProgress + dt * 1.75);
  const ease = 1 - Math.pow(1 - stanceProgress, 3);
  const start = shotStartCam || camPos;
  camPos.x = start.x + (cueApproachX - start.x) * ease;
  camPos.y = start.y + (cueApproachY - start.y) * ease;
  camPos.z = start.z + (195 - start.z) * ease;

  let diffYaw = aimAngle - camYaw;
  while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
  while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
  camYaw += diffYaw * Math.min(1, dt * 8);
  camPitch += (0.35 - camPitch) * Math.min(1, dt * 6);

  if(stanceProgress >= 1){
   stancePhase = 'bending_to_cue';
   stanceProgress = 0;
  }
 } else if(stancePhase === 'bending_to_cue'){
  stanceProgress = Math.min(1, stanceProgress + dt * 2.3);
  const ease = 1 - Math.pow(1 - stanceProgress, 2.5);
  camPos.x += (cueApproachX - camPos.x) * Math.min(1, dt * 14);
  camPos.y += (cueApproachY - camPos.y) * Math.min(1, dt * 14);
  camPos.z = 195 + (cueLowZ - 195) * ease;

  let diffYaw = aimAngle - camYaw;
  while(diffYaw > Math.PI) diffYaw -= Math.PI * 2;
  while(diffYaw < -Math.PI) diffYaw += Math.PI * 2;
  camYaw += diffYaw * Math.min(1, dt * 14);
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
  $('chalkBar').style.background = 'linear-gradient(90deg,#2c82c9,#5ec2ff)';
 }
}

function triggerChalkAction(){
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
  say('มุมมองคาสิโน & ตัวละครนอกขอบโต๊ะ • ก้มแทงเห็นลูกชัดเจนไม่โดนบัง');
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
 if(!document.fullscreenElement && isExpanded){
  setFullscreenUI(false);
 }
});

function showScreen(name){
 ['lobbyScreen', 'waitScreen', 'gameScreen'].forEach(s => $(s).classList.add('hidden'));
 $(name).classList.remove('hidden');
 if(name === 'gameScreen'){
  $('headerRoomInfo').classList.remove('hidden');
  $('topRoomCode').textContent = 'ห้อง: ' + roomCode;
 } else {
  $('headerRoomInfo').classList.add('hidden');
  if(isExpanded) setFullscreenUI(false);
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

$('btnCreateRoom').onclick = async () => {
 ensureAudio();
 $('lobbyError').textContent = '';
 rule = $('lobbyRule').value;
 try {
  const res = await api('/api/create', {playerId, rule});
  if(res.ok){
   roomCode = res.code;
   myRole = 0;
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
 const code = $('inputRoomCode').value.trim().toUpperCase();
 if(code.length !== 3){
  $('lobbyError').textContent = 'กรุณาใส่รหัสห้องให้ครบ 3 ตัวอักษร/ตัวเลข';
  return;
 }
 $('lobbyError').textContent = '';
 try {
  const res = await api('/api/join', {code, playerId});
  if(res.ok){
   roomCode = code;
   myRole = 1;
   applyServerState(res.room);
   showScreen('gameScreen');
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
  applyServerState(res.room);
  showScreen('gameScreen');
 }
};

$('btnStartFriend').onclick = async () => {
 ensureAudio();
 const res = await api('/api/start_game', {code: roomCode, playerId});
 if(res.ok){
  applyServerState(res.room);
  showScreen('gameScreen');
 }
};

function leaveRoom(){
 stopPolling();
 clearTimeout(aiTimeout);
 roomCode = null;
 moving = false;
 if(isExpanded) setFullscreenUI(false);
 showScreen('lobbyScreen');
}
$('btnLeaveWait').onclick = leaveRoom;
$('leaveGame').onclick = leaveRoom;

function startPolling(){
 stopPolling();
 pollTimer = setInterval(syncTick, 220);
}
function stopPolling(){
 if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
}

async function syncTick(){
 if(!roomCode) return;
 try {
  const isMyTurn = (player === myRole) && !moving && (gameMode === 'online' || myRole === 0);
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
    return;
   }
   if(r.players.length >= 2){
    $('waitStatus').textContent = 'เพื่อนเข้าห้องแล้ว! (2/2) พร้อมเริ่มเกม';
    $('waitStatus').style.background = '#1f5e3b';
    $('btnStartFriend').classList.remove('hidden');
   } else {
    $('waitStatus').textContent = 'กำลังรอผู้เล่นคนที่ 2... (1/2)';
    $('btnStartFriend').classList.add('hidden');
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
  }
 } catch(e){}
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
 if(r.message) say(r.message);
 updateUI();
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
 const p1Title = myRole === 0 ? 'ผู้เล่น 1 (คุณ)' : 'ผู้เล่น 1';
 const p2Title = gameMode === 'ai'
  ? 'AI (' + (aiDifficulty==='easy'?'ง่าย':aiDifficulty==='medium'?'ปานกลาง':'ยาก') + ')'
  : (myRole === 1 ? 'ผู้เล่น 2 (คุณ)' : 'ผู้เล่น 2');

 $('score1').textContent = scores[0];
 $('score2').textContent = scores[1];
 $('fsScore1').textContent = scores[0];
 $('fsScore2').textContent = scores[1];
 $('p1name').textContent = p1Title;
 $('p2name').textContent = p2Title;
 $('fsP1Label').textContent = myRole === 0 ? 'คุณ (P1)' : 'ผู้เล่น 1';
 $('fsP2Label').textContent = gameMode === 'ai' ? 'AI' : (myRole === 1 ? 'คุณ (P2)' : 'ผู้เล่น 2');

 const myTurn = isMyTurnNow();
 const turnTxt = myTurn ? 'ตาของคุณ!' : (gameMode === 'ai' ? 'ตาของ AI...' : 'รอฝ่ายตรงข้าม...');
 $('turn').textContent = myTurn ? 'ตาของคุณ! (เล็งและแทง)' : (gameMode === 'ai' ? 'ตาของ AI กำลังคิด...' : 'รอฝ่ายตรงข้ามแทง...');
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
}

function cue(){ return balls.find(b => b.color === 'white' && b.active); }
function speed(b){ return Math.hypot(b.vx, b.vy); }
function anyMoving(){ return balls.some(b => b.active && speed(b) > 0.8); }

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
     if(b.color !== 'white'){ potted.push(b.color); stats.pots++; }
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
 if(rule !== 'practice'){
  if(firstHit === null) foul = 'ไม่ได้สัมผัสลูก';
  else if(!legal(firstHit)) foul = 'แทงโดนลูกผิดสี';

  if(foul){
   let pen = Math.max(4, values[firstHit] || 0, values[targetColor] || 0);
   scores[1 - player] += pen;
   stats.fouls++;
   player = 1 - player;
   say('ฟาวล์: ' + foul + ' • คู่แข่งได้ ' + pen + ' คะแนน');
  } else if(potted.length){
   if(onRed && potted.includes('red')){
    let n = potted.filter(c => c === 'red').length;
    scores[player] += n;
    onRed = false;
    targetColor = 'yellow';
    say('ลงลูกแดง +' + n + ' คะแนน • แทงลูกสีต่อ');
   } else if(!onRed){
    let cols = potted.filter(c => c !== 'red');
    if(cols.length){
     let pts = cols.reduce((s, c) => s + (values[c] || 0), 0);
     scores[player] += pts;
     const redsLeft = balls.some(b => b.active && b.color === 'red');
     if(redsLeft){
      respawnColors(cols);
      onRed = true;
      targetColor = 'red';
     } else {
      const order = ['yellow','green','brown','blue','pink','black'];
      const nextCol = order.find(c => balls.some(b => b.active && b.color === c));
      if(nextCol) targetColor = nextCol;
      else say('จบเกม! ผู้ชนะคือ ' + (scores[0] >= scores[1] ? 'ผู้เล่น 1' : 'ผู้เล่น 2'));
     }
     say('ลงลูกสี +' + pts + ' คะแนน');
    }
   } else {
    player = 1 - player;
    say('ลงลูกผิดสี เปลี่ยนตา');
   }
  } else {
   player = 1 - player;
   say('ไม่ลงหลุม เปลี่ยนตา');
  }
 } else {
  scores[player] += potted.reduce((s, c) => s + (values[c] || 1), 0);
  say('จบการแทง');
 }

 lastReplay = shotFrames.slice();
 shotFrames = [];
 potted = [];
 firstHit = null;
 updateUI();

 if(gameMode === 'ai' && myRole === 0){
  pushStateToServer();
  if(player === 1){
   clearTimeout(aiTimeout);
   aiTimeout = setTimeout(aiPlay, 950);
  }
 } else if(gameMode === 'online'){
  pushStateToServer();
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

function executePhysicsShot(dx, dy, p, fromRemote = false){
 const b = cue();
 if(!b) return;
 let d = Math.hypot(dx, dy);
 if(d < 4) return;

 ensureAudio();
 let actualAngle = Math.atan2(dy, dx);
 aimAngle = actualAngle;
 simChar.angle = actualAngle;
 simChar.strikeKick = 1.0;
 let actualPower = p;

 if(!fromRemote){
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
}

async function triggerShot(dx, dy, p){
 const b = cue();
 if(!b || moving || !isMyTurnNow()) return;

 const ballsBefore = JSON.parse(JSON.stringify(balls));
 executePhysicsShot(dx, dy, p, false);

 if(roomCode){
  lastShotSeq++;
  await api('/api/shoot', {
   code: roomCode,
   playerId,
   shotSeq: lastShotSeq,
   shot: {
    dx, dy, power: p,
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
 simChar.angle = aimAngle;
 simChar.bend = 0.85;

 setTimeout(() => {
  if(gameMode === 'ai' && player === 1 && !moving){
   executePhysicsShot(dx, dy, pwr, false);
  }
 }, 550);
}

// =========================================================================
// RENDERER 1: TOP-DOWN 2D VIEW
// =========================================================================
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
 if(c && !moving){
  let ang = myTurn ? aimAngle : (remoteAim ? Math.atan2(remoteAim.y - c.y, remoteAim.x - c.x) : aimAngle);
  let nx = Math.cos(ang), ny = Math.sin(ang);
  if(guide && myTurn){
   ctx.save();
   ctx.setLineDash([9, 8]);
   ctx.strokeStyle = '#fff9';
   ctx.lineWidth = 2;
   ctx.beginPath();
   ctx.moveTo(c.x, c.y);
   ctx.lineTo(c.x + nx * 680, c.y + ny * 680);
   ctx.stroke();
   ctx.restore();
  }
  let pullBack = drag ? Math.min(85, Math.hypot(c.x - drag.last.x, c.y - drag.last.y) * 0.3) : 0;
  ctx.strokeStyle = '#d5a56b';
  ctx.lineWidth = 8;
  ctx.beginPath();
  ctx.moveTo(c.x - nx * (145 + pullBack), c.y - ny * (145 + pullBack));
  ctx.lineTo(c.x - nx * (22 + pullBack), c.y - ny * (22 + pullBack));
  ctx.stroke();
  ctx.strokeStyle = '#2c82c9';
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(c.x - nx * (25 + pullBack), c.y - ny * (25 + pullBack));
  ctx.lineTo(c.x - nx * (21 + pullBack), c.y - ny * (21 + pullBack));
  ctx.stroke();
 }
}

// =========================================================================
// RENDERER 2: CASINO LOUNGE + FAR RAIL VIEW + OUTSIDE CHARACTER
// =========================================================================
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
   ctx.font = `900 ${Math.max(10, Math.round(24 * sp.scale))}px sans-serif`;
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
 feltGrad.addColorStop(0, '#0f5f3d');
 feltGrad.addColorStop(1, '#1b8a5a');
 drawWorldPoly(innerPoly, 0, feltGrad, '#36b57c', 3);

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

 if(c && !moving && guide && myTurn && stancePhase === 'bending_to_cue'){
  const aimFwdX = Math.cos(aimAngle), aimFwdY = Math.sin(aimAngle);
  const gA = toCam(c.x + aimFwdX * 16, c.y + aimFwdY * 16, 0.5);
  const gB = toCam(c.x + aimFwdX * 620, c.y + aimFwdY * 620, 0.5);
  const segG = clipSegmentToNearPlane(gA, gB, nearZ);
  if(segG){
   const p1 = projectCamPt(segG[0]), p2 = projectCamPt(segG[1]);
   ctx.save();
   ctx.setLineDash([10, 10]);
   ctx.strokeStyle = 'rgba(255,255,255,0.75)';
   ctx.lineWidth = 2.5;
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

 const hideCharDuringMyShot = (myTurn && !moving && stancePhase === 'bending_to_cue');
 const safeChar = clampOutsideTable(simChar.x, simChar.y);
 const charPtC = toCam(safeChar.x, safeChar.y, -150);
 if(!hideCharDuringMyShot && charPtC.depth >= nearZ){
  renderItems.push({type: 'character', depth: charPtC.depth, proj: projectCamPt(charPtC)});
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
  } else if(item.type === 'character'){
   const sc = item.proj.scale;
   const bx = item.proj.x;
   const by = item.proj.y;
   const stepBob = Math.abs(Math.sin(simChar.walkPhase)) * 7 * sc;
   const bendOffsetY = simChar.bend * 22 * sc;
   const forwardLeanX = Math.cos(simChar.angle) * simChar.bend * 12 * sc;

   ctx.save();
   ctx.fillStyle = 'rgba(0,0,0,0.45)';
   ctx.beginPath();
   ctx.ellipse(bx, by, 26 * sc, 10 * sc, 0, 0, Math.PI * 2);
   ctx.fill();

   const legSwing = Math.sin(simChar.walkPhase) * 10 * sc;
   ctx.strokeStyle = '#1b222c';
   ctx.lineWidth = Math.max(4, 9 * sc);
   ctx.lineCap = 'round';
   ctx.beginPath();
   ctx.moveTo(bx - 7 * sc, by - 42 * sc + bendOffsetY * 0.4);
   ctx.lineTo(bx - 8 * sc + legSwing, by - 2 * sc);
   ctx.moveTo(bx + 7 * sc, by - 42 * sc + bendOffsetY * 0.4);
   ctx.lineTo(bx + 8 * sc - legSwing, by - 2 * sc);
   ctx.stroke();

   const torsoTopX = bx + forwardLeanX;
   const torsoTopY = by - 88 * sc + bendOffsetY - stepBob;
   const torsoBotX = bx;
   const torsoBotY = by - 40 * sc + bendOffsetY * 0.4;

   ctx.strokeStyle = player === 0 ? '#2b547e' : '#7a2c3a';
   ctx.lineWidth = Math.max(8, 22 * sc);
   ctx.beginPath();
   ctx.moveTo(torsoBotX, torsoBotY);
   ctx.lineTo(torsoTopX, torsoTopY);
   ctx.stroke();

   const headX = torsoTopX + Math.cos(simChar.angle) * 6 * sc;
   const headY = torsoTopY - 16 * sc;
   const headR = Math.max(5, 12 * sc);
   ctx.fillStyle = '#f2c6a0';
   ctx.beginPath();
   ctx.arc(headX, headY, headR, 0, Math.PI * 2);
   ctx.fill();
   ctx.fillStyle = '#241712';
   ctx.beginPath();
   ctx.arc(headX, headY - 2 * sc, headR * 0.95, Math.PI, Math.PI * 2);
   ctx.fill();

   if(c && !moving){
    const cueAng = myTurn ? aimAngle : (remoteAim ? Math.atan2(remoteAim.y - c.y, remoteAim.x - c.x) : simChar.angle);
    const kick = simChar.strikeKick * 28 * sc;
    const handX = torsoTopX + Math.cos(cueAng) * (10 * sc) - Math.cos(cueAng) * kick;
    const handY = torsoTopY + 8 * sc + Math.sin(cueAng) * (6 * sc);
    const tipX = handX + Math.cos(cueAng) * (76 * sc);
    const tipY = handY + Math.sin(cueAng) * (28 * sc);

    ctx.strokeStyle = '#e5b578';
    ctx.lineWidth = Math.max(2.5, 5 * sc);
    ctx.beginPath();
    ctx.moveTo(handX - Math.cos(cueAng) * (32 * sc), handY - Math.sin(cueAng) * (12 * sc));
    ctx.lineTo(tipX, tipY);
    ctx.stroke();
   }

   ctx.fillStyle = 'rgba(12, 18, 16, 0.82)';
   ctx.font = `bold ${Math.max(10, Math.round(13 * sc))}px sans-serif`;
   ctx.textAlign = 'center';
   ctx.fillText(simChar.roleLabel, headX, headY - headR - 7 * sc);
   ctx.textAlign = 'left';
   ctx.restore();
  }
 }

 const showMyCueStick = c && !moving && myTurn && stancePhase === 'bending_to_cue';
 if(showMyCueStick){
  const sFwdX = Math.cos(aimAngle), sFwdY = Math.sin(aimAngle);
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
   ctx.beginPath();
   ctx.moveTo(pTip.x, pTip.y);
   ctx.lineTo(pButt.x, pButt.y);
   ctx.stroke();

   ctx.strokeStyle = chalkLevel > 20 ? '#3aa0ff' : '#9aa5ad';
   ctx.lineWidth = Math.max(5, 15 * pTip.scale);
   ctx.beginPath();
   ctx.moveTo(pTip.x, pTip.y);
   ctx.lineTo(pTip.x + (pButt.x - pTip.x) * 0.04, pTip.y + (pButt.y - pTip.y) * 0.04);
   ctx.stroke();
   ctx.restore();
  }
 }

 ctx.save();
 ctx.fillStyle = 'rgba(10, 18, 15, 0.78)';
 ctx.beginPath();
 ctx.roundRect(16, H - 42, 390, 28, 8);
 ctx.fill();
 ctx.fillStyle = '#e7d49c';
 ctx.font = 'bold 12px sans-serif';
 let stanceText = 'ตัวละครอยู่นอกขอบโต๊ะ • เห็นลูกและทุกหลุมมุมชัดเจน';
 if(moving) stanceText = 'ลูกกำลังวิ่ง • ตัวละครอยู่นอกขอบโต๊ะ ไม่บังลูก';
 else if(!myTurn) stanceText = `${simChar.roleLabel} ยืนอยู่นอกขอบโต๊ะ กำลังเล็งและแทง`;
 else if(stancePhase === 'walking_to_spot') stanceText = 'เดินไปมุมลูกขาว (อยู่นอกขอบโต๊ะ)...';
 else if(stancePhase === 'bending_to_cue') stanceText = `ก้มแทง • แรง ${power}% • ลากซ้าย-ขวาเล็ง / ถอยหลังเพิ่มแรง`;
 ctx.fillText(stanceText, 26, H - 23);
 ctx.restore();
}

function drawChalkOverlay(){
 if(chalkAnim <= 0) return;
 chalkAnim = Math.max(0, chalkAnim - 0.03);
 ctx.save();
 ctx.globalAlpha = Math.min(1, chalkAnim * 1.4);
 ctx.fillStyle = 'rgba(12, 24, 36, 0.78)';
 ctx.fillRect(W * 0.5 - 150, H * 0.5 - 52, 300, 104);
 ctx.strokeStyle = '#5ec2ff';
 ctx.lineWidth = 2;
 ctx.strokeRect(W * 0.5 - 150, H * 0.5 - 52, 300, 104);

 const cx = W * 0.5 - 88, cy = H * 0.5 - 14 + Math.sin(chalkAnim * 24) * 6;
 ctx.fillStyle = '#2c82c9';
 ctx.fillRect(cx, cy, 32, 28);
 ctx.strokeStyle = '#9cd8ff';
 ctx.strokeRect(cx, cy, 32, 28);

 ctx.fillStyle = '#dff3ff';
 ctx.font = 'bold 18px sans-serif';
 ctx.fillText('ฝนหัวไม้คิวเรียบร้อย!', W * 0.5 - 42, H * 0.5 + 6);
 ctx.restore();
}

function draw(dt = 0.016){
 if(viewMode === 'cue3d'){
  updateCharacterAndStance(dt);
  drawCue3D();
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
 const canAim = !moving && isMyTurnNow() && stancePhase === 'bending_to_cue';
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
 } else if(drag.mode === 'aim' && viewMode === 'cue3d'){
  const c = cue();
  if(!c) return;
  aimAngle += dxMove * 0.0042;
  const pullDist = Math.max(0, p.y - drag.start.y);
  if(pullDist > 4){
   setPowerValue(drag.basePower + pullDist * 0.45);
  }
  aim = {x: c.x + Math.cos(aimAngle) * 240, y: c.y + Math.sin(aimAngle) * 240};
 } else if(drag.mode === 'aim' && viewMode === 'top2d'){
  const c = cue();
  if(!c) return;
  aimAngle = Math.atan2(c.y - p.y, c.x - p.x);
  const pullBackDist = Math.hypot(p.x - drag.start.x, p.y - drag.start.y);
  if(pullBackDist > 4){
   setPowerValue(drag.basePower + pullBackDist * 0.35);
  }
  aim = {x: c.x + Math.cos(aimAngle) * 240, y: c.y + Math.sin(aimAngle) * 240};
 }
 drag.last = p;
});

canvas.addEventListener('pointerup', e => {
 if(!drag) return;
 const p = pointer(e);
 if(drag.mode === 'aim' && !moving && isMyTurnNow()){
  const c = cue();
  if(c){
   if(viewMode === 'cue3d'){
    const pullDist = p.y - drag.start.y;
    if(pullDist > 16){
     const pwr = Math.max(15, Math.min(100, power));
     triggerShot(Math.cos(aimAngle) * 120, Math.sin(aimAngle) * 120, pwr);
    }
   } else {
    const dx = c.x - p.x, dy = c.y - p.y;
    if(Math.hypot(dx, dy) > 12){
     const pwr = Math.max(15, Math.min(100, power));
     triggerShot(dx, dy, pwr);
    }
   }
  }
 }
 drag = null;
});

$('power').addEventListener('input', e => {
 setPowerValue(+e.target.value);
});
$('guide').onchange = e => guide = e.target.checked;
$('sound').onclick = () => {
 sound = !sound;
 $('sound').textContent = 'เสียง: ' + (sound ? 'เปิด' : 'ปิด');
 if(sound) ensureAudio();
};

$('rack').onclick = async () => {
 if(!roomCode) return;
 const res = await api('/api/reset_rack', {code: roomCode, playerId});
 if(res.ok) applyServerState(res.room);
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
 draw(dt);
 requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
})();
</script>
</body>
</html>"""

class Handler(BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/health":
            self._send_json({"name": "NEXORA Online 3D Cue", "status": "running", "port": PORT, "rooms": len(ROOMS)})
        else:
            self.send_error(404, "Not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        data = self._read_json()

        with ROOMS_LOCK:
            now = time.time()
            expired = [k for k, v in ROOMS.items() if now - v.get("updated", now) > 7200]
            for k in expired:
                del ROOMS[k]

            if parsed.path == "/api/create":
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
                    "balls": create_initial_rack(rule),
                    "scores": [0, 0],
                    "turn": 0,
                    "onRed": True,
                    "targetColor": "red",
                    "stats": {"shots": 0, "pots": 0, "fouls": 0},
                    "message": "จัดลูกเรียบร้อย • ผู้เล่น 1 เริ่มแทง",
                    "shotSeq": 0,
                    "lastShot": None,
                    "remoteAim": None,
                    "version": 1,
                    "updated": now
                }
                ROOMS[code] = room
                return self._send_json({"ok": True, "code": code, "room": room})

            elif parsed.path == "/api/join":
                code = str(data.get("code", "")).strip().upper()
                pid = data.get("playerId", "p2")
                if code not in ROOMS:
                    return self._send_json({"ok": False, "error": "ไม่พบรหัสห้อง " + code})
                room = ROOMS[code]
                if room["mode"] == "ai":
                    return self._send_json({"ok": False, "error": "ห้องนี้กำลังเล่นกับ AI"})
                if pid not in room["players"]:
                    if len(room["players"]) >= 2:
                        return self._send_json({"ok": False, "error": "ห้องเต็มแล้ว (2/2)"})
                    room["players"].append(pid)
                room["status"] = "playing"
                room["version"] += 1
                room["updated"] = now
                return self._send_json({"ok": True, "room": room})

            elif parsed.path == "/api/start_game":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False, "error": "ไม่พบห้อง"})
                room = ROOMS[code]
                room["status"] = "playing"
                room["mode"] = "online"
                room["version"] += 1
                room["updated"] = now
                return self._send_json({"ok": True, "room": room})

            elif parsed.path == "/api/start_ai":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False, "error": "ไม่พบห้อง"})
                room = ROOMS[code]
                room["status"] = "playing"
                room["mode"] = "ai"
                room["aiDifficulty"] = data.get("difficulty", "medium")
                room["message"] = "เริ่มเกมกับ AI • ตาคุณเริ่มแทงก่อน"
                room["version"] += 1
                room["updated"] = now
                return self._send_json({"ok": True, "room": room})

            elif parsed.path == "/api/sync":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False, "error": "Room closed"})
                room = ROOMS[code]
                if data.get("aim") is not None:
                    room["remoteAim"] = data["aim"]
                room["updated"] = now
                return self._send_json({"ok": True, "room": room})

            elif parsed.path == "/api/shoot":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False})
                room = ROOMS[code]
                room["shotSeq"] = max(room["shotSeq"] + 1, int(data.get("shotSeq", 1)))
                room["lastShot"] = data.get("shot")
                room["remoteAim"] = None
                room["updated"] = now
                return self._send_json({"ok": True})

            elif parsed.path == "/api/update":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False})
                room = ROOMS[code]
                for field in ("balls", "scores", "turn", "onRed", "targetColor", "stats", "message"):
                    if field in data:
                        room[field] = data[field]
                room["version"] += 1
                room["updated"] = now
                return self._send_json({"ok": True})

            elif parsed.path == "/api/reset_rack":
                code = str(data.get("code", "")).strip().upper()
                if code not in ROOMS:
                    return self._send_json({"ok": False})
                room = ROOMS[code]
                room["balls"] = create_initial_rack(room["rule"])
                room["scores"] = [0, 0]
                room["turn"] = 0
                room["onRed"] = True
                room["targetColor"] = "red"
                room["stats"] = {"shots": 0, "pots": 0, "fouls": 0}
                room["message"] = "จัดลูกใหม่เรียบร้อย • ผู้เล่น 1 เริ่มแทง"
                room["lastShot"] = None
                room["version"] += 1
                room["updated"] = now
                return self._send_json({"ok": True, "room": room})

        self.send_error(404, "Endpoint not found")

    def log_message(self, fmt, *args):
        if "/api/sync" not in (args[0] if args else ""):
            print("[NEXORA]", fmt % args)

def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("=" * 54)
    print(" NEXORA SNOOKER - BLUE CHALK IN-SCREEN & PULL POWER")
    print(f" Local Access : http://127.0.0.1:{PORT}")
    print(f" Online / LAN : http://YOUR-IP-ADDRESS:{PORT}")
    print(" Port         : 5000 (Standard Library Only)")
    print(" Press CTRL+C to stop.")
    print("=" * 54)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nNEXORA stopped.")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()