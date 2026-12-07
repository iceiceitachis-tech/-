#!/usr/bin/env python3
# NEXORA Snooker - No Pygame, no Flask, no extra Python packages.
# Run: python nexora.py
# Open: http://127.0.0.1:5000
# Python standard library only. The game runs in the mobile/desktop browser.

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

HOST = "0.0.0.0"
PORT = 5000

HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>NEXORA Snooker</title>
<style>
:root{color-scheme:dark;--gold:#e2bd68;--panel:#202a2a;--muted:#b9c7c0}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(ellipse at top,#263b34,#101715 70%);color:#f4f3eb;font-family:system-ui, sans-serif;touch-action:pan-y}
header{padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.brand{font-size:clamp(22px,4vw,34px);font-weight:900;letter-spacing:3px;color:var(--gold)}
.sub{font-size:12px;color:var(--muted)}
main{max-width:1200px;margin:auto;padding:0 12px 22px}
.scoreboard{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;margin:5px 0 10px}
.score{background:linear-gradient(145deg,#26332f,#18211f);border:1px solid #53665b;border-radius:12px;padding:10px;text-align:center}
.score strong{display:block;font-size:clamp(23px,4vw,34px);color:var(--gold)}
.score small{color:var(--muted)}
.turn{align-self:center;text-align:center;color:#f3dfa9;font-weight:700;font-size:13px}
.stage{background:#151d1b;border:1px solid #43534b;border-radius:16px;padding:8px;box-shadow:0 18px 50px #0008}
canvas{display:block;width:100%;height:auto;aspect-ratio:1.72/1;border-radius:10px;touch-action:none}
.controls{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px}
button,select{background:#293631;color:#fff;border:1px solid #5b7064;border-radius:10px;padding:11px 9px;font-size:14px;font-weight:650;min-height:42px}
button:active{transform:scale(.98);background:#40564b}
button.primary{background:#8c6c2e;border-color:#d9b75e;color:#fff}
.panel{margin-top:10px;background:#1c2723;border:1px solid #3e5147;border-radius:12px;padding:12px}
.row{display:flex;gap:9px;align-items:center;flex-wrap:wrap}
.row label{font-size:13px;color:var(--muted)}
input[type=range]{width:min(250px,55vw);accent-color:var(--gold)}
#message{color:#f4d88d;min-height:24px;font-weight:650}
.help{font-size:12px;line-height:1.6;color:#c1cec7}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}
.stat{background:#111a17;border-radius:8px;padding:8px;text-align:center;font-size:12px;color:var(--muted)}
.stat b{display:block;color:#fff;font-size:18px}
@media(max-width:650px){.controls{grid-template-columns:repeat(2,minmax(0,1fr))}.scoreboard{grid-template-columns:1fr auto 1fr}.stage{padding:4px}button,select{font-size:13px;padding:9px 6px}}
</style>
</head>
<body>
<header><div><div class="brand">NEXORA</div><div class="sub">SNOOKER • BROWSER EDITION</div></div>
<div class="sub">เล่นผ่านมือถือได้ • ไม่ต้องติดตั้ง Pygame</div></header>
<main>
<div class="scoreboard">
 <div class="score"><small id="p1name">ผู้เล่น 1</small><strong id="score1">0</strong><small>คะแนน</small></div>
 <div class="turn" id="turn">ตาผู้เล่น 1</div>
 <div class="score"><small id="p2name">ผู้เล่น 2</small><strong id="score2">0</strong><small>คะแนน</small></div>
</div>
<div class="stage"><canvas id="table" width="1200" height="700"></canvas></div>
<div class="panel">
 <div class="row"><label for="power">แรงแทง</label><input id="power" type="range" min="10" max="100" value="55"><b id="powerval">55%</b>
 <label><input id="guide" type="checkbox" checked> เส้นช่วยเล็ง</label></div>
 <div class="row" style="margin-top:10px">
  <label>โหมด</label><select id="mode"><option value="two">2 คนเล่น</option><option value="ai">เล่นกับ AI</option></select>
  <label>กติกา</label><select id="rule"><option value="15">15 ลูกแดง</option><option value="6">6 ลูกแดง</option><option value="practice">ฝึกซ้อม</option></select>
  <label>ระดับ AI</label><select id="difficulty"><option value="easy">ง่าย</option><option value="medium" selected>ปานกลาง</option><option value="hard">ยาก</option></select>
 </div>
</div>
<div class="controls">
 <button class="primary" id="newgame">เริ่มเกมใหม่</button>
 <button id="rack">จัดลูกใหม่</button>
 <button id="save">บันทึกเกม</button>
 <button id="load">โหลดเกม</button>
 <button id="replay">ดูรีเพลย์การแทง</button>
 <button id="camera">เปลี่ยนมุมโต๊ะ</button>
 <button id="resetstats">ล้างสถิติ</button>
 <button id="sound">เสียง: เปิด</button>
</div>
<div class="panel">
 <div id="message">ลากจากลูกขาวออกไปด้านหลังเพื่อกำหนดแรง แล้วปล่อยเพื่อแทง</div>
 <div class="stats">
  <div class="stat">จำนวนครั้งที่แทง<b id="shots">0</b></div>
  <div class="stat">ลูกลงหลุม<b id="pots">0</b></div>
  <div class="stat">ฟาวล์<b id="fouls">0</b></div>
 </div>
</div>
<div class="panel help">
 <b>วิธีเล่น:</b> แตะ/คลิกบริเวณโต๊ะเพื่อเล็งทิศทาง จากนั้นลากถอยหลังจากลูกขาวเพื่อเพิ่มแรง และปล่อยเพื่อแทง
 ลูกสนุกเกอร์จะเคลื่อนที่ ชนกัน กระทบขอบโต๊ะ และตกหลุมตามฟิสิกส์จำลอง
 <br>ปุ่มบันทึกจะเก็บเกมไว้ในเบราว์เซอร์เครื่องนี้ • รีเพลย์แสดงการแทงล่าสุด
</div>
</main>
<script>
(()=>{
"use strict";
const canvas=document.getElementById('table'),ctx=canvas.getContext('2d');
const W=1200,H=700,table={x:95,y:65,w:1010,h:570},R=11,friction=0.986,roll=13.5;
const pockets=[[95,65],[600,65],[1105,65],[95,635],[600,635],[1105,635]];
const values={red:1,yellow:2,green:3,brown:4,blue:5,pink:6,black:7};
const colors={white:'#f5f2df',red:'#d72d32',yellow:'#f5d33d',green:'#16854c',brown:'#8a522f',blue:'#347bd0',pink:'#ed9ab5',black:'#17191b'};
let balls=[],scores=[0,0],player=0,mode='two',rule='15',difficulty='medium';
let moving=false,drag=null,power=55,guide=true,camera=0,sound=true,aim={x:0,y:0};
let onRed=true,targetColor='red',firstHit=null,potted=[],lastReplay=[],replayTimer=null;
let stats={shots:0,pots:0,fouls:0},message='ลากจากลูกขาวออกไปด้านหลังเพื่อกำหนดแรง แล้วปล่อยเพื่อแทง';
let audioCtx=null,aiTimer=null;
const $=id=>document.getElementById(id);
function say(s){message=s;$('message').textContent=s}
function updateUI(){
 $('score1').textContent=scores[0];$('score2').textContent=scores[1];
 $('turn').textContent='ตา'+(player===0?'ผู้เล่น 1':(mode==='ai'?'AI':'ผู้เล่น 2'));
 $('p2name').textContent=mode==='ai'?'AI':'ผู้เล่น 2';
 $('shots').textContent=stats.shots;$('pots').textContent=stats.pots;$('fouls').textContent=stats.fouls;
}
function rack(){
 balls=[];const x=table.x,y=table.y,w=table.w,h=table.h,cx=x+w*.72,cy=y+h/2;
 balls.push({x:x+w*.25,y:cy,vx:0,vy:0,color:'white',active:true});
 const spots=[['yellow',x+w*.25,y+h*.25],['green',x+w*.25,y+h*.75],['brown',x+w*.25,cy],['blue',x+w*.5,cy],['pink',x+w*.62,cy],['black',x+w*.88,cy]];
 for(const [color,bx,by] of spots)balls.push({x:bx,y:by,vx:0,vy:0,color,active:true});
 const count=rule==='15'?15:rule==='6'?6:0,sp=R*2.08;let n=0;
 for(let row=0;row<5&&n<count;row++)for(let col=0;col<=row&&n<count;col++){
  balls.push({x:cx+row*sp*.88,y:cy+(col-row/2)*sp,vx:0,vy:0,color:'red',active:true});n++;
 }
 scores=[0,0];player=0;onRed=true;targetColor='red';firstHit=null;potted=[];moving=false;stats={shots:0,pots:0,fouls:0};
 say('จัดลูกเรียบร้อย • ผู้เล่น 1 เริ่มแทง');updateUI();draw();
}
function cue(){return balls.find(b=>b.color==='white'&&b.active)}
function speed(b){return Math.hypot(b.vx,b.vy)}
function anyMoving(){return balls.some(b=>b.active&&speed(b)>.8)}
function beep(freq=180,dur=.045,vol=.045){
 if(!sound)return;
 try{audioCtx=audioCtx||new (window.AudioContext||window.webkitAudioContext)();let o=audioCtx.createOscillator(),g=audioCtx.createGain();o.frequency.value=freq;g.gain.value=vol;o.connect(g);g.connect(audioCtx.destination);o.start();g.gain.exponentialRampToValueAtTime(.001,audioCtx.currentTime+dur);o.stop(audioCtx.currentTime+dur)}catch(e){}
}
function collisions(){
 const active=balls.filter(b=>b.active);
 for(let i=0;i<active.length;i++)for(let j=i+1;j<active.length;j++){
  let a=active[i],b=active[j],dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy);
  if(d<.001||d>=R*2)continue;
  let nx=dx/d,ny=dy/d,over=R*2-d;
  a.x-=nx*over*.5;a.y-=ny*over*.5;b.x+=nx*over*.5;b.y+=ny*over*.5;
  let rel=(b.vx-a.vx)*nx+(b.vy-a.vy)*ny;
  if(rel<0){let imp=-(1+.965)*rel/2;a.vx-=imp*nx;a.vy-=imp*ny;b.vx+=imp*nx;b.vy+=imp*ny;
   if(a.color==='white'&&firstHit===null)firstHit=b.color;
   if(b.color==='white'&&firstHit===null)firstHit=a.color;
   beep(210,.025,.025);
  }
 }
}
function physics(dt){
 let step=Math.min(dt,.025);
 for(const b of balls){if(!b.active)continue;
  let s=speed(b);if(s>.01){b.x+=b.vx*step;b.y+=b.vy*step;let ns=Math.max(0,s-roll*step);b.vx*=ns/s;b.vy*=ns/s;}
  if(b.x<table.x+R){b.x=table.x+R;b.vx=Math.abs(b.vx)*.87;beep(100,.025,.02)}
  if(b.x>table.x+table.w-R){b.x=table.x+table.w-R;b.vx=-Math.abs(b.vx)*.87;beep(100,.025,.02)}
  if(b.y<table.y+R){b.y=table.y+R;b.vy=Math.abs(b.vy)*.87;beep(100,.025,.02)}
  if(b.y>table.y+table.h-R){b.y=table.y+table.h-R;b.vy=-Math.abs(b.vy)*.87;beep(100,.025,.02)}
 }
 collisions();
 for(const b of balls){if(!b.active)continue;for(const [px,py] of pockets)if(Math.hypot(b.x-px,b.y-py)<25){
  b.active=false;if(b.color==='white'){}else{potted.push(b.color);stats.pots++}beep(70,.09,.06);break;
 }}
 if(moving&&!anyMoving())finishShot();
}
function legal(c){if(rule==='practice')return true;return onRed?c==='red':c===targetColor}
function finishShot(){
 moving=false;let cb=cue(),foul='',keeps=false;
 if(!cb){foul='ลูกขาวลงหลุม';let white=balls.find(b=>b.color==='white');white.active=true;white.x=table.x+table.w*.25;white.y=table.y+table.h/2;white.vx=white.vy=0}
 if(rule!=='practice'){
  if(firstHit===null)foul='ไม่ได้สัมผัสลูก';else if(!legal(firstHit))foul='แทงโดนลูกผิดสี';
  if(foul){let pen=Math.max(4,values[firstHit]||0,values[targetColor]||0);scores[1-player]+=pen;stats.fouls++;player=1-player;say('ฟาวล์: '+foul+' • คู่แข่งได้ '+pen+' คะแนน')}
  else if(potted.length){
   if(onRed&&potted.includes('red')){let n=potted.filter(c=>c==='red').length;scores[player]+=n;onRed=false;targetColor='yellow';keeps=true;say('ลงลูกแดง '+n+' คะแนน')}
   else if(!onRed){let cols=potted.filter(c=>c!=='red');if(cols.length){scores[player]+=cols.reduce((s,c)=>s+(values[c]||0),0);onRed=true;targetColor='red';keeps=true;say('ลงลูกสี ได้คะแนน');}}
   else {player=1-player;say('ลงลูกผิดสี เปลี่ยนตา')}
  }else{player=1-player;say('ไม่ลงหลุม เปลี่ยนตา')}
 }else{scores[player]+=potted.reduce((s,c)=>s+(values[c]||1),0);say('จบการแทง')}
 lastReplay=shotFrames.slice();shotFrames=[];potted=[];firstHit=null;updateUI();
 if(mode==='ai'&&player===1)setTimeout(aiPlay,800);
}
let shotFrames=[];
function shoot(dx,dy,p){
 const b=cue();if(!b||moving||player===1&&mode==='ai')return;
 let d=Math.hypot(dx,dy);if(d<4)return;
 b.vx=dx/d*(220+p*8.5);b.vy=dy/d*(220+p*8.5);
 moving=true;drag=null;firstHit=null;potted=[];stats.shots++;shotFrames=[];beep(330,.07,.07);updateUI();
}
function aiPlay(){
 if(mode!=='ai'||player!==1||moving)return;
 const c=cue();if(!c)return;
 let targets=balls.filter(b=>b.active&&b.color===(onRed?'red':targetColor));
 if(!targets.length)targets=balls.filter(b=>b.active&&b.color!=='white');
 if(!targets.length)return;
 targets.sort((a,b)=>Math.hypot(a.x-c.x,a.y-c.y)-Math.hypot(b.x-c.x,b.y-c.y));
 const t=targets[0],err=difficulty==='easy'?.18:difficulty==='medium'?.075:.025;
 let dx=t.x-c.x+(Math.random()-.5)*Math.hypot(t.x-c.x,t.y-c.y)*err;
 let dy=t.y-c.y+(Math.random()-.5)*Math.hypot(t.x-c.x,t.y-c.y)*err;
 shoot(dx,dy,difficulty==='easy'?40:difficulty==='medium'?62:82);
}
function rounded(x,y,w,h,r,color){ctx.fillStyle=color;ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()}
function draw(){
 ctx.clearRect(0,0,W,H);
 // wooden frame and felt
 rounded(48,25,1104,650,30,'#3b2114');rounded(60,35,1080,630,25,'#9a6136');
 rounded(80,50,1040,600,15,'#c28b50');rounded(table.x,table.y,table.w,table.h,8,'#126b46');
 ctx.strokeStyle='#3a9a6a';ctx.lineWidth=5;ctx.strokeRect(table.x+2,table.y+2,table.w-4,table.h-4);
 // baulk line and D
 ctx.strokeStyle='#c6d9c7';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(table.x+table.w*.25,table.y+4);ctx.lineTo(table.x+table.w*.25,table.y+table.h-4);ctx.stroke();
 ctx.beginPath();ctx.arc(table.x+table.w*.25,table.y+table.h/2,table.h*.12,-Math.PI/2,Math.PI/2);ctx.stroke();
 for(const [x,y] of pockets){ctx.fillStyle='#160e0a';ctx.beginPath();ctx.arc(x,y,28,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#50331f';ctx.lineWidth=3;ctx.stroke()}
 for(const b of balls)if(b.active){
  ctx.shadowColor='#0009';ctx.shadowBlur=7;ctx.shadowOffsetY=3;
  let grad=ctx.createRadialGradient(b.x-4,b.y-5,1,b.x,b.y,R+2);grad.addColorStop(0,'#fff');grad.addColorStop(.22,colors[b.color]);grad.addColorStop(1,'#151515');
  ctx.fillStyle=grad;ctx.beginPath();ctx.arc(b.x,b.y,R,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;ctx.shadowOffsetY=0;
  ctx.strokeStyle='#ffffff55';ctx.lineWidth=1;ctx.stroke();
 }
 const c=cue();
 if(c&&!moving&&!(mode==='ai'&&player===1)){
  let target=aim.x||c.x+180,ty=aim.y||c.y,dx=target-c.x,dy=ty-c.y,d=Math.hypot(dx,dy)||1,nx=dx/d,ny=dy/d;
  if(guide){ctx.save();ctx.setLineDash([9,8]);ctx.strokeStyle='#fff9';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(c.x,c.y);ctx.lineTo(c.x+nx*680,c.y+ny*680);ctx.stroke();ctx.restore()}
  ctx.strokeStyle='#d5a56b';ctx.lineWidth=8;ctx.beginPath();ctx.moveTo(c.x-nx*145,c.y-ny*145);ctx.lineTo(c.x-nx*22,c.y-ny*22);ctx.stroke();
  ctx.strokeStyle='#f0d2a0';ctx.lineWidth=2;ctx.stroke();
 }
 if(camera){ctx.fillStyle='#ffffff99';ctx.font='16px sans-serif';ctx.fillText('มุมมองโต๊ะ: จำลองเฉียง',90,690)}
 if(moving){shotFrames.push(balls.map(b=>({x:b.x,y:b.y,active:b.active,color:b.color})));if(shotFrames.length>500)shotFrames.shift()}
}
function pointer(e){const r=canvas.getBoundingClientRect();return{x:(e.clientX-r.left)*W/r.width,y:(e.clientY-r.top)*H/r.height}}
canvas.addEventListener('pointerdown',e=>{
 if(moving||mode==='ai'&&player===1)return;const p=pointer(e),c=cue();if(!c)return;
 drag={start:p,last:p};aim=p;canvas.setPointerCapture(e.pointerId);e.preventDefault();
});
canvas.addEventListener('pointermove',e=>{
 const p=pointer(e);aim=p;if(drag)drag.last=p;
});
canvas.addEventListener('pointerup',e=>{
 if(!drag)return;const p=pointer(e),c=cue();if(c){let dx=c.x-p.x,dy=c.y-p.y;let powerNow=Math.max(10,Math.min(100,Math.hypot(dx,dy)/3));shoot(dx,dy,powerNow)}
 drag=null;
});
$('power').addEventListener('input',e=>{$('powerval').textContent=e.target.value+'%';power=+e.target.value});
$('guide').onchange=e=>guide=e.target.checked;
$('mode').onchange=e=>{mode=e.target.value;updateUI();say(mode==='ai'?'เล่นกับ AI':'เล่น 2 คน')};
$('rule').onchange=e=>{rule=e.target.value;rack()};
$('difficulty').onchange=e=>difficulty=e.target.value;
$('newgame').onclick=()=>{mode=$('mode').value;rule=$('rule').value;rack()};
$('rack').onclick=rack;
$('camera').onclick=()=>{camera=1-camera;draw()};
$('sound').onclick=()=>{sound=!sound;$('sound').textContent='เสียง: '+(sound?'เปิด':'ปิด')};
$('save').onclick=()=>{localStorage.setItem('nexora-save',JSON.stringify({balls,scores,player,mode,rule,onRed,targetColor,stats}));say('บันทึกเกมในเบราว์เซอร์แล้ว')};
$('load').onclick=()=>{try{let d=JSON.parse(localStorage.getItem('nexora-save'));Object.assign({},{ });balls=d.balls;scores=d.scores;player=d.player;mode=d.mode;rule=d.rule;onRed=d.onRed;targetColor=d.targetColor;stats=d.stats;$('mode').value=mode;$('rule').value=rule;moving=false;updateUI();say('โหลดเกมสำเร็จ')}catch(e){say('ไม่พบข้อมูลบันทึก')}};
$('resetstats').onclick=()=>{stats={shots:0,pots:0,fouls:0};updateUI();say('ล้างสถิติแล้ว')};
$('replay').onclick=()=>{
 if(!lastReplay.length){say('ยังไม่มีรีเพลย์ • แทงอย่างน้อยหนึ่งครั้งก่อน');return}
 let i=0;clearInterval(replayTimer);replayTimer=setInterval(()=>{if(i>=lastReplay.length){clearInterval(replayTimer);return}
 const frame=lastReplay[i++];ctx.clearRect(0,0,W,H);drawTableOnly();
 for(const b of frame)if(b.active){ctx.fillStyle=colors[b.color];ctx.beginPath();ctx.arc(b.x,b.y,R,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#222';ctx.stroke()}
 },100);say('กำลังเล่นรีเพลย์การแทงล่าสุด');
};
function drawTableOnly(){
 ctx.clearRect(0,0,W,H);rounded(48,25,1104,650,30,'#3b2114');rounded(60,35,1080,630,25,'#9a6136');rounded(80,50,1040,600,15,'#c28b50');rounded(table.x,table.y,table.w,table.h,8,'#126b46');
 for(const [x,y] of pockets){ctx.fillStyle='#100';ctx.beginPath();ctx.arc(x,y,28,0,7);ctx.fill()}
}
let last=performance.now();
function loop(now){let dt=(now-last)/1000;last=now;if(moving)physics(dt);draw();requestAnimationFrame(loop)}
rack();requestAnimationFrame(loop);
})();
</script>
</body></html>"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            body = json.dumps({"name": "NEXORA", "status": "running", "port": PORT}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404, "Not found")

    def log_message(self, fmt, *args):
        print("[NEXORA]", fmt % args)

def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("=" * 48)
    print(" NEXORA SNOOKER - browser edition")
    print(f" Open on this device: http://127.0.0.1:{PORT}")
    print(f" LAN access: http://YOUR-PHONE-IP:{PORT}")
    print(" No Pygame / Flask / extra packages required.")
    print(" Press CTRL+C to stop.")
    print("=" * 48)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nNEXORA stopped.")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
