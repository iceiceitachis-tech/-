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
<title>NEXORA Snooker Online</title>
<style>
:root{color-scheme:dark;--gold:#e2bd68;--panel:#202a2a;--muted:#b9c7c0;--accent:#2e8b57}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(ellipse at top,#263b34,#101715 70%);color:#f4f3eb;font-family:system-ui,-apple-system,sans-serif;touch-action:pan-y;min-height:100vh}
header{padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;border-bottom:1px solid #2e4039}
.brand{font-size:clamp(22px,4vw,32px);font-weight:900;letter-spacing:3px;color:var(--gold)}
.sub{font-size:12px;color:var(--muted)}
main{max-width:1200px;margin:auto;padding:12px 12px 24px}

/* Lobby & Room UI */
.lobby-box{max-width:480px;margin:30px auto;background:#1a2521;border:1px solid #44594e;border-radius:18px;padding:24px;box-shadow:0 20px 50px #0009;text-align:center}
.lobby-title{font-size:22px;font-weight:800;color:var(--gold);margin-bottom:6px}
.lobby-desc{font-size:13px;color:var(--muted);margin-bottom:20px}
.lobby-section{background:#121a17;border:1px solid #31423a;border-radius:12px;padding:16px;margin-bottom:16px}
.code-display{font-size:44px;font-weight:900;letter-spacing:10px;color:#fff;background:#0c1210;border:2px dashed var(--gold);border-radius:12px;padding:12px;margin:12px 0;font-family:monospace}
.code-input{width:160px;text-align:center;font-size:28px;font-weight:900;letter-spacing:8px;text-transform:uppercase;background:#0c1210;color:var(--gold);border:2px solid #5b7064;border-radius:10px;padding:10px;font-family:monospace}
.code-input:focus{outline:none;border-color:var(--gold)}
.btn-group{display:flex;gap:10px;justify-content:center;flex-wrap:wrap;margin-top:12px}
.status-badge{display:inline-block;padding:4px 12px;border-radius:20px;font-size:12px;font-weight:700;background:#2b3b34;color:#a8e6cf;margin-bottom:10px}

/* Game UI */
.hidden{display:none!important}
.scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;margin:5px 0 10px}
.score{background:linear-gradient(145deg,#26332f,#18211f);border:1px solid #53665b;border-radius:12px;padding:10px;text-align:center;transition:all .2s}
.score.active-turn{border-color:var(--gold);box-shadow:0 0 15px #e2bd6844}
.score strong{display:block;font-size:clamp(23px,4vw,34px);color:var(--gold)}
.score small{color:var(--muted)}
.turn{align-self:center;text-align:center;color:#f3dfa9;font-weight:700;font-size:14px;background:#18221e;padding:8px 14px;border-radius:10px;border:1px solid #3c4f46}

/* Table Stage & Fullscreen Mode */
.stage{background:#151d1b;border:1px solid #43534b;border-radius:16px;padding:8px;box-shadow:0 18px 50px #0008;position:relative;transition:all .25s ease}
canvas{display:block;width:100%;height:auto;aspect-ratio:1.72/1;border-radius:10px;touch-action:none}

.fs-btn{
 position:absolute;top:14px;right:14px;z-index:20;
 background:rgba(16,24,21,0.88);backdrop-filter:blur(6px);
 border:1.5px solid var(--gold);color:var(--gold);
 border-radius:10px;padding:7px 12px;font-size:12px;font-weight:800;
 min-height:34px;cursor:pointer;box-shadow:0 4px 15px #0008;
 display:flex;align-items:center;gap:6px;
}
.fs-btn:hover{background:#2a3b34;color:#fff}

/* HUD Elements in Fullscreen */
.fs-score-left, .fs-score-right, .fs-turn-topleft{
 display:none;position:fixed;z-index:25;
 background:rgba(16,24,21,0.88);backdrop-filter:blur(8px);
 border:1.5px solid #53665b;border-radius:10px;padding:6px 13px;
 font-size:12px;font-weight:700;color:#f4f3eb;pointer-events:none;
 align-items:center;gap:6px;box-shadow:0 4px 16px #0009;
}
.fs-turn-topleft{
 top:10px;left:12px;
 border-color:rgba(226,189,104,0.65);color:#f3dfa9;white-space:nowrap;
}
.fs-score-left{bottom:10px;left:12px;border-color:rgba(226,189,104,0.6)}
.fs-score-right{bottom:10px;right:12px;border-color:rgba(226,189,104,0.6)}
.fs-score-left b, .fs-score-right b{color:var(--gold);font-size:16px;font-weight:900}
.fs-active{border-color:var(--gold)!important;box-shadow:0 0 14px rgba(226,189,104,0.35)}

/* Fullscreen Active Styles - Tight, clean clearance so HUD never touches the table */
.stage.is-fullscreen{
 position:fixed!important;inset:0!important;z-index:9999!important;
 width:100vw!important;height:100vh!important;margin:0!important;
 padding:42px 8px 42px 8px!important;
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
.stage.is-fullscreen .fs-turn-topleft{display:flex}

.controls{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px}
button,select{background:#293631;color:#fff;border:1px solid #5b7064;border-radius:10px;padding:11px 12px;font-size:14px;font-weight:700;min-height:44px;cursor:pointer;transition:transform .1s,background .15s}
button:hover{background:#34453e}
button:active{transform:scale(.97)}
button.primary{background:linear-gradient(135deg,#9e7932,#78591e);border-color:#e2bd68;color:#fff}
button.ai-btn{background:linear-gradient(135deg,#236b48,#174a31);border-color:#4cd192;color:#fff}
button.danger{background:#5e2626;border-color:#a84444}
.panel{margin-top:10px;background:#1c2723;border:1px solid #3e5147;border-radius:12px;padding:12px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.row label{font-size:13px;color:var(--muted)}
input[type=range]{width:min(240px,55vw);accent-color:var(--gold)}
#message{color:#f4d88d;min-height:24px;font-weight:700;font-size:15px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}
.stat{background:#111a17;border-radius:8px;padding:8px;text-align:center;font-size:12px;color:var(--muted)}
.stat b{display:block;color:#fff;font-size:18px}
.room-pill{background:#121a17;border:1px solid var(--gold);color:var(--gold);padding:4px 10px;border-radius:8px;font-family:monospace;font-weight:900;font-size:14px}
@media(max-width:650px){
 .controls{grid-template-columns:repeat(2,minmax(0,1fr))}
 .stage{padding:4px}
 button,select{font-size:13px;padding:9px 8px}
 .stage.is-fullscreen{padding:38px 6px 38px 6px!important}
 .fs-btn{top:8px;right:10px;padding:5px 10px;font-size:11px;min-height:30px}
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
  <div class="sub">SNOOKER • REAL-TIME ONLINE & AI</div>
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
   <div class="fs-score-left" id="fsCardP1">
    <span id="fsP1Label">ผู้เล่น 1</span>: <b id="fsScore1">0</b>
   </div>
   <div class="fs-score-right" id="fsCardP2">
    <span id="fsP2Label">ผู้เล่น 2</span>: <b id="fsScore2">0</b>
   </div>

   <button class="fs-btn" id="btnFullscreen" title="ขยายโต๊ะเต็มหน้าจอ">⛶ ขยายเต็มจอ</button>
   <canvas id="table" width="1200" height="700"></canvas>
  </div>

  <div class="panel">
   <div class="row">
    <label for="power">แรงแทง</label>
    <input id="power" type="range" min="10" max="100" value="55">
    <b id="powerval">55%</b>
    <label><input id="guide" type="checkbox" checked> เส้นช่วยเล็ง</label>
    <span style="margin-left:auto;font-size:12px;color:#8fa89b" id="syncIndicator">● ออนไลน์เรียลไทม์</span>
   </div>
  </div>
  <div class="controls">
   <button class="primary" id="rack">จัดลูกใหม่</button>
   <button id="replay">ดูรีเพลย์ล่าสุด</button>
   <button id="sound">เสียง: เปิด</button>
   <button class="danger" id="leaveGame">ออกจากห้อง</button>
  </div>
  <div class="panel">
   <div id="message">ลากจากลูกขาวออกไปด้านหลังเพื่อกำหนดแรง แล้วปล่อยเพื่อแทง</div>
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

// Physics & Game State
let balls = [], scores = [0, 0], player = 0;
let moving = false, drag = null, power = 55, guide = true, sound = true, aim = {x:0, y:0};
let remoteAim = null;
let onRed = true, targetColor = 'red', firstHit = null, potted = [], lastReplay = [], replayTimer = null;
let stats = {shots:0, pots:0, fouls:0};
let audioCtx = null, aiTimeout = null, shotFrames = [];

const $ = id => document.getElementById(id);
function say(s){ $('message').textContent = s; }

// Fullscreen Toggle Logic
const stageEl = $('tableStage');
const btnFs = $('btnFullscreen');

function setFullscreenUI(active){
 isExpanded = active;
 stageEl.classList.toggle('is-fullscreen', active);
 btnFs.innerHTML = active ? '✕ ย่อหน้าจอ' : '⛶ ขยายเต็มจอ';
 document.body.style.overflow = active ? 'hidden' : '';
}

btnFs.onclick = async () => {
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
   else if(document.webkitFullscreenElement) await document.webkitExitFullscreen();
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

// API Helper
async function api(path, payload = null){
 const opts = payload ? {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify(payload)
 } : {method: 'GET'};
 const res = await fetch(path, opts);
 return await res.json();
}

// Lobby Actions
$('btnCreateRoom').onclick = async () => {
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
 aiDifficulty = $('waitAiDiff').value;
 const res = await api('/api/start_ai', {code: roomCode, playerId, difficulty: aiDifficulty});
 if(res.ok){
  applyServerState(res.room);
  showScreen('gameScreen');
 }
};

$('btnStartFriend').onclick = async () => {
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

// Real-time Sync Polling
function startPolling(){
 stopPolling();
 pollTimer = setInterval(syncTick, 250);
}
function stopPolling(){
 if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
}

async function syncTick(){
 if(!roomCode) return;
 try {
  const isMyTurn = (player === myRole) && !moving && (gameMode === 'online' || myRole === 0);
  const payload = {
   code: roomCode,
   playerId: playerId,
   aim: isMyTurn ? aim : null
  };
  const res = await api('/api/sync', payload);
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

  if(r.remoteAim && player !== myRole){
   remoteAim = r.remoteAim;
  } else {
   remoteAim = null;
  }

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
 const payload = Object.assign({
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
 }, extra);
 await api('/api/update', payload);
}

// UI & Sound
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

 const isMyTurn = (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
 const turnTxt = isMyTurn ? 'ตาของคุณ!' : (gameMode === 'ai' ? 'ตาของ AI...' : 'รอฝ่ายตรงข้าม...');
 $('turn').textContent = isMyTurn ? 'ตาของคุณ! (เล็งและแทง)' : (gameMode === 'ai' ? 'ตาของ AI กำลังคิด...' : 'รอฝ่ายตรงข้ามแทง...');
 $('fsTurn').textContent = turnTxt;
 $('turn').style.borderColor = isMyTurn ? '#e2bd68' : '#3c4f46';

 $('cardP1').classList.toggle('active-turn', player === 0);
 $('cardP2').classList.toggle('active-turn', player === 1);
 $('fsCardP1').classList.toggle('fs-active', player === 0);
 $('fsCardP2').classList.toggle('fs-active', player === 1);

 $('shots').textContent = stats.shots;
 $('pots').textContent = stats.pots;
 $('fouls').textContent = stats.fouls;
}

function cue(){ return balls.find(b => b.color === 'white' && b.active); }
function speed(b){ return Math.hypot(b.vx, b.vy); }
function anyMoving(){ return balls.some(b => b.active && speed(b) > 0.8); }

function beep(freq=180, dur=.045, vol=.045){
 if(!sound) return;
 try{
  audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
  let o = audioCtx.createOscillator(), g = audioCtx.createGain();
  o.frequency.value = freq; g.gain.value = vol;
  o.connect(g); g.connect(audioCtx.destination);
  o.start(); g.gain.exponentialRampToValueAtTime(.001, audioCtx.currentTime + dur);
  o.stop(audioCtx.currentTime + dur);
 }catch(e){}
}

// Physics Engine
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
    beep(210, .025, .025);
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
   if(b.x < table.x + R){ b.x = table.x + R; b.vx = Math.abs(b.vx) * .87; beep(100,.025,.02); }
   if(b.x > table.x + table.w - R){ b.x = table.x + table.w - R; b.vx = -Math.abs(b.vx) * .87; beep(100,.025,.02); }
   if(b.y < table.y + R){ b.y = table.y + R; b.vy = Math.abs(b.vy) * .87; beep(100,.025,.02); }
   if(b.y > table.y + table.h - R){ b.y = table.y + table.h - R; b.vy = -Math.abs(b.vy) * .87; beep(100,.025,.02); }
  }
  collisions();
  for(const b of balls){
   if(!b.active) continue;
   for(const [px, py] of pockets){
    if(Math.hypot(b.x - px, b.y - py) < 26){
     b.active = false;
     b.vx = 0; b.vy = 0;
     if(b.color !== 'white'){ potted.push(b.color); stats.pots++; }
     beep(70, .09, .06);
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
   aiTimeout = setTimeout(aiPlay, 900);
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
 b.vx = (dx / d) * (220 + p * 8.5);
 b.vy = (dy / d) * (220 + p * 8.5);
 moving = true;
 drag = null;
 firstHit = null;
 potted = [];
 stats.shots++;
 shotFrames = [];
 beep(330, .07, .07);
 updateUI();
}

async function triggerShot(dx, dy, p){
 const b = cue();
 if(!b || moving) return;
 const isMyTurn = (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
 if(!isMyTurn) return;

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

 executePhysicsShot(dx, dy, pwr, false);
}

// Drawing
function rounded(x, y, w, h, r, color){
 ctx.fillStyle = color;
 ctx.beginPath();
 ctx.roundRect(x, y, w, h, r);
 ctx.fill();
}

function draw(){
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
 const isMyTurn = (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
 if(c && !moving){
  let activeAim = isMyTurn ? aim : remoteAim;
  if(activeAim){
   let tx = activeAim.x || c.x + 180, ty = activeAim.y || c.y;
   let dx = tx - c.x, dy = ty - c.y, d = Math.hypot(dx, dy) || 1, nx = dx / d, ny = dy / d;
   if(guide){
    ctx.save();
    ctx.setLineDash([9, 8]);
    ctx.strokeStyle = isMyTurn ? '#fff9' : '#e2bd6888';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(c.x, c.y);
    ctx.lineTo(c.x + nx * 680, c.y + ny * 680);
    ctx.stroke();
    ctx.restore();
   }
   let pullBack = drag ? Math.min(80, Math.hypot(c.x - drag.last.x, c.y - drag.last.y) * 0.25) : 0;
   ctx.strokeStyle = '#d5a56b';
   ctx.lineWidth = 8;
   ctx.beginPath();
   ctx.moveTo(c.x - nx * (145 + pullBack), c.y - ny * (145 + pullBack));
   ctx.lineTo(c.x - nx * (22 + pullBack), c.y - ny * (22 + pullBack));
   ctx.stroke();
   ctx.strokeStyle = '#f0d2a0';
   ctx.lineWidth = 2;
   ctx.stroke();
  }
 }

 if(moving){
  shotFrames.push(balls.map(b => ({x:b.x, y:b.y, active:b.active, color:b.color})));
  if(shotFrames.length > 500) shotFrames.shift();
 }
}

// Pointer Controls
function pointer(e){
 const r = canvas.getBoundingClientRect();
 return {x: (e.clientX - r.left) * W / r.width, y: (e.clientY - r.top) * H / r.height};
}

canvas.addEventListener('pointerdown', e => {
 const isMyTurn = (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
 if(moving || !isMyTurn) return;
 const p = pointer(e), c = cue();
 if(!c) return;
 drag = {start: p, last: p};
 aim = p;
 canvas.setPointerCapture(e.pointerId);
 e.preventDefault();
});

canvas.addEventListener('pointermove', e => {
 const isMyTurn = (gameMode === 'ai' && player === 0) || (gameMode === 'online' && player === myRole);
 if(!isMyTurn) return;
 const p = pointer(e);
 if(drag){
  drag.last = p;
  const c = cue();
  if(c){
   aim = {x: c.x + (c.x - p.x), y: c.y + (c.y - p.y)};
   let pNow = Math.max(10, Math.min(100, Math.round(Math.hypot(c.x - p.x, c.y - p.y) / 3)));
   $('power').value = pNow;
   $('powerval').textContent = pNow + '%';
  }
 } else {
  aim = p;
 }
});

canvas.addEventListener('pointerup', e => {
 if(!drag) return;
 const p = pointer(e), c = cue();
 if(c){
  let dx = c.x - p.x, dy = c.y - p.y;
  let dist = Math.hypot(dx, dy);
  if(dist > 12){
   let powerNow = Math.max(10, Math.min(100, dist / 3));
   triggerShot(dx, dy, powerNow);
  }
 }
 drag = null;
});

$('power').addEventListener('input', e => {
 $('powerval').textContent = e.target.value + '%';
 power = +e.target.value;
});
$('guide').onchange = e => guide = e.target.checked;
$('sound').onclick = () => { sound = !sound; $('sound').textContent = 'เสียง: ' + (sound ? 'เปิด' : 'ปิด'); };

$('rack').onclick = async () => {
 if(!roomCode) return;
 const res = await api('/api/reset_rack', {code: roomCode, playerId});
 if(res.ok) applyServerState(res.room);
};

$('replay').onclick = () => {
 if(!lastReplay.length){ say('ยังไม่มีรีเพลย์ • แทงอย่างน้อยหนึ่งครั้งก่อน'); return; }
 let i = 0;
 clearInterval(replayTimer);
 replayTimer = setInterval(() => {
  if(i >= lastReplay.length){ clearInterval(replayTimer); return; }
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
 let dt = (now - last) / 1000;
 last = now;
 if(moving) physics(dt);
 draw();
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
            self._send_json({"name": "NEXORA Online", "status": "running", "port": PORT, "rooms": len(ROOMS)})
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
    print("=" * 52)
    print(" NEXORA SNOOKER - REAL-TIME MULTIPLAYER & AI")
    print(f" Local Access : http://127.0.0.1:{PORT}")
    print(f" Online / LAN : http://YOUR-IP-ADDRESS:{PORT}")
    print(" Port         : 5000 (Standard Library Only)")
    print(" Press CTRL+C to stop.")
    print("=" * 52)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nNEXORA stopped.")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()