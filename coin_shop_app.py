# -*- coding: utf-8 -*-
# =====================================================================
#  เว็บขายเหรียญ / ราคารับซื้อเหรียญ   (Python Flask, พอร์ต 5000)
#  วิธีใช้:
#    1) pip install flask
#    2) บันทึกไฟล์นี้เป็น app.py  แล้วรัน:  python app.py
#    3) เปิด http://localhost:5000
# =====================================================================

# ---------- แก้ชื่อผู้ดูแล / รหัสผ่าน ตรงนี้ ----------
ADMIN_USER = "สมไอซ์เหรียญเก่า"
ADMIN_PASS = "1842111482สมไอซ์"
SECRET_KEY = "สมไอซ์หล่อที่สุดในโลก"
PORT = 5000
# -----------------------------------------------------

import os, re, json, uuid, hmac
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, send_from_directory, jsonify, abort)
from jinja2 import DictLoader
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE, "data.json")
UPLOAD_DIR = os.path.join(BASE, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

# ---------------------------------------------------------------
#  ข้อมูล
# ---------------------------------------------------------------
DEFAULT_SETTINGS = {
    "site_name": "ร้านเหรียญโบราณ",
    "logo": "",
    "line_url": "",
    "theme": "gold",
    "hero_title": "ยินดีต้อนรับ",
    "hero_sub": "เลือกบริการที่คุณสนใจ",
    "sell_label": "ขายเหรียญ",
    "buy_label": "ราคารับซื้อเหรียญ",
}

SECTIONS = {
    "sell": {"title": "ขายเหรียญ", "btn": "ติดต่อซื้อ", "price": "ราคา",
             "icon": "🪙", "key": "sell_label"},
    "buy": {"title": "ราคารับซื้อเหรียญ", "btn": "ติดต่อประเมินราคา",
            "price": "ราคาประเมิน", "icon": "💰", "key": "buy_label"},
}

TYPES = [("banknote", "ธนบัตร"), ("coin", "เหรียญ"), ("satang", "เหรียญสตางค์")]
DENOMS = {
    "satang": ["1 สตางค์", "2 สตางค์", "5 สตางค์", "10 สตางค์", "25 สตางค์", "50 สตางค์"],
    "coin": [f"{n} บาท" for n in (1, 2, 5, 10, 20, 50, 100, 150, 200, 300, 600, 800, 900)],
    "banknote": ["50 สตางค์"] + [f"{n} บาท" for n in (1, 5, 10, 20, 50, 100, 500, 1000)],
}

THEMES = {
    "green":  {"name": "เขียว",      "vars": dict(bg="#f1faf4", card="#ffffff", text="#12331f", muted="#5b7a67", p1="#1faa59", p2="#0f7a3e", bd="#d5ecdc", onp="#ffffff")},
    "orange": {"name": "ส้ม",        "vars": dict(bg="#fff6ee", card="#ffffff", text="#3a1f08", muted="#8a6a50", p1="#ff8a1f", p2="#e5600a", bd="#f6dfc8", onp="#ffffff")},
    "white":  {"name": "ขาว",        "vars": dict(bg="#f7f8fa", card="#ffffff", text="#1d2230", muted="#6b7285", p1="#3b4a6b", p2="#1d2a44", bd="#e3e6ee", onp="#ffffff")},
    "black":  {"name": "ดำ-ทอง",     "vars": dict(bg="#0d0d10", card="#1a1a20", text="#f2f2f4", muted="#9a9aa6", p1="#f5c542", p2="#d9a514", bd="#2a2a33", onp="#111111")},
    "grayor": {"name": "เทา-ส้ม",    "vars": dict(bg="#26282c", card="#33363b", text="#f0f0f0", muted="#a9acb2", p1="#ff8c32", p2="#e0701a", bd="#45484e", onp="#ffffff")},
    "blue":   {"name": "น้ำเงิน",    "vars": dict(bg="#eef5ff", card="#ffffff", text="#0f2340", muted="#587094", p1="#2f7df6", p2="#1b55c4", bd="#d6e4fa", onp="#ffffff")},
    "purple": {"name": "ม่วง",       "vars": dict(bg="#f5f0ff", card="#ffffff", text="#26103f", muted="#77609a", p1="#8b5cf6", p2="#6a3bd6", bd="#e4daf8", onp="#ffffff")},
    "pink":   {"name": "ชมพู",       "vars": dict(bg="#fff0f6", card="#ffffff", text="#40142a", muted="#9a5f7b", p1="#ec4899", p2="#c42a79", bd="#f8d9e8", onp="#ffffff")},
    "gold":   {"name": "ทองหรู",     "vars": dict(bg="#fdf8ea", card="#fffdf6", text="#3a2c08", muted="#8c7a4a", p1="#d4a017", p2="#a67c00", bd="#efe2b8", onp="#ffffff")},
    "red":    {"name": "แดง",        "vars": dict(bg="#fff1f1", card="#ffffff", text="#3d1010", muted="#9a6060", p1="#e5383b", p2="#b01e22", bd="#f6d5d5", onp="#ffffff")},
}


def db():
    d = {"settings": {}, "sell": [], "buy": [], "videos": []}
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                d.update(json.load(f))
        except Exception:
            pass
    s = dict(DEFAULT_SETTINGS)
    s.update(d.get("settings", {}))
    d["settings"] = s
    for sec in ("sell", "buy"):
        for it in d.get(sec, []):
            if not it.get("denom") and (it.get("price") or "").strip() in DENOMS.get(it.get("type"), []):
                it["denom"] = it["price"].strip()
                it["price"] = ""
    return d


def save(d):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)


def save_image(file):
    if not file or not file.filename:
        return None
    ext = os.path.splitext(secure_filename(file.filename))[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        return None
    name = uuid.uuid4().hex + ext
    file.save(os.path.join(UPLOAD_DIR, name))
    return name


def tiktok_id(url):
    m = re.search(r"/video/(\d+)", url or "")
    return m.group(1) if m else ""


def admin_required(fn):
    @wraps(fn)
    def w(*a, **k):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return fn(*a, **k)
    return w


@app.context_processor
def inject():
    d = db()
    S = d["settings"]
    t = THEMES.get(S["theme"], THEMES["gold"])
    css = ":root{" + ";".join(f"--{k}:{v}" for k, v in t["vars"].items()) + "}"
    return dict(S=S, theme_css=css, base_css=BASE_CSS,
                is_admin=session.get("admin", False), line_url=S["line_url"],
                THEMES=THEMES, SECTIONS=SECTIONS)


# ---------------------------------------------------------------
#  หน้าผู้ใช้
# ---------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/<sec>")
def section(sec):
    if sec not in SECTIONS:
        abort(404)
    d = db()
    vids = [dict(v, vid=tiktok_id(v["url"])) for v in d["videos"] if v.get("section") == sec]
    return render_template("section.html", sec=sec, cfg=SECTIONS[sec],
                           items=d[sec], videos=vids, denoms=DENOMS, types=TYPES)


@app.route("/uploads/<path:f>")
def uploads(f):
    return send_from_directory(UPLOAD_DIR, f)


# ---------------------------------------------------------------
#  ผู้ดูแล
# ---------------------------------------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("u", "")
        p = request.form.get("p", "")
        if (hmac.compare_digest(u.encode("utf-8"), ADMIN_USER.encode("utf-8")) and
                hmac.compare_digest(p.encode("utf-8"), ADMIN_PASS.encode("utf-8"))):
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("ชื่อหรือรหัสผ่านไม่ถูกต้อง")
    return render_template("login.html")


@app.route("/admin/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin():
    d = db()
    return render_template("admin.html", d=d, denoms=DENOMS, types=TYPES)


@app.route("/admin/line", methods=["POST"])
@admin_required
def admin_line():
    d = db()
    d["settings"]["line_url"] = request.form.get("line_url", "").strip()
    save(d)
    flash("บันทึกลิงก์ LINE แล้ว")
    return redirect(url_for("admin") + "#line")


@app.route("/admin/site", methods=["POST"])
@admin_required
def admin_site():
    d = db()
    s = d["settings"]
    for k in ("site_name", "hero_title", "hero_sub", "sell_label", "buy_label"):
        s[k] = request.form.get(k, s[k]).strip() or s[k]
    th = request.form.get("theme")
    if th in THEMES:
        s["theme"] = th
    img = save_image(request.files.get("logo"))
    if img:
        s["logo"] = img
    if request.form.get("remove_logo"):
        s["logo"] = ""
    save(d)
    flash("บันทึกการตั้งค่าเว็บแล้ว")
    return redirect(url_for("admin") + "#site")


def read_item(old=None):
    f = request.form
    it = dict(old or {})
    it["name"] = f.get("name", "").strip()
    it["type"] = f.get("type", "coin")
    it["denom"] = f.get("denom", "")
    it["price"] = ""
    it["detail"] = f.get("detail", "").strip()
    it["tiktok"] = f.get("tiktok", "").strip()
    img = save_image(request.files.get("image"))
    if img:
        it["image"] = img
    it.setdefault("image", "")
    return it


@app.route("/admin/item/<sec>/new", methods=["GET", "POST"])
@admin_required
def item_new(sec):
    if sec not in SECTIONS:
        abort(404)
    if request.method == "POST":
        d = db()
        it = read_item()
        it["id"] = uuid.uuid4().hex[:10]
        if not it["name"] or not it["denom"]:
            flash("กรุณาใส่ชื่อสินค้าและเลือกราคา")
            return render_template("item_form.html", sec=sec, cfg=SECTIONS[sec], it=it,
                                   denoms=DENOMS, types=TYPES, mode="เพิ่ม")
        d[sec].insert(0, it)
        save(d)
        return redirect(url_for("section", sec=sec))
    return render_template("item_form.html", sec=sec, cfg=SECTIONS[sec],
                           it={"type": "coin"}, denoms=DENOMS, types=TYPES, mode="เพิ่ม")


@app.route("/admin/item/<sec>/<iid>/edit", methods=["GET", "POST"])
@admin_required
def item_edit(sec, iid):
    if sec not in SECTIONS:
        abort(404)
    d = db()
    idx = next((i for i, x in enumerate(d[sec]) if x["id"] == iid), None)
    if idx is None:
        abort(404)
    if request.method == "POST":
        d[sec][idx] = read_item(d[sec][idx])
        save(d)
        return redirect(url_for("section", sec=sec))
    return render_template("item_form.html", sec=sec, cfg=SECTIONS[sec], it=d[sec][idx],
                           denoms=DENOMS, types=TYPES, mode="แก้ไข")


@app.route("/admin/item/<sec>/<iid>/delete", methods=["POST"])
@admin_required
def item_delete(sec, iid):
    if sec not in SECTIONS:
        abort(404)
    d = db()
    d[sec] = [x for x in d[sec] if x["id"] != iid]
    save(d)
    return jsonify(ok=True)


@app.route("/admin/video/add", methods=["POST"])
@admin_required
def video_add():
    d = db()
    url = request.form.get("url", "").strip()
    if url:
        d["videos"].insert(0, {
            "id": uuid.uuid4().hex[:10],
            "section": request.form.get("section", "sell"),
            "title": request.form.get("title", "").strip() or "วิดีโอพิเศษ",
            "url": url})
        save(d)
        flash("เพิ่มวิดีโอแล้ว")
    return redirect(url_for("admin") + "#video")


@app.route("/admin/video/<vid>/delete", methods=["POST"])
@admin_required
def video_delete(vid):
    d = db()
    d["videos"] = [v for v in d["videos"] if v["id"] != vid]
    save(d)
    return redirect(url_for("admin") + "#video")


# ---------------------------------------------------------------
#  CSS
# ---------------------------------------------------------------
BASE_CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:'Prompt','Sarabun','Noto Sans Thai',system-ui,sans-serif;background:var(--bg);color:var(--text);
 min-height:100vh;transition:background .4s,color .4s;-webkit-font-smoothing:antialiased;
 background-image:radial-gradient(circle at 12% -5%,color-mix(in srgb,var(--p1) 22%,transparent),transparent 45%),
 radial-gradient(circle at 95% 105%,color-mix(in srgb,var(--p2) 18%,transparent),transparent 40%);
 background-attachment:fixed}
a{color:inherit;text-decoration:none}
button,input,select,textarea{font-family:inherit;font-size:1rem;color:inherit}
header.top{position:sticky;top:0;z-index:50;display:flex;align-items:center;justify-content:space-between;
 padding:10px 18px;background:color-mix(in srgb,var(--card) 82%,transparent);backdrop-filter:blur(14px);
 border-bottom:1px solid var(--bd)}
.brand{display:flex;align-items:center;gap:12px;font-weight:700;font-size:1.15rem;min-width:0}
.brand .logo{width:46px;height:46px;border-radius:50%;object-fit:cover;border:2px solid var(--p1);
 background:var(--card);display:grid;place-items:center;font-size:1.5rem;flex:none;
 box-shadow:0 4px 14px color-mix(in srgb,var(--p1) 35%,transparent)}
.brand span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.adm-btn{width:44px;height:44px;border-radius:50%;background:linear-gradient(135deg,#ff4d4f,#c9181b);
 display:grid;place-items:center;color:#fff;border:0;cursor:pointer;flex:none;
 box-shadow:0 4px 14px rgba(220,30,30,.4);transition:transform .25s}
.adm-btn:hover{transform:scale(1.1) rotate(8deg)}
.wrap{max-width:1180px;margin:0 auto;padding:22px 16px 110px}
.hero{text-align:center;padding:40px 0 26px;animation:fade .7s both}
.hero h1{font-size:clamp(1.9rem,6vw,3rem);background:linear-gradient(90deg,var(--p1),var(--p2));
 -webkit-background-clip:text;background-clip:text;color:transparent;font-weight:800}
.hero p{margin-top:10px;color:var(--muted);font-size:1.1rem}
.choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:22px;max-width:820px;margin:26px auto}
.choice{position:relative;overflow:hidden;border-radius:26px;padding:46px 24px;text-align:center;
 background:linear-gradient(145deg,var(--p1),var(--p2));color:var(--onp);font-size:1.5rem;font-weight:700;
 box-shadow:0 14px 34px color-mix(in srgb,var(--p2) 35%,transparent);transition:transform .35s cubic-bezier(.2,.8,.2,1),box-shadow .35s;
 animation:rise .7s both}
.choice:nth-child(2){animation-delay:.12s;background:linear-gradient(145deg,var(--p2),var(--p1))}
.choice:hover{transform:translateY(-8px) scale(1.02);box-shadow:0 22px 44px color-mix(in srgb,var(--p2) 45%,transparent)}
.choice .ic{font-size:3.6rem;display:block;margin-bottom:10px;animation:float 3s ease-in-out infinite}
.choice::after{content:"";position:absolute;inset:0;background:linear-gradient(120deg,transparent 30%,rgba(255,255,255,.25) 50%,transparent 70%);
 transform:translateX(-120%);transition:transform .8s}
.choice:hover::after{transform:translateX(120%)}
.searchbar{position:sticky;top:67px;z-index:40;padding:12px 0;background:linear-gradient(var(--bg) 75%,transparent)}
.search{display:flex;align-items:center;gap:10px;background:var(--card);border:2px solid var(--bd);border-radius:999px;
 padding:6px 18px;box-shadow:0 6px 20px rgba(0,0,0,.06);transition:border-color .25s,box-shadow .25s}
.search:focus-within{border-color:var(--p1);box-shadow:0 8px 26px color-mix(in srgb,var(--p1) 30%,transparent)}
.search input{flex:1;border:0;outline:0;background:transparent;padding:10px 0;min-width:0}
.pills{display:flex;gap:8px;overflow-x:auto;padding:10px 2px 4px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.pills::-webkit-scrollbar{display:none}
.pill{flex:none;border:1.5px solid var(--bd);background:var(--card);padding:8px 18px;border-radius:999px;cursor:pointer;
 transition:all .25s;white-space:nowrap}
.pill:hover{border-color:var(--p1);transform:translateY(-2px)}
.pill.on{background:linear-gradient(135deg,var(--p1),var(--p2));color:var(--onp);border-color:transparent;
 box-shadow:0 6px 16px color-mix(in srgb,var(--p1) 40%,transparent)}
.pill.small{padding:6px 14px;font-size:.9rem}
.toolrow{display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 4px;align-items:center}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:0;cursor:pointer;
 padding:11px 20px;border-radius:14px;font-weight:600;background:linear-gradient(135deg,var(--p1),var(--p2));
 color:var(--onp);transition:transform .2s,box-shadow .2s,filter .2s;box-shadow:0 6px 16px color-mix(in srgb,var(--p1) 35%,transparent)}
.btn:hover{transform:translateY(-2px);filter:brightness(1.07)}
.btn:active{transform:scale(.97)}
.btn.line{background:linear-gradient(135deg,#06c755,#03a344);color:#fff;box-shadow:0 6px 16px rgba(6,199,85,.35)}
.btn.tt{background:linear-gradient(135deg,#111,#333);color:#fff;box-shadow:0 6px 16px rgba(0,0,0,.3)}
.btn.ghost{background:var(--card);color:var(--text);border:1.5px solid var(--bd);box-shadow:none}
.btn.red{background:linear-gradient(135deg,#ff4d4f,#c9181b);color:#fff}
.btn.sm{padding:7px 14px;font-size:.88rem;border-radius:10px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:20px;margin-top:16px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:22px;overflow:hidden;display:flex;flex-direction:column;
 box-shadow:0 8px 24px rgba(0,0,0,.06);transition:transform .3s,box-shadow .3s;animation:rise .5s both}
.card:hover{transform:translateY(-6px);box-shadow:0 18px 36px rgba(0,0,0,.14)}
.card .im{aspect-ratio:4/3;background:color-mix(in srgb,var(--p1) 10%,var(--card));display:grid;place-items:center;
 font-size:3.4rem;overflow:hidden}
.card .im img{width:100%;height:100%;object-fit:cover;transition:transform .5s}
.card:hover .im img{transform:scale(1.07)}
.card .bd{padding:14px 16px 16px;display:flex;flex-direction:column;gap:8px;flex:1}
.card h3{font-size:1.1rem}
.tag{align-self:flex-start;font-size:.78rem;padding:3px 10px;border-radius:999px;
 background:color-mix(in srgb,var(--p1) 16%,transparent);color:var(--p2);font-weight:600}
.dark-t .tag,body.dk .tag{color:var(--p1)}
.price{font-size:1.25rem;font-weight:800;color:var(--p2)}
body.dk .price{color:var(--p1)}
.detail{color:var(--muted);font-size:.92rem;line-height:1.5;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;
 overflow:hidden;cursor:pointer;white-space:pre-line}
.card.open .detail{-webkit-line-clamp:unset}
.acts{display:flex;flex-direction:column;gap:8px;margin-top:auto;padding-top:6px}
.adm-acts{display:flex;gap:8px}
.adm-acts .btn{flex:1}
.empty{text-align:center;color:var(--muted);padding:60px 0;font-size:1.1rem}
.panel{background:var(--card);border:1px solid var(--bd);border-radius:22px;padding:20px;margin-top:14px;
 box-shadow:0 8px 24px rgba(0,0,0,.05);animation:fade .4s both}
.vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px;margin-top:12px}
.vcard{background:var(--bg);border:1px solid var(--bd);border-radius:18px;padding:10px;text-align:center}
.vcard iframe{width:100%;aspect-ratio:9/16;max-height:520px;border:0;border-radius:12px;background:#000}
.vcard b{display:block;margin:8px 0}
.fab{position:fixed;left:18px;bottom:20px;z-index:60;width:58px;height:58px;border-radius:50%;font-size:2rem;
 display:grid;place-items:center;border:0;cursor:pointer;color:var(--onp);
 background:linear-gradient(135deg,var(--p1),var(--p2));box-shadow:0 10px 26px color-mix(in srgb,var(--p2) 50%,transparent);
 transition:transform .25s}
.fab:hover{transform:scale(1.12) rotate(90deg)}
.line-fab{position:fixed;right:18px;bottom:20px;z-index:60;width:62px;height:62px;border-radius:50%;
 background:#06c755;display:grid;place-items:center;box-shadow:0 10px 26px rgba(6,199,85,.5);
 transition:transform .25s;animation:pulse 2.4s infinite}
.line-fab:hover{transform:scale(1.12)}
.flash{background:color-mix(in srgb,var(--p1) 18%,var(--card));border:1px solid var(--p1);padding:12px 16px;border-radius:14px;margin-bottom:14px}
.f{display:flex;flex-direction:column;gap:6px;margin-bottom:14px}
.f label{font-weight:600;font-size:.93rem}
.f input,.f select,.f textarea{width:100%;padding:12px 14px;border-radius:12px;border:1.5px solid var(--bd);
 background:var(--bg);outline:0;transition:border-color .2s,box-shadow .2s}
.f input:focus,.f select:focus,.f textarea:focus{border-color:var(--p1);box-shadow:0 0 0 4px color-mix(in srgb,var(--p1) 20%,transparent)}
.f textarea{min-height:110px;resize:vertical}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:560px){.row2{grid-template-columns:1fr}.grid{grid-template-columns:repeat(2,1fr);gap:12px}
 .card .bd{padding:10px 11px 13px}.brand{font-size:1rem}}
h2.sec{margin:26px 0 8px;font-size:1.35rem}
.swatches{display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:10px}
.sw{cursor:pointer;text-align:center;font-size:.88rem}
.sw input{display:none}
.sw div{border:2.5px solid transparent;border-radius:16px;padding:8px;background:var(--bg);transition:all .2s}
.sw i{display:block;height:34px;border-radius:10px;margin-bottom:6px}
.sw input:checked+div{border-color:var(--p1);transform:scale(1.05);box-shadow:0 6px 16px rgba(0,0,0,.15)}
.arow{display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px dashed var(--bd)}
.arow:last-child{border:0}
.arow img{width:52px;height:52px;object-fit:cover;border-radius:10px}
.arow .t{flex:1;min-width:0}
.arow .t small{color:var(--muted);display:block}
.login{max-width:380px;margin:60px auto}
@keyframes fade{from{opacity:0}to{opacity:1}}
@keyframes rise{from{opacity:0;transform:translateY(22px)}to{opacity:1;transform:none}}
@keyframes float{50%{transform:translateY(-8px)}}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(6,199,85,.5)}70%{box-shadow:0 0 0 18px rgba(6,199,85,0)}100%{box-shadow:0 0 0 0 rgba(6,199,85,0)}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

LINE_SVG = ('<svg width="34" height="34" viewBox="0 0 24 24" fill="#fff"><path d="M12 2C6.5 2 2 5.6 2 10c0 3.9 3.5 7.2 8.2 7.9'
            '.3.1.8.2.9.5.1.3.1.7 0 1l-.1.8c0 .3-.2 1 .9.5s5.8-3.4 7.9-5.8C21 13.5 22 11.9 22 10c0-4.4-4.5-8-10-8z"/></svg>')

# ---------------------------------------------------------------
#  เทมเพลต
# ---------------------------------------------------------------
T_BASE = r"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ S.site_name }}</title>
<link href="https://fonts.googleapis.com/css2?family=Prompt:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{{ base_css|safe }}{{ theme_css|safe }}</style></head>
<body class="{{ 'dk' if S.theme in ('black','grayor') else '' }}">
<header class="top">
  <a class="brand" href="{{ url_for('index') }}">
    {% if S.logo %}<img class="logo" src="{{ url_for('uploads', f=S.logo) }}" alt="">{% else %}<div class="logo">🪙</div>{% endif %}
    <span>{{ S.site_name }}</span>
  </a>
  <a class="adm-btn" href="{{ url_for('admin') if is_admin else url_for('login') }}" title="ผู้ดูแลระบบ">
    <svg width="22" height="22" viewBox="0 0 24 24" fill="#fff"><path d="M12 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10zm0 2c-4.4 0-8 2.2-8 5v1h16v-1c0-2.8-3.6-5-8-5z"/></svg>
  </a>
</header>
<main class="wrap">
  {% with m = get_flashed_messages() %}{% for x in m %}<div class="flash">{{ x }}</div>{% endfor %}{% endwith %}
  {% block content %}{% endblock %}
</main>
{% if line_url %}
<a class="line-fab" href="{{ line_url }}" target="_blank" rel="noopener" title="ติดต่อทาง LINE">__LINE__</a>
{% else %}
<a class="line-fab" href="#" onclick="alert('ผู้ดูแลยังไม่ได้ตั้งลิงก์ LINE');return false" title="LINE">__LINE__</a>
{% endif %}
{% block after %}{% endblock %}
</body></html>""".replace("__LINE__", LINE_SVG)

T_INDEX = r"""{% extends 'base.html' %}
{% block content %}
<section class="hero"><h1>{{ S.hero_title }}</h1><p>{{ S.hero_sub }}</p></section>
<div class="choices">
  <a class="choice" href="{{ url_for('section', sec='sell') }}"><span class="ic">🪙</span>{{ S.sell_label }}</a>
  <a class="choice" href="{{ url_for('section', sec='buy') }}"><span class="ic">💰</span>{{ S.buy_label }}</a>
</div>
{% endblock %}"""

T_SECTION = r"""{% extends 'base.html' %}
{% block content %}
<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
  <a class="btn ghost sm" href="{{ url_for('index') }}">← กลับ</a>
  <h1 style="font-size:1.4rem">{{ cfg.icon }} {{ S[cfg.key] }}</h1>
</div>
<div class="searchbar">
  <div class="search">
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>
    <input id="q" type="search" placeholder="พิมพ์ชื่อที่ต้องการค้นหา..." autocomplete="off">
  </div>
  <div class="pills" id="types"></div>
  <div class="pills" id="denoms"></div>
</div>
<div class="toolrow">
  <button class="btn tt" onclick="toggleVid()">🎬 วิดีโอพิเศษ TikTok</button>
  <span id="count" style="color:var(--muted)"></span>
</div>
<div id="vpanel" class="panel" style="display:none">
  <b>🎬 วิดีโอพิเศษ</b>
  {% if videos %}
  <div class="vgrid">
  {% for v in videos %}
    <div class="vcard">
      {% if v.vid %}<iframe loading="lazy" src="https://www.tiktok.com/embed/v2/{{ v.vid }}" allowfullscreen allow="encrypted-media"></iframe>{% endif %}
      <b>{{ v.title }}</b>
      <a class="btn tt sm" href="{{ v.url }}" target="_blank" rel="noopener">เปิดใน TikTok</a>
    </div>
  {% endfor %}
  </div>
  {% else %}<p class="empty">ยังไม่มีวิดีโอ</p>{% endif %}
</div>
<div class="grid" id="grid"></div>
<div class="empty" id="empty" style="display:none">ไม่พบรายการที่ค้นหา 🔍</div>
{% if is_admin %}<a class="fab" href="{{ url_for('item_new', sec=sec) }}" title="เพิ่มสินค้า">+</a>{% endif %}
{% endblock %}
{% block after %}
<script>
const ITEMS = {{ items|tojson }};
const DENOMS = {{ denoms|tojson }};
const TYPES = [["all","ทั้งหมด"]].concat({{ types|tojson }});
const SEC = {{ sec|tojson }};
const ADMIN = {{ 'true' if is_admin else 'false' }};
const LINE = {{ line_url|tojson }};
const BTN = {{ cfg.btn|tojson }};
const PRICE = {{ cfg.price|tojson }};
const TYPENAME = Object.fromEntries(TYPES);
let curType = "all", curDenom = "";

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const WORDS = /(เหรียญ|แบงค์|แบงก์|ธนบัตร)/g;
const showName = n => { const r = n.replace(/^\s*(เหรียญ|แบงค์|แบงก์|ธนบัตร)\s*/, "").trim(); return r || n; };
const clean = s => s.replace(WORDS, " ").replace(/\s+/g, " ").trim().toLowerCase();

function match(it, raw) {
  raw = raw.trim().toLowerCase();
  if (!raw) return true;
  if (raw.includes("เหรียญเก่า")) return it.type === "coin" || it.type === "satang";
  if (/(แบงค์|แบงก์|ธนบัตร)เก่า/.test(raw)) return it.type === "banknote";
  const q = clean(raw);
  if (!q) {  // พิมพ์แค่คำว่า เหรียญ / แบงค์
    if (raw.includes("เหรียญ")) return it.type === "coin" || it.type === "satang";
    return it.type === "banknote";
  }
  const hay = (clean(it.name) + " " + (it.denom || "") + " " + (it.detail || "")).toLowerCase();
  return q.split(" ").every(w => hay.includes(w));
}

function priceTxt(p) { if (!p) return ""; return /^[\d,\.]+$/.test(p) ? "฿ " + p : p; }

function render() {
  const q = document.getElementById("q").value;
  const list = ITEMS.filter(it =>
    (curType === "all" || it.type === curType) &&
    (!curDenom || it.denom === curDenom) && match(it, q));
  const g = document.getElementById("grid");
  g.innerHTML = list.map((it, i) => `
    <div class="card" style="animation-delay:${Math.min(i,10)*40}ms">
      <div class="im">${it.image ? `<img loading="lazy" src="/uploads/${esc(it.image)}" alt="">` : "🪙"}</div>
      <div class="bd">
        <h3>${esc(showName(it.name))}</h3>
        <span class="tag">${esc(TYPENAME[it.type] || "")}</span>
        ${it.denom ? `<div class="price">${PRICE}: ${esc(it.denom)}</div>` : (it.price ? `<div class="price">${PRICE}: ${esc(priceTxt(it.price))}</div>` : "")}
        ${it.detail ? `<div class="detail" onclick="this.closest('.card').classList.toggle('open')">${esc(it.detail)}</div>` : ""}
        <div class="acts">
          ${it.tiktok ? `<a class="btn tt sm" href="${esc(it.tiktok)}" target="_blank" rel="noopener">▶ ดูสินค้าตัวอย่าง</a>` : ""}
          <a class="btn line" ${LINE ? `href="${esc(LINE)}" target="_blank" rel="noopener"` : `href="#" onclick="alert('ผู้ดูแลยังไม่ได้ตั้งลิงก์ LINE');return false"`}>💬 ${esc(BTN)}</a>
          ${ADMIN ? `<div class="adm-acts">
            <a class="btn ghost sm" href="/admin/item/${SEC}/${it.id}/edit">✏️ แก้ไข</a>
            <button class="btn red sm" onclick="del('${it.id}')">🗑 ลบ</button></div>` : ""}
        </div>
      </div>
    </div>`).join("");
  document.getElementById("empty").style.display = list.length ? "none" : "block";
  document.getElementById("count").textContent = list.length + " รายการ";
}

function drawPills() {
  document.getElementById("types").innerHTML = TYPES.map(([k, n]) =>
    `<button class="pill ${curType === k ? "on" : ""}" data-t="${k}">${n}</button>`).join("");
  const d = document.getElementById("denoms");
  const arr = DENOMS[curType] || [];
  d.style.display = arr.length ? "flex" : "none";
  d.innerHTML = arr.length ? `<button class="pill small ${curDenom === "" ? "on" : ""}" data-d="">ทุกราคา</button>` +
    arr.map(x => `<button class="pill small ${curDenom === x ? "on" : ""}" data-d="${x}">${x}</button>`).join("") : "";
}

document.getElementById("types").addEventListener("click", e => {
  const b = e.target.closest("[data-t]"); if (!b) return;
  curType = b.dataset.t; curDenom = ""; drawPills(); render();
});
document.getElementById("denoms").addEventListener("click", e => {
  const b = e.target.closest("[data-d]"); if (!b) return;
  curDenom = b.dataset.d; drawPills(); render();
});
let tm; document.getElementById("q").addEventListener("input", () => { clearTimeout(tm); tm = setTimeout(render, 120); });

function toggleVid() {
  const p = document.getElementById("vpanel");
  p.style.display = p.style.display === "none" ? "block" : "none";
  if (p.style.display === "block") p.scrollIntoView({behavior: "smooth", block: "start"});
}
async function del(id) {
  if (!confirm("ลบรายการนี้ใช่หรือไม่?")) return;
  await fetch(`/admin/item/${SEC}/${id}/delete`, {method: "POST"});
  const i = ITEMS.findIndex(x => x.id === id); if (i > -1) ITEMS.splice(i, 1);
  render();
}
drawPills(); render();
</script>
{% endblock %}"""

T_LOGIN = r"""{% extends 'base.html' %}
{% block content %}
<form class="panel login" method="post">
  <h2 style="margin-bottom:14px">🔐 เข้าสู่ระบบผู้ดูแล</h2>
  <div class="f"><label>ชื่อผู้ใช้</label><input name="u" required autofocus></div>
  <div class="f"><label>รหัสผ่าน</label><input name="p" type="password" required></div>
  <button class="btn" style="width:100%">เข้าสู่ระบบ</button>
</form>
{% endblock %}"""

T_ADMIN = r"""{% extends 'base.html' %}
{% block content %}
<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
  <h1 style="font-size:1.5rem">⚙️ หน้าผู้ดูแลระบบ</h1>
  <div style="display:flex;gap:8px"><a class="btn ghost sm" href="{{ url_for('index') }}">ดูหน้าเว็บ</a>
  <a class="btn red sm" href="{{ url_for('logout') }}">ออกจากระบบ</a></div>
</div>

<h2 class="sec" id="line">💬 เพื่อนติดต่อ LINE</h2>
<form class="panel" method="post" action="{{ url_for('admin_line') }}">
  <div class="f"><label>ลิงก์ LINE (ใช้ร่วมกันทุกปุ่มติดต่อและปุ่ม LINE มุมจอ)</label>
  <input name="line_url" value="{{ d.settings.line_url }}" placeholder="https://line.me/ti/p/xxxxxx"></div>
  <button class="btn">ตกลง</button>
</form>

<h2 class="sec" id="site">🎨 แก้ไขเว็บไซต์</h2>
<form class="panel" method="post" action="{{ url_for('admin_site') }}" enctype="multipart/form-data">
  <div class="row2">
    <div class="f"><label>ชื่อเว็บ (มุมซ้ายบน)</label><input name="site_name" value="{{ d.settings.site_name }}"></div>
    <div class="f"><label>รูปโปรไฟล์เว็บ</label><input type="file" name="logo" accept="image/*"></div>
  </div>
  <div class="row2">
    <div class="f"><label>หัวข้อหน้าเลือก 2 ปุ่ม</label><input name="hero_title" value="{{ d.settings.hero_title }}"></div>
    <div class="f"><label>ข้อความใต้หัวข้อ</label><input name="hero_sub" value="{{ d.settings.hero_sub }}"></div>
  </div>
  <div class="row2">
    <div class="f"><label>ชื่อปุ่มที่ 1</label><input name="sell_label" value="{{ d.settings.sell_label }}"></div>
    <div class="f"><label>ชื่อปุ่มที่ 2</label><input name="buy_label" value="{{ d.settings.buy_label }}"></div>
  </div>
  {% if d.settings.logo %}<label style="display:block;margin-bottom:12px"><input type="checkbox" name="remove_logo" value="1"> ลบรูปโปรไฟล์เดิม</label>{% endif %}
  <div class="f"><label>เฉดสีเว็บ (10 โทน)</label></div>
  <div class="swatches" style="margin-bottom:16px">
    {% for k, t in THEMES.items() %}
    <label class="sw"><input type="radio" name="theme" value="{{ k }}" {{ 'checked' if d.settings.theme == k }}>
      <div><i style="background:linear-gradient(135deg,{{ t.vars.p1 }},{{ t.vars.p2 }});box-shadow:inset 0 0 0 20px {{ t.vars.bg }}00"></i>
      <span style="display:flex;gap:4px;justify-content:center;margin-bottom:4px">
        <b style="width:16px;height:16px;border-radius:50%;background:{{ t.vars.bg }};border:1px solid #8884"></b>
        <b style="width:16px;height:16px;border-radius:50%;background:{{ t.vars.p1 }}"></b>
        <b style="width:16px;height:16px;border-radius:50%;background:{{ t.vars.p2 }}"></b></span>
      {{ t.name }}</div></label>
    {% endfor %}
  </div>
  <button class="btn">บันทึกการตั้งค่า</button>
</form>

{% for sec, cfg in SECTIONS.items() %}
<h2 class="sec">{{ cfg.icon }} {{ S[cfg.key] }}
  <a class="btn sm" style="margin-left:8px" href="{{ url_for('item_new', sec=sec) }}">＋ เพิ่ม</a></h2>
<div class="panel">
  {% for it in d[sec] %}
  <div class="arow">
    {% if it.image %}<img src="{{ url_for('uploads', f=it.image) }}" alt="">{% else %}<div style="font-size:2rem">🪙</div>{% endif %}
    <div class="t"><b>{{ it.name }}</b><small>{{ it.denom }} {{ ('· ' ~ it.price) if it.price }}</small></div>
    <a class="btn ghost sm" href="{{ url_for('item_edit', sec=sec, iid=it.id) }}">แก้ไข</a>
    <button class="btn red sm" onclick="delItem('{{ sec }}','{{ it.id }}',this)">ลบ</button>
  </div>
  {% else %}<p class="empty" style="padding:20px">ยังไม่มีรายการ</p>{% endfor %}
</div>
{% endfor %}

<h2 class="sec" id="video">🎬 วิดีโอพิเศษ TikTok</h2>
<form class="panel" method="post" action="{{ url_for('video_add') }}">
  <div class="row2">
    <div class="f"><label>แสดงในหน้า</label>
      <select name="section">{% for sec, cfg in SECTIONS.items() %}<option value="{{ sec }}">{{ S[cfg.key] }}</option>{% endfor %}</select></div>
    <div class="f"><label>ชื่อวิดีโอ</label><input name="title" placeholder="เช่น รีวิวเหรียญหายาก"></div>
  </div>
  <div class="f"><label>ลิงก์ TikTok (แนะนำลิงก์เต็มที่มี /video/ตัวเลข เพื่อให้เล่นในหน้าเว็บได้)</label>
    <input name="url" placeholder="https://www.tiktok.com/@xxx/video/1234567890" required></div>
  <button class="btn">เพิ่มวิดีโอ</button>
  <div style="margin-top:14px">
  {% for v in d.videos %}
    <div class="arow"><div class="t"><b>{{ v.title }}</b><small>{{ S[SECTIONS[v.section].key] if v.section in SECTIONS }} · {{ v.url }}</small></div>
      <button class="btn red sm" formaction="{{ url_for('video_delete', vid=v.id) }}" formnovalidate onclick="return confirm('ลบวิดีโอนี้?')">ลบ</button></div>
  {% endfor %}</div>
</form>
<script>
async function delItem(sec, id, btn){
  if(!confirm('ลบรายการนี้ใช่หรือไม่?')) return;
  await fetch(`/admin/item/${sec}/${id}/delete`,{method:'POST'});
  btn.closest('.arow').remove();
}
</script>
{% endblock %}"""

T_ITEM = r"""{% extends 'base.html' %}
{% block content %}
<a class="btn ghost sm" href="{{ url_for('section', sec=sec) }}">← กลับ</a>
<form class="panel" method="post" enctype="multipart/form-data" style="max-width:640px;margin:16px auto">
  <h2 style="margin-bottom:14px">{{ mode }}รายการ · {{ S[cfg.key] }}</h2>
  <div class="f"><label>ชื่อสินค้า</label><input name="name" value="{{ it.name or '' }}" required placeholder="เช่น เหรียญ 25 สตางค์ ร.9"></div>
  <div class="row2">
    <div class="f"><label>ชนิด</label>
      <select name="type" id="type">{% for k, n in types %}<option value="{{ k }}" {{ 'selected' if it.type == k }}>{{ n }}</option>{% endfor %}</select></div>
    <div class="f"><label>{{ cfg.price }} (เลือกตามชนิด)</label><select name="denom" id="denom" required></select></div>
  </div>
  <div class="f"><label>รูปภาพ</label><input type="file" name="image" accept="image/*">
    {% if it.image %}<img src="{{ url_for('uploads', f=it.image) }}" style="max-width:160px;border-radius:12px;margin-top:6px">{% endif %}</div>
  <div class="f"><label>รายละเอียด</label><textarea name="detail">{{ it.detail or '' }}</textarea></div>
  <div class="f"><label>ลิงก์ TikTok สินค้าตัวอย่าง (ถ้ามี จะขึ้นปุ่ม "ดูสินค้าตัวอย่าง")</label>
    <input name="tiktok" value="{{ it.tiktok or '' }}" placeholder="https://www.tiktok.com/..."></div>
  <button class="btn" style="width:100%">ตกลง</button>
</form>
<script>
const DENOMS = {{ denoms|tojson }};
const CUR = {{ (it.denom or '')|tojson }};
const t = document.getElementById('type'), d = document.getElementById('denom');
function fill(){
  d.innerHTML = '<option value="" disabled ' + (CUR ? '' : 'selected') + '>เลือกราคา</option>' + (DENOMS[t.value]||[]).map(x=>`<option ${x===CUR?'selected':''}>${x}</option>`).join('');
}
t.addEventListener('change', ()=>{ d.dataset.touched=1; fill(); });
fill();
</script>
{% endblock %}"""

app.jinja_loader = DictLoader({
    "base.html": T_BASE, "index.html": T_INDEX, "section.html": T_SECTION,
    "login.html": T_LOGIN, "admin.html": T_ADMIN, "item_form.html": T_ITEM,
})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)
