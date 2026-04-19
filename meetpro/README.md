# 🎥 MeetPro — Real-Time Communication App

Video conferencing + collaboration tool built with **WebRTC + Socket.IO + Flask**.

---

## ⚡ Run in 3 Steps

```bash
cd meetpro/backend
pip install -r requirements.txt
python app.py
# Open: http://localhost:5003
```

---

## 🔐 Demo Accounts (password: `Demo@123`)

| Name | Email |
|------|-------|
| Alice Johnson | alice@demo.com |
| Bob Smith | bob@demo.com |
| Carol White | carol@demo.com |
| David Lee | david@demo.com |

---

## ✨ All Features Implemented

| Feature | Technology |
|---------|-----------|
| 🎥 Multi-user Video Calling | WebRTC (RTCPeerConnection) |
| 🖥️ Screen Sharing | `getDisplayMedia()` API |
| 💬 Real-time Chat | Socket.IO WebSockets |
| 🎨 Collaborative Whiteboard | Canvas API + Socket.IO |
| 📁 File Sharing | Base64 + Socket.IO |
| 🔒 Data Encryption | DTLS (WebRTC built-in) + JWT |
| 👤 User Authentication | bcrypt + JWT tokens |
| ✋ Raise Hand | Socket.IO events |
| 😀 Reactions | Animated emoji overlays |
| 🔗 Room Codes | Unique ABC-DEF-GHI format |
| 🔑 Password-protected rooms | bcrypt hashed |
| ⏱️ Meeting timer | Live duration display |

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python Flask + Flask-SocketIO |
| **Real-time** | Socket.IO (WebSockets) |
| **Video/Audio** | WebRTC (browser native) |
| **Database** | SQLite |
| **Auth** | JWT + bcrypt |
| **Frontend** | Vanilla JS (no framework) |

---

## 📡 API Endpoints

```
POST /api/auth/register     Register
POST /api/auth/login        Login
GET  /api/auth/me           Current user
POST /api/rooms             Create meeting room
GET  /api/rooms/:id         Get room info
POST /api/rooms/:id/verify  Verify room password
GET  /api/rooms/:id/messages   Chat history
GET  /api/rooms/:id/files   Shared files list
GET  /api/rooms/:id/files/:fid  Download file
```

## ⚡ Socket.IO Events

### Client → Server
| Event | Description |
|-------|-------------|
| `join_room` | Join a meeting |
| `leave_room_manual` | Leave meeting |
| `webrtc_offer` | WebRTC offer (signaling) |
| `webrtc_answer` | WebRTC answer |
| `webrtc_ice` | ICE candidate exchange |
| `media_state` | Camera/mic/screen toggle |
| `chat_message` | Send chat message |
| `whiteboard_draw` | Draw on whiteboard |
| `whiteboard_clear` | Clear whiteboard |
| `whiteboard_sync_request` | Get current board state |
| `whiteboard_save` | Persist board to DB |
| `share_file` | Share a file (base64) |
| `reaction` | Send emoji reaction |
| `raise_hand` | Raise/lower hand |

### Server → Client
| Event | Description |
|-------|-------------|
| `room_joined` | Joined successfully, existing participants list |
| `user_joined` | New user joined |
| `user_left` | User left |
| `participants_update` | Updated participant list |
| `webrtc_offer/answer/ice` | Relayed WebRTC signaling |
| `media_state_update` | User's media state changed |
| `chat_message` | New chat message |
| `whiteboard_draw/clear/sync` | Whiteboard events |
| `file_shared` | New file shared |
| `reaction` | Emoji reaction |
| `raise_hand` | Hand raised/lowered |

---

## 🔒 Security Implementation

- **JWT Authentication** — 30-day tokens for API access
- **bcrypt** — Password hashing with auto salt
- **WebRTC DTLS** — Built-in media encryption (SRTP)
- **Room Passwords** — bcrypt hashed room protection
- **Input Sanitization** — All inputs sanitized server-side

---

## ⌨️ Keyboard Shortcuts (In Meeting)

| Key | Action |
|-----|--------|
| `M` | Toggle microphone |
| `V` | Toggle camera |
| `S` | Toggle screen share |
| `B` | Toggle whiteboard |
| `Esc` | Leave meeting |

---

## 🚀 Production Deployment

```bash
# Install production WSGI server
pip install gunicorn gevent

# Run with gevent workers (required for WebSockets)
gunicorn --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker \
         -w 1 -b 0.0.0.0:5003 app:app

# For SSL (required for camera in production)
# Use nginx + certbot for HTTPS
```

> **Note**: WebRTC camera/mic access requires HTTPS in production.
> Local development works on HTTP.
