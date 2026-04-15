"""
app.py
------
Flask application entry point.

Routes:
  GET  /                  → serve index.html (live feed + status)
  GET  /dashboard         → serve dashboard.html (analytics)
  GET  /video_feed        → multipart MJPEG stream
  GET  /status            → JSON: current detection state
  GET  /logs              → JSON: recent log rows
  GET  /summary           → JSON: aggregated dashboard stats
  POST /reset             → clear alert state (called by frontend)
"""

import os
import sys
import time

from flask import Flask, Response, jsonify, send_from_directory

# Make backend imports work when running as `python backend/app.py`
sys.path.insert(0, os.path.dirname(__file__))

from detection import DetectionEngine
from database  import init_db, log_event, get_all_logs, get_summary

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")
STATIC_DIR   = os.path.join(os.path.dirname(__file__), "..", "static")

app = Flask(
    __name__,
    static_folder=STATIC_DIR,
    static_url_path="/static",
)

# Initialise database (creates tables if they don't exist)
init_db()

# Create and start the detection engine
engine = DetectionEngine(camera_index=0)

def _db_log(status: str, ear: float, score: int):
    """Callback passed to the engine for throttled logging."""
    log_event(status, ear_value=ear, attention_score=score)

engine.set_log_callback(_db_log)
engine.start()


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Serve the main monitoring page."""
    return send_from_directory(FRONTEND_DIR, "index1.html")


@app.route("/dashboard")
def dashboard():
    """Serve the analytics dashboard page."""
    return send_from_directory(FRONTEND_DIR, "dashboard1.html")


@app.route("/<path:filename>")
def frontend_static(filename):
    """Serve CSS / JS / other frontend files."""
    return send_from_directory(FRONTEND_DIR, filename)


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

def generate_frames():
    """
    Generator that yields MJPEG frames for the /video_feed endpoint.
    Uses multipart/x-mixed-replace so browsers render a live stream.
    """
    while True:
        frame_bytes = engine.get_jpeg_frame()
        if frame_bytes:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + frame_bytes
                + b"\r\n"
            )
        time.sleep(0.033)   # ~30 fps max


@app.route("/video_feed")
def video_feed():
    """MJPEG video stream endpoint."""
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/status")
def status():
    """
    Return current detection state as JSON.
    Polled by the frontend every second.
    """
    return jsonify(engine.get_status())


@app.route("/logs")
def logs():
    """Return recent log entries (newest first, max 200)."""
    return jsonify(get_all_logs(limit=200))


@app.route("/summary")
def summary():
    """Return aggregated stats for the dashboard."""
    return jsonify(get_summary())


@app.route("/reset", methods=["POST"])
def reset_alert():
    """
    Manually dismiss an alert.
    The engine resets its drowsy counter so it needs fresh frames
    before re-triggering.
    """
    engine._drowsy_counter  = 0
    engine._inattention_start = None
    engine.alert = False
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("\n  Drowsiness Detection System")
    print("  ============================")
    print("  Live feed  →  http://127.0.0.1:5000/")
    print("  Dashboard  →  http://127.0.0.1:5000/dashboard")
    print("  Press Ctrl+C to stop.\n")
    try:
        app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
    finally:
        engine.stop()
