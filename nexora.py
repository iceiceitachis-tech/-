#!/usr/bin/env python3
import json, secrets, string, threading, time, math, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT=int(os.environ.get('PORT','5000')); ROOMS={}; LOCK=threading.RLock()
X,Y,W,H=95,65,1010,570; R=11
POCKETS=[(95,65),(600,65),(1105,65),(95,635),(600,635),(1105,635)]
VAL={'red':1,'yellow':2,'green':3,'brown':4,'blue':5,'pink':6,'black':7}

def new_game(rule):
    balls=[dict(x=X+W*.25,y=Y+H/2,vx=0,vy=0,c='white',a=True)]
    for c,px,py in [('yellow',.25,.25),('green',.25,.75),('brown',.25,.5),('blue',.5,.5),('pink',.62,.5),('black',.88,.5)]:
        balls.append(dict(x=X+W*px,y=Y+H*py,vx=0,vy=0,c=c,a=True))
    n=15 if rule=='15' else 6 if rule=='6' else 0; k=0
    for row in range(5):
        for col in range(row+1):
            if k>=n: break
            balls.append(dict(x=X+W*.72+row*22,y=Y+H/2+(col-row/2)*23,vx=0,vy=0,c='red',a=True)); k+=1
    now=time.time()
    return dict(balls=balls,scores=[0,0],turn=0,rule=rule,on_red=True,target='red',
                message='เริ่มเกม',deadline=now+30,last_shot=None,
                stats=[dict(shots=0,pots=0,fouls=0),dict(shots=0,pots=0,fouls=0)])

def is_moving(s): return any(b['a'] and math.hypot(b['vx'],b['vy'])>.65 for b in s['balls'])

def physics(room,dt):
    s=room['state']; balls=s['balls']; first=None; pots=[]
    for b in balls:
        if not b['a']: continue
        speed=math.hypot(b['vx'],b['vy'])
        if speed>.01:
            b['x']+=b['vx']*dt; b['y']+=b['vy']*dt
            ns=max(0,speed-13*dt); b['vx']*=ns/speed; b['vy']*=ns/speed
        if b['x']<X+R: b['x']=X+R; b['vx']=abs(b['vx'])*.87
        if b['x']>X+W-R: b['x']=X+W-R; b['vx']=-abs(b['vx'])*.87
        if b['y']<Y+R: b['y']=Y+R; b['vy']=abs(b['vy'])*.87
        if b['y']>Y+H-R: b['y']=Y+H-R; b['vy']=-abs(b['vy'])*.87
    active=[b for b in balls if b['a']]
    for i,a in enumerate(active):
        for b in active[i+1:]:
            dx=b['x']-a['x']; dy=b['y']-a['y']; d=math.hypot(dx,dy)
            if d<.01 or d>=2*R: continue
            nx,ny=dx/d,dy/d; overlap=2*R-d
            a['x']-=nx*overlap/2; a['y']-=ny*overlap/2; b['x']+=nx*overlap/2; b['y']+=ny*overlap/2
            rel=(b['vx']-a['vx'])*nx+(b['vy']-a['vy'])*ny
            if rel<0:
                impulse=-1.94*rel/2
                a['vx']-=impulse*nx; a['vy']-=impulse*ny; b['vx']+=impulse*nx; b['vy']+=impulse*ny
                if a['c']=='white' and first is None: first=b['c']
                if b['c']=='white' and first is None: first=a['c']
    for b in balls:
        if not b['a']: continue
        for hx,hy in POCKETS:
            if math.hypot(b['x']-hx,b['y']-hy)<25:
                b['a']=False
                if b['c']!='white': pots.append(b['c'])
                break
    if first is not None and room['first'] is None: room['first']=first
    room['pots'].extend(pots)
    if not is_moving(s): settle(room)

def settle(room):
    s=room['state']; first=room['first']; pots=room['pots']; player=s['turn']; foul=None
    white=next(b for b in s['balls'] if b['c']=='white')
    if not white['a']:
        foul='ลูกขาวลงหลุม'; white.update(a=True,x=X+W*.25,y=Y+H/2,vx=0,vy=0)
    if s['rule']!='practice':
        if first is None: foul='ไม่ได้สัมผัสลูก'
        elif (s['on_red'] and first!='red') or (not s['on_red'] and first!=s['target']): foul='แทงผิดสี'
        if foul:
            penalty=max(4,VAL.get(first,0),VAL.get(s['target'],0))
            s['scores'][1-player]+=penalty; s['stats'][player]['fouls']+=1
            s['message']='ฟาวล์: '+foul+' (อีกฝ่ายได้ '+str(penalty)+' แต้ม)'; s['turn']=1-player
        elif pots and s['on_red'] and 'red' in pots:
            pts=pots.count('red'); s['scores'][player]+=pts; s['stats'][player]['pots']+=pts
            s['on_red']=False; s['target']='yellow'; s['message']='ลงลูกแดง +'+str(pts)
        elif pots and not s['on_red']:
            color=next((c for c in pots if c!='red'),None)
            if color:
                pts=VAL[color]; s['scores'][player]+=pts; s['stats'][player]['pots']+=1
                s['on_red']=True; s['target']='red'; s['message']='ลงลูกสี '+color+' +'+str(pts)
            else: s['message']='แทงต่อ'
        elif pots: s['message']='ลงลูก'
        else: s['message']='ไม่ลงลูก เปลี่ยนตา'; s['turn']=1-player
    else:
        pts=sum(VAL.get(c,1) for c in pots); s['scores'][player]+=pts
        s['stats'][player]['pots']+=len(pots); s['message']='ฝึกซ้อม: ลง '+str(len(pots))+' ลูก'
    s['last_shot']={'first':first,'potted':pots[:],'foul':foul}
    s['deadline']=time.time()+30; room['first']=None; room['pots']=[]

def worker():
    prev=time.time()
    while True:
        now=time.time(); dt=min(now-prev,.025); prev=now
        with LOCK:
            for room in ROOMS.values():
                if room['status']!='playing':
                    continue
                if is_moving(room['state']):
                    physics(room,dt); room['version']+=1
                elif room.get('ai') and room['state']['turn']==1 and now-room.get('ai_last',0)>1.2:
                    # Simple server-side opponent: choose a legal target and strike toward it.
                    st=room['state']; white=next((b for b in st['balls'] if b['c']=='white' and b['a']),None)
                    targets=[b for b in st['balls'] if b['a'] and b['c']!='white' and
                             (st['rule']=='practice' or (st['on_red'] and b['c']=='red') or
                              (not st['on_red'] and b['c']==st['target']))]
                    if white and targets:
                        target=min(targets,key=lambda b:math.hypot(b['x']-white['x'],b['y']-white['y']))
                        dx=target['x']-white['x']; dy=target['y']-white['y']; length=math.hypot(dx,dy) or 1
                        white['vx']=dx/length*560; white['vy']=dy/length*560
                        room['first']=None; room['pots']=[]; room['ai_last']=now
                        st['stats'][1]['shots']+=1; st['message']='AI กำลังเล็งและแทง...'; room['version']+=1
                    else:
                        st['turn']=0; st['message']='AI ไม่มีลูกให้แทง'; st['deadline']=now+30; room['version']+=1
        time.sleep(.012)
threading.Thread(target=worker,daemon=True).start()

PAGE = r'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><title>NEXORA SNOOKER</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101814;color:#f4f1e8;font-family:system-ui}header{padding:12px 18px;display:flex;justify-content:space-between}.logo{font-size:29px;font-weight:950;letter-spacing:4px;color:#e4bf70}.muted{color:#b9c6bd;font-size:13px}.panel{background:#1d2b24;border:1px solid #506958;border-radius:16px;padding:18px;margin:12px 0}main{max-width:900px;margin:auto;padding:12px}h1{font-size:23px}h2{font-size:17px;color:#e4bf70}label{display:block;font-size:13px;margin:9px 0 5px}input,select,button{font:inherit;color:white;background:#293a31;border:1px solid #536b5d;border-radius:10px;padding:11px;width:100%}button{cursor:pointer;font-weight:bold;margin-top:8px}.primary{background:#92702f}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.cuegrid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.cue{padding:10px;text-align:center;border:1px solid #536b5d;border-radius:12px;cursor:pointer;font-size:12px}.cue.sel{outline:2px solid #e4bf70}.stick{height:8px;border-radius:9px;margin:13px 0;background:linear-gradient(90deg,#704329,#e4c18b)}.hidden{display:none!important}#code{font-size:35px;letter-spacing:8px;text-align:center;color:#e4bf70;font-weight:900;padding:12px}#game{position:fixed;inset:0;background:#09120d;display:flex;flex-direction:column;padding:5px}#top{display:flex;justify-content:space-between;gap:8px;font-size:13px;flex-wrap:wrap}.board{flex:1;min-height:0;display:flex;align-items:center;justify-content:center}canvas{width:min(100%,calc((100dvh - 110px)*1.72));height:auto;aspect-ratio:1.72;touch-action:none}#controls{display:flex;gap:8px;justify-content:center;align-items:center;flex-wrap:wrap;font-size:12px}#controls input[type=range]{width:110px;padding:2px}#controls button{width:auto;padding:6px 12px;margin:0}.timer{color:#f4d17a;font-weight:900}@media(max-width:600px){.grid{grid-template-columns:1fr}}@media(orientation:landscape) and (max-height:520px){canvas{width:min(96vw,calc((100dvh - 70px)*1.72))}#top{font-size:11px}}
</style></head><body><header><div><div class="logo">NEXORA</div><div class="muted">SNOOKER ONLINE</div></div><span id="conn" class="muted">ยังไม่เชื่อมต่อ</span></header>
<main id="lobby"><section class="panel" id="setup"><h1>ตั้งค่าอุปกรณ์ก่อนเล่น</h1><p class="muted">เลือกไม้คิว น้ำหนัก และกติกา</p><label>ไม้คิว</label><div class="cuegrid"><div class="cue sel" data-cue="classic"><div class="stick"></div>CLASSIC<br>ไม้เมเปิล</div><div class="cue" data-cue="pro"><div class="stick" style="background:linear-gradient(90deg,#452719,#d7a967)"></div>PRO<br>พรีเมียม</div><div class="cue" data-cue="carbon"><div class="stick" style="background:linear-gradient(90deg,#202b30,#aeb8ba)"></div>CARBON<br>คาร์บอน</div></div>
<div class="grid"><div><label>น้ำหนักไม้</label><select id="weight"><option>18 oz</option><option selected>19 oz</option><option>20 oz</option><option>21 oz</option></select></div><div><label>แรงแทง</label><select id="force"><option value="35">นุ่มนวล</option><option selected value="60">ปานกลาง</option><option value="85">แรง</option></select></div><div><label>ชื่อผู้เล่น</label><input id="name" value="Player" maxlength="18"></div><div><label>กติกา</label><select id="rule"><option value="15">15 ลูกแดง</option><option value="6">6 ลูกแดง</option><option value="practice">ฝึกซ้อม</option></select></div></div><button class="primary" id="confirm">ตกลง</button></section>
<section class="panel hidden" id="menu"><h1>เล่นออนไลน์</h1><p class="muted">เล่นข้ามเครือข่ายได้ทั้ง Wi-Fi, 4G และ 5G</p><div class="grid"><div class="panel"><h2>สร้างห้อง</h2><button class="primary" id="create">สร้างห้อง 2 คน</button></div><div class="panel"><h2>เข้าร่วมห้อง</h2><label>รหัสห้อง</label><input id="joincode" maxlength="6" placeholder="รหัส 6 ตัว"><button id="join">เข้าร่วม</button></div></div></section>
<section class="panel hidden" id="waiting"><h1 id="waittitle">ห้อง</h1><div id="code">------</div><button id="copy">คัดลอกรหัส</button><p id="waitmsg" class="muted">ส่งรหัสให้เพื่อน</p><button class="primary" id="start">เริ่มเล่นกับเพื่อน</button><button id="playai">เล่นกับ AI ทันที</button></section></main>
<section id="game" class="hidden"><div id="top"><b style="color:#e4bf70">NEXORA</b><span id="score">0 — 0</span><span id="turn">ตาผู้เล่น 1</span><span>เวลา <b id="timer" class="timer">30</b>s</span></div><div class="board"><canvas id="table" width="1200" height="700"></canvas></div><div id="controls">แรง <input id="power" type="range" min="10" max="100" value="60"><label style="margin:0"><input id="guide" type="checkbox" checked style="width:auto"> เส้นเล็ง</label><button id="sound">เสียงเปิด</button><button id="exit">ออก</button></div><div id="status" class="muted" style="text-align:center"></div></section>
<script>
(()=>{const $=id=>document.getElementById(id);let cfg={},cue='classic',room='',slot=0,ver=0,poll=null,playing=false,balls=[],turn=0,deadline=0,drag=false,aim=null,ctxAudio=null,sound=true,lastShotKey='',rule='15';
const C={white:'#f7f3df',red:'#d82e35',yellow:'#f4d23e',green:'#16844c',brown:'#89502d',blue:'#347bd0',pink:'#ed9ab5',black:'#17191b'},T={x:95,y:65,w:1010,h:570},R=11,H=[[95,65],[600,65],[1105,65],[95,635],[600,635],[1105,635]];
function beep(f,d,type='sine',v=.07,slide=0){if(!sound)return;try{ctxAudio=ctxAudio||new(window.AudioContext||window.webkitAudioContext)();ctxAudio.resume();let o=ctxAudio.createOscillator(),g=ctxAudio.createGain(),n=ctxAudio.currentTime;o.type=type;o.frequency.setValueAtTime(f,n);if(slide)o.frequency.exponentialRampToValueAtTime(Math.max(20,f+slide),n+d);g.gain.setValueAtTime(v,n);g.gain.exponentialRampToValueAtTime(.001,n+d);o.connect(g);g.connect(ctxAudio.destination);o.start();o.stop(n+d)}catch(e){}}
function soundHit(){beep(170,.06,'triangle',.09,-80);beep(600,.03,'sine',.03,-250)}function pocket(){beep(430,.12,'sine',.08,-300);beep(120,.2,'triangle',.06,-60)}
document.querySelectorAll('.cue').forEach(el=>el.onclick=()=>{document.querySelectorAll('.cue').forEach(x=>x.classList.remove('sel'));el.classList.add('sel');cue=el.dataset.cue});
$('confirm').onclick=()=>{cfg={name:$('name').value||'Player',rule:$('rule').value,force:+$('force').value,cue};$('setup').classList.add('hidden');$('menu').classList.remove('hidden')};
async function api(path,data){let r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{}),j=await r.json();if(!r.ok)throw Error(j.error||'ผิดพลาด');return j}
$('create').onclick=async()=>{try{let d=await api('/api/create',{name:cfg.name,rule:cfg.rule});slot=0;showRoom(d.code,true)}catch(e){alert(e.message)}};
$('join').onclick=async()=>{try{let d=await api('/api/join',{name:cfg.name,code:$('joincode').value.trim().toUpperCase()});slot=d.slot;showRoom(d.code,false)}catch(e){alert(e.message)}};
function showRoom(c,owner){room=c;$('menu').classList.add('hidden');$('waiting').classList.remove('hidden');$('code').textContent=c;$('waittitle').textContent=owner?'สร้างห้องแล้ว':'เข้าห้องแล้ว';$('start').classList.toggle('hidden',!owner);$('playai').classList.toggle('hidden',!owner);watch()}
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(room);$('waitmsg').textContent='คัดลอกรหัสแล้ว'}catch(e){$('waitmsg').textContent='รหัสห้อง: '+room}};
$('start').onclick=async()=>{try{await api('/api/start',{code:room,slot})}catch(e){alert(e.message)}};
$('playai').onclick=async()=>{try{await api('/api/ai-start',{code:room,slot})}catch(e){alert(e.message)}};
async function watch(){if(poll)clearTimeout(poll);let busy=false;const tick=async()=>{if(busy)return;busy=true;try{let d=await api('/api/room?code='+encodeURIComponent(room));$('conn').textContent='ออนไลน์ '+d.players.length+'/2';$('waitmsg').textContent='ผู้เล่น: '+d.players.map(p=>p.name).join(' / ');$('start').disabled=d.players.length<2;if(d.status==='playing'&&!playing){playing=true;$('waiting').classList.add('hidden');$('game').classList.remove('hidden');try{if(screen.orientation&&screen.orientation.lock)await screen.orientation.lock('landscape')}catch(e){}apply(d.state);ver=d.version;requestAnimationFrame(frame)}else if(playing&&d.version!==ver){apply(d.state);ver=d.version}}catch(e){$('conn').textContent='กำลังเชื่อมต่อใหม่'}finally{busy=false;if(room)poll=setTimeout(tick,55)}};tick()}
function apply(s){if(!s)return;balls=s.balls.map(b=>({...b}));turn=s.turn;deadline=s.deadline;rule=s.rule;$('score').textContent=s.scores.join(' — ');$('turn').textContent='ตาผู้เล่น '+(turn+1);$('status').textContent=s.message||'';let key=JSON.stringify(s.last_shot);if(key!==lastShotKey&&s.last_shot){lastShotKey=key;if(s.last_shot.potted?.length)pocket()}}
function cueBall(){return balls.find(b=>b.c==='white'&&b.a)}
$('table').onpointerdown=e=>{if(turn!==slot||balls.some(b=>b.a&&Math.hypot(b.vx,b.vy)>.65))return;beep(500,.02);drag=true;aim=point(e);$('table').setPointerCapture(e.pointerId)};
function point(e){let r=$('table').getBoundingClientRect();return{x:(e.clientX-r.left)*1200/r.width,y:(e.clientY-r.top)*700/r.height}}
$('table').onpointermove=e=>{if(drag)aim=point(e)};
$('table').onpointerup=async e=>{if(!drag)return;drag=false;let p=point(e),b=cueBall();if(!b)return;let dx=b.x-p.x,dy=b.y-p.y;if(Math.hypot(dx,dy)<5)return;try{await api('/api/shot',{code:room,slot,dx,dy,power:+$('power').value});soundHit()}catch(err){$('status').textContent=err.message}};
$('sound').onclick=()=>{sound=!sound;$('sound').textContent='เสียง'+(sound?'เปิด':'ปิด');if(sound)beep(700,.08)};
function draw(){let c=$('table'),g=c.getContext('2d');g.clearRect(0,0,1200,700);g.fillStyle='#3c2418';g.beginPath();if(g.roundRect)g.roundRect(45,23,1110,654,28);else g.rect(45,23,1110,654);g.fill();g.fillStyle='#a66c3d';g.beginPath();if(g.roundRect)g.roundRect(60,36,1080,628,20);else g.rect(60,36,1080,628);g.fill();g.fillStyle='#116b45';g.beginPath();g.roundRect(T.x,T.y,T.w,T.h,9);g.fill();g.strokeStyle='#65a47c';g.lineWidth=5;g.strokeRect(T.x,T.y,T.w,T.h);g.strokeStyle='#d2e2d4';g.lineWidth=2;g.beginPath();g.moveTo(T.x+T.w*.25,T.y);g.lineTo(T.x+T.w*.25,T.y+T.h);g.stroke();g.beginPath();g.arc(T.x+T.w*.25,T.y+T.h/2,T.h*.12,-Math.PI/2,Math.PI/2);g.stroke();H.forEach(([x,y])=>{g.fillStyle='#070907';g.beginPath();g.arc(x,y,27,0,7);g.fill()});balls.forEach(b=>{if(!b.a)return;g.shadowColor='#0009';g.shadowBlur=5;g.fillStyle=C[b.c];g.beginPath();g.arc(b.x,b.y,R,0,7);g.fill();g.shadowBlur=0;g.fillStyle='#fff8';g.beginPath();g.arc(b.x-4,b.y-4,3,0,7);g.fill()});let b=cueBall();if(b&&turn===slot&&!balls.some(x=>x.a&&Math.hypot(x.vx,x.vy)>.65)){let p=aim||{x:b.x+130,y:b.y},dx=b.x-p.x,dy=b.y-p.y,d=Math.hypot(dx,dy)||1,nx=dx/d,ny=dy/d;if($('guide').checked){g.setLineDash([8,8]);g.strokeStyle='#fffa';g.beginPath();g.moveTo(b.x,b.y);g.lineTo(b.x+nx*600,b.y+ny*600);g.stroke();g.setLineDash([])}g.strokeStyle=cfg.cue==='carbon'?'#9daeb2':cfg.cue==='pro'?'#70432b':'#c3925b';g.lineWidth=8;g.lineCap='round';g.beginPath();g.moveTo(b.x-nx*145,b.y-ny*145);g.lineTo(b.x-nx*23,b.y-ny*23);g.stroke()}}
let prev=performance.now();function frame(now){prev=now;draw();if(playing){$('timer').textContent=Math.max(0,Math.ceil(deadline-(Date.now()/1000)));requestAnimationFrame(frame)}}
$('exit').onclick=()=>{clearTimeout(poll);poll=null;room='';playing=false;$('game').classList.add('hidden');$('menu').classList.remove('hidden');try{screen.orientation.unlock()}catch(e){}};
})();
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,status=200):
        raw=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(raw)
    def data(self):
        length=int(self.headers.get('Content-Length','0'))
        if length<0 or length>16384: raise ValueError('ข้อมูลคำขอมีขนาดไม่ถูกต้อง')
        raw=self.rfile.read(length) if length else b'{}'
        obj=json.loads(raw or b'{}')
        if not isinstance(obj,dict): raise ValueError('รูปแบบข้อมูลไม่ถูกต้อง')
        return obj
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=='/':
            b=PAGE.encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
        if u.path=='/health': return self.reply({'ok':True,'app':'NEXORA'})
        if u.path=='/api/room':
            code=parse_qs(u.query).get('code',[''])[0].upper()
            with LOCK:
                r=ROOMS.get(code)
                if not r:return self.reply({'error':'ไม่พบห้อง'},404)
                return self.reply({'status':r['status'],'players':r['players'],'version':r['version'],'state':r['state']})
        self.reply({'error':'not found'},404)
    def do_POST(self):
        try:
            d=self.data(); p=urlparse(self.path).path
            with LOCK:
                if p=='/api/create':
                    code=''.join(secrets.choice(string.ascii_uppercase+string.digits) for _ in range(6))
                    ROOMS[code]={'status':'waiting','players':[{'name':str(d.get('name','Player'))[:18]}],'version':1,'state':new_game(d.get('rule','15')),'first':None,'pots':[]}
                    return self.reply({'code':code,'slot':0})
                if p=='/api/ai-start':
                    r=ROOMS.get(str(d.get('code','')).upper())
                    if not r or d.get('slot')!=0:return self.reply({'error':'เจ้าของห้องเท่านั้นที่เลือกเล่นกับ AI ได้'},403)
                    if r['status']!='waiting':return self.reply({'error':'เกมเริ่มไปแล้ว'},409)
                    r['players'].append({'name':'NEXORA AI'})
                    r['ai']=True; r['status']='playing'; r['version']+=1
                    r['state']['message']='เริ่มเกมกับ NEXORA AI'; return self.reply({'ok':True})
                if p=='/api/join':
                    code=str(d.get('code','')).upper(); r=ROOMS.get(code)
                    if not r:return self.reply({'error':'ไม่พบห้อง'},404)
                    if r['status']!='waiting' or len(r['players'])>=2:return self.reply({'error':'ห้องเต็มหรือเริ่มแล้ว'},409)
                    r['players'].append({'name':str(d.get('name','Guest'))[:18]}); r['version']+=1
                    return self.reply({'code':code,'slot':1})
                if p=='/api/start':
                    r=ROOMS.get(str(d.get('code','')).upper())
                    if not r or d.get('slot')!=0 or len(r['players'])<2:return self.reply({'error':'ต้องมีผู้เล่นครบสองคน และเจ้าของห้องเริ่มเกม'},409)
                    r['status']='playing'; r['version']+=1; return self.reply({'ok':True})
                if p=='/api/shot':
                    r=ROOMS.get(str(d.get('code','')).upper())
                    if not r:return self.reply({'error':'ไม่พบห้อง'},404)
                    s=r['state']; slot=d.get('slot')
                    if r['status']!='playing' or slot!=s['turn'] or is_moving(s):return self.reply({'error':'ยังไม่ใช่ตาของคุณ หรือมีลูกกำลังเคลื่อนที่'},409)
                    dx=float(d.get('dx',0)); dy=float(d.get('dy',0)); power=max(10,min(100,float(d.get('power',50)))); length=math.hypot(dx,dy)
                    if length<.001:return self.reply({'error':'ทิศแทงไม่ถูกต้อง'},400)
                    white=next(b for b in s['balls'] if b['c']=='white' and b['a'])
                    white['vx']=dx/length*(220+power*8); white['vy']=dy/length*(220+power*8)
                    r['first']=None; r['pots']=[]; s['stats'][slot]['shots']+=1; s['message']='กำลังแทง...'; r['version']+=1
                    return self.reply({'ok':True})
            self.reply({'error':'not found'},404)
        except Exception as e:self.reply({'error':str(e)},400)
    def log_message(self,*args): pass

if __name__=='__main__':
    print('NEXORA SNOOKER online server: port',PORT)
    class StableHTTPServer(ThreadingHTTPServer):
        daemon_threads=True
        allow_reuse_address=True
    StableHTTPServer(('0.0.0.0',PORT),Handler).serve_forever()
