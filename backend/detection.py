"""
detection.py
------------
Core detection engine — wraps OpenCV + MediaPipe and maintains
all frame-level state (counters, alert flags, current status).

Architecture: DetectionEngine is a singleton-style class.
The Flask app creates one instance at startup and calls
`process_frame()` on each camera frame.
"""

import cv2
import mediapipe as mp
import numpy as np
import time
import threading

from utils import (
    average_ear,
    compute_mar,
    estimate_head_yaw,
    compute_attention_score,
    LEFT_EYE_IDX,
    RIGHT_EYE_IDX,
)

# ---------------------------------------------------------------------------
# Tunable thresholds — adjust these for your environment / face
# ---------------------------------------------------------------------------
EAR_THRESHOLD    = 0.22   # below this → eye considered closed
MAR_THRESHOLD    = 0.60   # above this → mouth open (yawn)
YAW_THRESHOLD    = 0.20   # beyond ±this → looking away
DROWSY_FRAMES    = 20     # consecutive frames of low EAR before DROWSY alert
INATTENTION_SECS = 2.0    # seconds of high yaw before INATTENTIVE alert
LOG_INTERVAL     = 3.0    # seconds between database log writes


class DetectionEngine:
    """
    Manages the webcam capture loop, MediaPipe inference,
    state tracking, and frame annotation.

    Public interface:
        start()            — open camera, begin background thread
        stop()             — release camera, stop thread
        get_jpeg_frame()   — returns the latest annotated JPEG bytes
        get_status()       — returns current status dict
    """

    def __init__(self, camera_index: int = 0):
        self.camera_index   = camera_index
        self._cap           = None
        self._running       = False
        self._thread        = None
        self._lock          = threading.Lock()

        # Latest annotated frame as JPEG bytes
        self._frame_bytes   = b""

        # --- detection state ---
        self.status          = "no_face"   # focused | drowsy | inattentive | no_face
        self.ear             = 0.0
        self.mar             = 0.0
        self.yaw             = 0.0
        self.attention_score = 100
        self.alert           = False       # True when an alert is active

        # Frame counters / timers
        self._drowsy_counter      = 0     # consecutive low-EAR frames
        self._inattention_start   = None  # timestamp when yaw went high
        self._last_log_time       = 0.0

        # Callback so Flask can log to DB without a circular import
        self._log_callback = None

        # MediaPipe FaceMesh — initialise once
        self._mp_face    = mp.solutions.face_mesh
        self._face_mesh  = self._mp_face.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._mp_draw    = mp.solutions.drawing_utils
        self._draw_spec  = self._mp_draw.DrawingSpec(
            color=(0, 255, 100), thickness=1, circle_radius=1
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def set_log_callback(self, callback):
        """Register a function(status, ear, score) that writes to DB."""
        self._log_callback = callback

    def start(self):
        """Open camera and start the background processing thread."""
        self._cap = cv2.VideoCapture(self.camera_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera {self.camera_index}")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self._running = True
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop processing and release camera resources."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
        self._face_mesh.close()

    # ------------------------------------------------------------------
    # Main processing loop (runs in background thread)
    # ------------------------------------------------------------------

    def _loop(self):
        while self._running:
            ret, frame = self._cap.read()
            if not ret:
                time.sleep(0.05)
                continue

            frame = cv2.flip(frame, 1)          # mirror for natural selfie view
            annotated = self._process(frame)

            # Encode to JPEG for streaming
            ok, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                with self._lock:
                    self._frame_bytes = buf.tobytes()

    # ------------------------------------------------------------------
    # Per-frame processing
    # ------------------------------------------------------------------

    def _process(self, frame: np.ndarray) -> np.ndarray:
        """
        Run MediaPipe on `frame`, update all state variables,
        draw annotations, return the annotated frame.
        """
        h, w = frame.shape[:2]
        rgb  = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self._face_mesh.process(rgb)

        if not results.multi_face_landmarks:
            # No face detected — reset state
            self._reset_counters()
            self.status = "no_face"
            self.alert  = False
            self._draw_status_banner(frame, "No face detected", (100, 100, 100))
            return frame

        face_lm = results.multi_face_landmarks[0].landmark

        # --- Compute metrics ---
        self.ear = average_ear(face_lm, w, h)
        self.mar = compute_mar(face_lm, w, h)
        self.yaw = estimate_head_yaw(face_lm, w, h)
        self.attention_score = compute_attention_score(self.ear, self.yaw)

        # --- State machine ---
        status, alert = self._update_state()
        self.status = status
        self.alert  = alert

        # --- Annotate frame ---
        self._draw_landmarks(frame, results.multi_face_landmarks[0], w, h)
        self._draw_eye_boxes(frame, face_lm, w, h)
        self._draw_metrics_hud(frame)
        self._draw_status_banner(frame, status, self._status_color(status))
        if alert:
            self._draw_alert_overlay(frame)

        # --- Throttled database logging ---
        now = time.time()
        if now - self._last_log_time >= LOG_INTERVAL and self._log_callback:
            self._log_callback(status, round(self.ear, 3), self.attention_score)
            self._last_log_time = now

        return frame

    # ------------------------------------------------------------------
    # State machine
    # ------------------------------------------------------------------

    def _update_state(self) -> tuple[str, bool]:
        """
        Apply thresholds and counters to decide current state.
        Returns (status_string, alert_bool).
        """
        alert = False

        # ---- Drowsiness (EAR-based) ----
        if self.ear < EAR_THRESHOLD:
            self._drowsy_counter += 1
        else:
            self._drowsy_counter = max(0, self._drowsy_counter - 2)  # decay slowly

        if self._drowsy_counter >= DROWSY_FRAMES:
            return "drowsy", True

        # ---- Inattention (yaw-based) ----
        if abs(self.yaw) > YAW_THRESHOLD:
            if self._inattention_start is None:
                self._inattention_start = time.time()
            elif time.time() - self._inattention_start >= INATTENTION_SECS:
                return "inattentive", True
        else:
            self._inattention_start = None  # reset timer when user looks back

        # ---- Focused ----
        return "focused", False

    def _reset_counters(self):
        self._drowsy_counter    = 0
        self._inattention_start = None

    # ------------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------------

    def _draw_landmarks(self, frame, face_landmarks, w, h):
        """Draw the full face mesh in a subtle green."""
        self._mp_draw.draw_landmarks(
            frame,
            face_landmarks,
            self._mp_face.FACEMESH_CONTOURS,
            landmark_drawing_spec=None,
            connection_drawing_spec=self._mp_draw.DrawingSpec(
                color=(0, 200, 80), thickness=1, circle_radius=0
            ),
        )

    def _draw_eye_boxes(self, frame, landmarks, w, h):
        """Draw bounding boxes around each eye region."""
        for idx_set in [LEFT_EYE_IDX, RIGHT_EYE_IDX]:
            pts = np.array(
                [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in idx_set]
            )
            x, y, bw, bh = cv2.boundingRect(pts)
            pad = 6
            color = (0, 255, 0) if self.ear >= EAR_THRESHOLD else (0, 0, 255)
            cv2.rectangle(frame, (x - pad, y - pad), (x + bw + pad, y + bh + pad), color, 1)

    def _draw_metrics_hud(self, frame):
        """Overlay EAR, MAR, yaw, and attention score in top-left corner."""
        hud_lines = [
            f"EAR : {self.ear:.3f}",
            f"MAR : {self.mar:.3f}",
            f"Yaw : {self.yaw:+.3f}",
            f"Score: {self.attention_score}",
        ]
        for i, line in enumerate(hud_lines):
            cv2.putText(
                frame, line, (10, 24 + i * 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 255, 200), 1, cv2.LINE_AA
            )

    def _draw_status_banner(self, frame, status: str, color: tuple):
        """Draw a filled banner at the bottom of the frame."""
        h, w = frame.shape[:2]
        label = status.upper().replace("_", " ")
        cv2.rectangle(frame, (0, h - 42), (w, h), color, -1)
        cv2.putText(
            frame, label, (w // 2 - len(label) * 6, h - 12),
            cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2, cv2.LINE_AA
        )

    def _draw_alert_overlay(self, frame):
        """Flash a red border when an alert is active."""
        h, w = frame.shape[:2]
        thickness = 8
        cv2.rectangle(frame, (0, 0), (w, h), (0, 0, 220), thickness)
        cv2.putText(
            frame, "! ALERT !", (w // 2 - 60, 36),
            cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3, cv2.LINE_AA
        )

    @staticmethod
    def _status_color(status: str) -> tuple:
        return {
            "focused":     (20, 160, 30),
            "drowsy":      (0,  30,  200),
            "inattentive": (20, 130, 200),
            "no_face":     (80, 80,  80),
        }.get(status, (80, 80, 80))

    # ------------------------------------------------------------------
    # Public getters (called from Flask routes)
    # ------------------------------------------------------------------

    def get_jpeg_frame(self) -> bytes:
        """Return the latest annotated frame as JPEG bytes (thread-safe)."""
        with self._lock:
            return self._frame_bytes

    def get_status(self) -> dict:
        """Return current detection state as a serialisable dict."""
        return {
            "status":          self.status,
            "alert":           self.alert,
            "ear":             round(self.ear, 3),
            "mar":             round(self.mar, 3),
            "yaw":             round(self.yaw, 3),
            "attention_score": self.attention_score,
        }
