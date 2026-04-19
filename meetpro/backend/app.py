"""
MeetPro - Real-Time Communication Backend
Flask + Flask-SocketIO (WebSockets)
WebRTC signaling, chat, whiteboard, file sharing, screen share
"""
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_socketio import SocketIO, join_room, leave_room, emit, rooms
import os, jwt, bcrypt, datetime, functools, uuid, re, json, base64

from database import get_db, init_db

app = Flask(__name__, static_folder="../frontend/public", static_url_path="")
CORS(app, origins="*", supports_credentials=True)

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading",
    ping_timeout=60,
    ping_interval=25,
    max_http_buffer_size=50_000_000,   # 50 MB for file/whiteboard data
)

SECRET = os.environ.get("SECRET_KEY", "meetpro_secret_2024")

# ── In-memory room state ────────────────────────────────────────────────────
# room_id → { user_id: { sid, name, video, audio, screen } }
active_rooms = {}
# sid → { room_id, user_id, name }
socket_users = {}

# ── Auth helpers ────────────────────────────────────────────────────────────
def hash_pw(p):    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()
def check_pw(p,h): return bcrypt.checkpw(p.encode(), h.encode())

def make_token(uid, name):
    exp = datetime.datetime.utcnow() + datetime.timedelta(days=30)
    return jwt.encode({"uid": uid, "name": name, "exp": exp}, SECRET, algorithm="HS256")

def decode_token(tok):
    try: return jwt.decode(tok, SECRET, algorithms=["HS256"])
    except: return None

def current_user():
    auth = request.headers.get("Authorization","")
    if not auth.startswith("Bearer "): return None
    d = decode_token(auth[7:])
    if not d: return None
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE id=?", (d["uid"],)).fetchone()
    conn.close()
    return dict(u) if u else None

def auth_req(fn):
    @functools.wraps(fn)
    def wrap(*a, **kw):
        u = current_user()
        if not u: return jsonify({"error":"Authentication required"}), 401
        request.user = u
        return fn(*a, **kw)
    return wrap

def safe(t, n=2000): return str(t or "").strip()[:n]

def gen_room_id():
    parts = [uuid.uuid4().hex[:3].upper() for _ in range(3)]
    return "-".join(parts)

# ── HTTP REST Routes ─────────────────────────────────────────────────────────

@app.route("/api/auth/register", methods=["POST"])
def register():
    d = request.json or {}
    name  = safe(d.get("name",""))
    email = safe(d.get("email","")).lower()
    pw    = d.get("password","")
    if not name or not email or not pw:
        return jsonify({"error":"Name, email, password required"}), 400
    if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
        return jsonify({"error":"Invalid email"}), 400
    if len(pw) < 6:
        return jsonify({"error":"Password min 6 characters"}), 400
    conn = get_db()
    try:
        row = conn.execute(
            "INSERT INTO users(name,email,password) VALUES(?,?,?) RETURNING id",
            (name, email, hash_pw(pw))
        ).fetchone()
        conn.commit()
        uid = row["id"]
        user = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        conn.close()
        return jsonify({"token": make_token(uid, name),
                        "user": {k:v for k,v in dict(user).items() if k!="password"}}), 201
    except Exception as e:
        conn.close()
        if "UNIQUE" in str(e): return jsonify({"error":"Email already registered"}), 409
        return jsonify({"error":str(e)}), 500

@app.route("/api/auth/login", methods=["POST"])
def login():
    d  = request.json or {}
    em = safe(d.get("email","")).lower()
    pw = d.get("password","")
    if not em or not pw: return jsonify({"error":"Email and password required"}), 400
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE email=?", (em,)).fetchone()
    conn.close()
    if not u or not check_pw(pw, u["password"]):
        return jsonify({"error":"Invalid email or password"}), 401
    # Update status
    conn = get_db()
    conn.execute("UPDATE users SET status='online' WHERE id=?", (u["id"],))
    conn.commit(); conn.close()
    return jsonify({"token": make_token(u["id"], u["name"]),
                    "user": {k:v for k,v in dict(u).items() if k!="password"}})

@app.route("/api/auth/me", methods=["GET"])
@auth_req
def me():
    u = request.user
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    conn.close()
    return jsonify({k:v for k,v in dict(user).items() if k!="password"})

@app.route("/api/rooms", methods=["POST"])
@auth_req
def create_room():
    u = request.user
    d = request.json or {}
    name     = safe(d.get("name", f"{u['name']}'s Meeting"))
    password = safe(d.get("password",""))
    room_id  = gen_room_id()

    conn = get_db()
    conn.execute(
        "INSERT INTO rooms(room_id,name,host_id,password) VALUES(?,?,?,?)",
        (room_id, name, u["id"], hash_pw(password) if password else "")
    )
    conn.commit()
    conn.close()
    return jsonify({"room_id": room_id, "name": name,
                    "has_password": bool(password)}), 201

@app.route("/api/rooms/<rid>", methods=["GET"])
@auth_req
def get_room(rid):
    conn = get_db()
    r = conn.execute(
        "SELECT r.*, u.name as host_name FROM rooms r JOIN users u ON r.host_id=u.id WHERE r.room_id=?",
        (rid,)
    ).fetchone()
    conn.close()
    if not r: return jsonify({"error":"Room not found"}), 404
    # Room is in memory
    participants = []
    if rid in active_rooms:
        participants = [
            {"user_id": uid, **info}
            for uid, info in active_rooms[rid].items()
        ]
    return jsonify({
        "room": dict(r),
        "participants": participants,
        "participant_count": len(participants),
        "has_password": bool(r["password"]),
    })

@app.route("/api/rooms/<rid>/verify", methods=["POST"])
@auth_req
def verify_room_password(rid):
    d = request.json or {}
    pw = d.get("password","")
    conn = get_db()
    r = conn.execute("SELECT password FROM rooms WHERE room_id=?", (rid,)).fetchone()
    conn.close()
    if not r: return jsonify({"error":"Room not found"}), 404
    if r["password"] and not check_pw(pw, r["password"]):
        return jsonify({"ok": False, "error":"Wrong password"}), 401
    return jsonify({"ok": True})

@app.route("/api/rooms/<rid>/messages", methods=["GET"])
@auth_req
def get_messages(rid):
    conn = get_db()
    rows = conn.execute("""
        SELECT m.*, u.name as user_name FROM messages m
        JOIN users u ON m.user_id=u.id
        WHERE m.room_id=? ORDER BY m.created_at ASC LIMIT 100
    """, (rid,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route("/api/rooms/<rid>/files", methods=["GET"])
@auth_req
def get_files(rid):
    conn = get_db()
    rows = conn.execute("""
        SELECT id, room_id, user_id, filename, file_size, file_type, created_at, u.name as user_name
        FROM shared_files sf JOIN users u ON sf.user_id=u.id
        WHERE sf.room_id=? ORDER BY sf.created_at DESC LIMIT 50
    """, (rid,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route("/api/rooms/<rid>/files/<int:fid>", methods=["GET"])
@auth_req
def download_file(rid, fid):
    conn = get_db()
    f = conn.execute("SELECT * FROM shared_files WHERE id=? AND room_id=?", (fid, rid)).fetchone()
    conn.close()
    if not f: return jsonify({"error":"File not found"}), 404
    return jsonify({"filename": f["filename"], "file_data": f["file_data"], "file_type": f["file_type"]})

@app.route("/api/users", methods=["GET"])
@auth_req
def list_users():
    conn = get_db()
    rows = conn.execute("SELECT id,name,email,status FROM users ORDER BY name").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

# ── Socket.IO Events ─────────────────────────────────────────────────────────

def get_sid_user(sid):
    return socket_users.get(sid)

@socketio.on("connect")
def on_connect(auth):
    print(f"[SOCKET] connect: {request.sid}")

@socketio.on("disconnect")
def on_disconnect():
    sid = request.sid
    info = socket_users.pop(sid, None)
    if not info: return
    room_id  = info["room_id"]
    user_id  = info["user_id"]
    username = info["name"]
    # Remove from active rooms
    if room_id in active_rooms:
        active_rooms[room_id].pop(str(user_id), None)
        if not active_rooms[room_id]:
            del active_rooms[room_id]
    # Notify others
    leave_room(room_id)
    emit("user_left", {"user_id": user_id, "name": username}, room=room_id)
    emit("participants_update", {
        "participants": [
            {"user_id": int(uid), **p}
            for uid, p in active_rooms.get(room_id, {}).items()
        ]
    }, room=room_id)
    print(f"[SOCKET] {username} left {room_id}")

@socketio.on("join_room")
def on_join_room(data):
    sid     = request.sid
    tok     = data.get("token","")
    room_id = data.get("room_id","")
    user_data = decode_token(tok)
    if not user_data:
        emit("error", {"message":"Invalid token"})
        return
    uid  = user_data["uid"]
    name = user_data["name"]
    # Update DB status
    conn = get_db()
    conn.execute("UPDATE users SET status='online' WHERE id=?", (uid,))
    conn.execute("INSERT OR IGNORE INTO participants(room_id,user_id) VALUES(?,?)", (room_id, uid))
    conn.commit(); conn.close()
    # Register in memory
    if room_id not in active_rooms:
        active_rooms[room_id] = {}
    active_rooms[room_id][str(uid)] = {
        "sid":    sid,
        "name":   name,
        "video":  data.get("video", True),
        "audio":  data.get("audio", True),
        "screen": False,
    }
    socket_users[sid] = {"room_id": room_id, "user_id": uid, "name": name}
    join_room(room_id)
    # Tell the new joiner about existing participants
    existing = [
        {"user_id": int(k), **v}
        for k, v in active_rooms[room_id].items()
        if k != str(uid)
    ]
    emit("room_joined", {
        "room_id": room_id,
        "user_id": uid,
        "participants": existing,
    })
    # Tell existing participants about new joiner
    emit("user_joined", {"user_id": uid, "name": name, "video": data.get("video",True), "audio": data.get("audio",True)}, room=room_id, include_self=False)
    emit("participants_update", {
        "participants": [
            {"user_id": int(k), **v}
            for k, v in active_rooms[room_id].items()
        ]
    }, room=room_id)
    print(f"[SOCKET] {name} joined {room_id}")

@socketio.on("leave_room_manual")
def on_leave_room(data):
    sid  = request.sid
    info = socket_users.pop(sid, None)
    if not info: return
    room_id  = info["room_id"]
    user_id  = info["user_id"]
    username = info["name"]
    if room_id in active_rooms:
        active_rooms[room_id].pop(str(user_id), None)
        if not active_rooms[room_id]: del active_rooms[room_id]
    leave_room(room_id)
    emit("user_left",   {"user_id": user_id, "name": username}, room=room_id)
    emit("participants_update", {
        "participants": [{"user_id": int(k), **v} for k, v in active_rooms.get(room_id, {}).items()]
    }, room=room_id)

# ── WebRTC Signaling ─────────────────────────────────────────────────────────
@socketio.on("webrtc_offer")
def on_offer(data):
    """Relay WebRTC offer to a specific peer."""
    target_uid = str(data.get("target_user_id"))
    info = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    if room_id in active_rooms and target_uid in active_rooms[room_id]:
        target_sid = active_rooms[room_id][target_uid]["sid"]
        emit("webrtc_offer", {
            "offer":       data["offer"],
            "from_user_id": info.get("user_id"),
            "from_name":    info.get("name"),
        }, to=target_sid)

@socketio.on("webrtc_answer")
def on_answer(data):
    target_uid = str(data.get("target_user_id"))
    info = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    if room_id in active_rooms and target_uid in active_rooms[room_id]:
        target_sid = active_rooms[room_id][target_uid]["sid"]
        emit("webrtc_answer", {
            "answer":       data["answer"],
            "from_user_id": info.get("user_id"),
        }, to=target_sid)

@socketio.on("webrtc_ice")
def on_ice(data):
    target_uid = str(data.get("target_user_id"))
    info = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    if room_id in active_rooms and target_uid in active_rooms[room_id]:
        target_sid = active_rooms[room_id][target_uid]["sid"]
        emit("webrtc_ice", {
            "candidate":    data["candidate"],
            "from_user_id": info.get("user_id"),
        }, to=target_sid)

# ── Media State ───────────────────────────────────────────────────────────────
@socketio.on("media_state")
def on_media_state(data):
    """User toggled camera/mic/screen."""
    info = socket_users.get(request.sid, {})
    room_id  = info.get("room_id","")
    user_id  = str(info.get("user_id",""))
    if room_id in active_rooms and user_id in active_rooms[room_id]:
        for k in ("video","audio","screen"):
            if k in data:
                active_rooms[room_id][user_id][k] = data[k]
    emit("media_state_update", {
        "user_id": info.get("user_id"),
        **{k: data[k] for k in ("video","audio","screen") if k in data}
    }, room=room_id, include_self=False)

# ── Chat ──────────────────────────────────────────────────────────────────────
@socketio.on("chat_message")
def on_chat(data):
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    user_id = info.get("user_id")
    name    = info.get("name","?")
    content = safe(data.get("content",""), 2000)
    if not content or not room_id: return
    # Persist
    conn = get_db()
    conn.execute("INSERT INTO messages(room_id,user_id,content) VALUES(?,?,?)",
                 (room_id, user_id, content))
    conn.commit(); conn.close()
    ts = datetime.datetime.utcnow().isoformat()
    emit("chat_message", {
        "user_id":   user_id,
        "user_name": name,
        "content":   content,
        "created_at": ts,
    }, room=room_id)

# ── Whiteboard ────────────────────────────────────────────────────────────────
@socketio.on("whiteboard_draw")
def on_draw(data):
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    if not room_id: return
    emit("whiteboard_draw", {
        "user_id": info.get("user_id"),
        "name":    info.get("name"),
        **data,
    }, room=room_id, include_self=False)

@socketio.on("whiteboard_clear")
def on_wb_clear(data):
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    emit("whiteboard_clear", {"user_id": info.get("user_id")}, room=room_id, include_self=False)

@socketio.on("whiteboard_sync_request")
def on_sync_req(data):
    """New user requests current whiteboard state."""
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    conn = get_db()
    wb = conn.execute("SELECT data FROM whiteboard_data WHERE room_id=?", (room_id,)).fetchone()
    conn.close()
    emit("whiteboard_sync", {"data": wb["data"] if wb else ""}, to=request.sid)

@socketio.on("whiteboard_save")
def on_wb_save(data):
    """Periodically save whiteboard state to DB."""
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    canvas  = data.get("data","")
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO whiteboard_data(room_id,data,updated_at) VALUES(?,?,datetime('now'))",
                 (room_id, canvas))
    conn.commit(); conn.close()

# ── File Sharing ──────────────────────────────────────────────────────────────
@socketio.on("share_file")
def on_file(data):
    info    = socket_users.get(request.sid, {})
    room_id = info.get("room_id","")
    user_id = info.get("user_id")
    name    = info.get("name","?")
    filename  = safe(data.get("filename","file"), 255)
    file_data = data.get("file_data","")   # base64
    file_type = safe(data.get("file_type",""), 100)
    file_size = data.get("file_size", 0)
    if not file_data or not room_id: return
    conn = get_db()
    row = conn.execute(
        "INSERT INTO shared_files(room_id,user_id,filename,file_size,file_type,file_data) VALUES(?,?,?,?,?,?) RETURNING id",
        (room_id, user_id, filename, file_size, file_type, file_data)
    ).fetchone()
    conn.commit(); conn.close()
    emit("file_shared", {
        "id":        row["id"],
        "user_id":   user_id,
        "user_name": name,
        "filename":  filename,
        "file_size": file_size,
        "file_type": file_type,
        "file_data": file_data,
        "created_at": datetime.datetime.utcnow().isoformat(),
    }, room=room_id)

# ── Reactions & Raise Hand ────────────────────────────────────────────────────
@socketio.on("reaction")
def on_reaction(data):
    info = socket_users.get(request.sid, {})
    emit("reaction", {
        "user_id": info.get("user_id"),
        "name":    info.get("name"),
        "emoji":   data.get("emoji","👍"),
    }, room=info.get("room_id",""), include_self=False)

@socketio.on("raise_hand")
def on_raise_hand(data):
    info = socket_users.get(request.sid, {})
    emit("raise_hand", {
        "user_id": info.get("user_id"),
        "name":    info.get("name"),
        "raised":  data.get("raised", True),
    }, room=info.get("room_id",""))

# ── Serve Frontend ────────────────────────────────────────────────────────────
@app.route("/", defaults={"path":""})
@app.route("/<path:path>")
def serve(path):
    fp = os.path.join(app.static_folder, path)
    if path and os.path.exists(fp): return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")

# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print("\n" + "="*55)
    print("  🎥  MeetPro — Real-Time Communication App")
    print("  🌐  http://localhost:5003")
    print("  ⚡  WebSockets (Socket.IO) enabled")
    print("="*55)
    print("  Demo Accounts (password: Demo@123)")
    print("  alice@demo.com  |  bob@demo.com")
    print("  carol@demo.com  |  david@demo.com")
    print("="*55+"\n")
    socketio.run(app, debug=True, port=5003, host="0.0.0.0", allow_unsafe_werkzeug=True)
