# DrowsyGuard — Real-Time Drowsiness & Attention Detection System

A production-ready, real-time drowsiness and attention detection system built with Python, Flask, OpenCV, and MediaPipe. Detects eye closure (drowsiness) and head-pose deviation (inattention) via webcam, triggers audio/visual alerts, logs all events to SQLite, and displays analytics on a dashboard.

---

## Features

- **Real-time webcam stream** — processed and annotated at ~30 FPS
- **Drowsiness detection** — Eye Aspect Ratio (EAR) with configurable threshold and frame counter
- **Yawn detection** — Mouth Aspect Ratio (MAR) computed live
- **Inattention detection** — Head yaw estimation flags looking-away events
- **Attention score (0–100)** — Combined EAR + yaw score displayed as an animated ring
- **Audio + visual alerts** — Red border overlay and alert banner with sound
- **SQLite logging** — Every state change is persisted with timestamp, EAR, and attention score
- **Analytics dashboard** — Doughnut, line, and bar charts via Chart.js
- **Session summary** — Live counters for drowsy and inattentive events
- **Dismiss / reset** — Single-click alert dismissal via REST endpoint
- **Modular codebase** — Clean separation: `utils.py` (math), `detection.py` (engine), `database.py` (storage), `app.py` (API)

---

## Project Structure

```
drowsy-detect/
├── backend/
│   ├── app.py          # Flask app + API routes
│   ├── detection.py    # DetectionEngine: OpenCV + MediaPipe pipeline
│   ├── utils.py        # EAR / MAR / yaw / score pure functions
│   └── database.py     # SQLite init, log_event, get_summary
├── frontend/
│   ├── index.html      # Live monitor page
│   ├── dashboard.html  # Analytics dashboard
│   ├── style.css       # Shared dark-theme stylesheet
│   └── script.js       # Live monitor JS (polling, UI updates)
├── static/
│   └── alert.mp3       # Alert beep sound
├── requirements.txt
└── README.md
```

---

## Installation

### Prerequisites
- Python 3.10 or higher
- A working webcam
- pip (comes with Python)

### Steps

```bash
# 1. Clone or download the project
git clone https://github.com/yourname/drowsy-detect.git
cd drowsy-detect

# 2. Create and activate a virtual environment
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## How to Run

```bash
# From the project root
python backend/app.py
```

Then open your browser:

| Page | URL |
|------|-----|
| Live Monitor | http://127.0.0.1:5000/ |
| Dashboard | http://127.0.0.1:5000/dashboard |

Press **Ctrl+C** to stop the server.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Live monitor HTML page |
| GET | `/dashboard` | Analytics dashboard HTML page |
| GET | `/video_feed` | MJPEG webcam stream |
| GET | `/status` | JSON: current EAR, yaw, status, alert flag, attention score |
| GET | `/logs` | JSON: last 200 logged events |
| GET | `/summary` | JSON: aggregated stats + last 50 events for charts |
| POST | `/reset` | Dismiss current alert, reset drowsy counter |

### Example `/status` response

```json
{
  "status": "focused",
  "alert": false,
  "ear": 0.312,
  "mar": 0.185,
  "yaw": -0.042,
  "attention_score": 97
}
```

---

## Configuration

Thresholds are defined at the top of `backend/detection.py`:

| Constant | Default | Description |
|----------|---------|-------------|
| `EAR_THRESHOLD` | `0.22` | EAR below this = eye considered closed |
| `MAR_THRESHOLD` | `0.60` | MAR above this = yawn detected |
| `YAW_THRESHOLD` | `0.20` | Yaw magnitude above this = looking away |
| `DROWSY_FRAMES` | `20` | Consecutive frames of low EAR before DROWSY alert (~1 s) |
| `INATTENTION_SECS` | `2.0` | Seconds of high yaw before INATTENTIVE alert |
| `LOG_INTERVAL` | `3.0` | Seconds between database writes |

Adjust these to suit your lighting, glasses, and face geometry.

---

## How It Works

```
Webcam Frame
    │
    ▼
MediaPipe FaceMesh (468 landmarks)
    │
    ├─→ EAR (Eye Aspect Ratio)
    │       If EAR < 0.22 for 20+ frames → DROWSY
    │
    ├─→ MAR (Mouth Aspect Ratio)
    │       If MAR > 0.60 → Yawn (displayed in HUD)
    │
    ├─→ Head Yaw (nose vs eye midpoint offset)
    │       If |yaw| > 0.20 for 2+ seconds → INATTENTIVE
    │
    └─→ Attention Score (0–100)
            Combines EAR penalty + yaw penalty
```

Events are logged to `backend/logs.db` (SQLite) every 3 seconds and visualised on the dashboard.

---

## Screenshots

### Live Monitor
```
┌─────────────────────────────┐  ┌──────────────────┐
│                             │  │  Status: FOCUSED  │
│   [Webcam feed with        │  │  Score ring: 94   │
│    landmark mesh overlay]  │  ├──────────────────┤
│                             │  │  EAR: 0.312      │
│   [FOCUSED banner]         │  │  MAR: 0.185      │
└─────────────────────────────┘  │  Yaw: +0.021     │
                                  └──────────────────┘
```

### Dashboard
```
┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│ 142      │ │ 120      │ │ 14       │ │ 8        │
│ Total    │ │ Focused  │ │ Drowsy   │ │ Inattent │
└──────────┘ └──────────┘ └──────────┘ └──────────┘

[Doughnut chart]  [Attention score line chart]
[Status timeline bar chart — last 50 events]
[Full log table with status pills]
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `Cannot open camera 0` | Try `camera_index=1` or `2` in `app.py` |
| EAR always low (glasses) | Increase `EAR_THRESHOLD` to `0.18` |
| Too many false alerts | Increase `DROWSY_FRAMES` to `30` |
| `ModuleNotFoundError` | Ensure venv is activated and `pip install -r requirements.txt` ran |
| Alert sound not playing | Browser autoplay policy — click the page first |

---

## Future Improvements

- [ ] **Multi-person detection** — extend to `max_num_faces=5`
- [ ] **Night mode / IR camera** support
- [ ] **Gaze tracking** — precise screen-quadrant attention (requires gaze model)
- [ ] **Session export** — download CSV / PDF report
- [ ] **WebSocket push** — replace polling with real-time server events
- [ ] **Mobile app** — expose REST API to a React Native / Flutter client
- [ ] **CNN classifier** — replace rule-based EAR with a trained eye-state model
- [ ] **Email / SMS alerts** — notify a supervisor on repeated drowsiness
- [ ] **Docker** packaging for easy deployment

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `flask` | Web server & API |
| `opencv-python` | Camera capture & image processing |
| `mediapipe` | Face mesh landmark detection |
| `numpy` | Array operations |
| `scipy` | Euclidean distance for EAR/MAR |

Frontend: vanilla JS + Chart.js (CDN) — no build step required.

---

## License

MIT — free to use, modify, and distribute.
