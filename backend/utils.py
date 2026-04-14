"""
utils.py
--------
Pure geometric utility functions.
No side effects — every function takes numbers in, returns numbers out.
Kept separate so they can be unit-tested independently of the camera pipeline.
"""

import math
import numpy as np


# ---------------------------------------------------------------------------
# Landmark index sets (MediaPipe 468-point FaceMesh)
# ---------------------------------------------------------------------------

# Left eye  — 6 boundary points (top-left, top, top-right, bottom-right, bottom, bottom-left)
LEFT_EYE_IDX  = [362, 385, 387, 263, 373, 380]
# Right eye — same layout, mirrored
RIGHT_EYE_IDX = [33,  160, 158, 133, 153, 144]

# Mouth — 6 boundary points for MAR (yawn detection)
MOUTH_IDX = [61, 39, 0, 269, 291, 405]

# Nose tip and face-edge landmarks used for head-pose estimation
NOSE_TIP        = 1
CHIN            = 152
LEFT_EYE_LEFT   = 33
RIGHT_EYE_RIGHT = 263
LEFT_MOUTH      = 61
RIGHT_MOUTH     = 291


# ---------------------------------------------------------------------------
# Eye Aspect Ratio (EAR)
# ---------------------------------------------------------------------------

def euclidean(p1: tuple, p2: tuple) -> float:
    """Return 2-D Euclidean distance between two (x, y) tuples."""
    return math.sqrt((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2)


def compute_ear(landmarks, eye_indices: list, img_w: int, img_h: int) -> float:
    """
    Compute the Eye Aspect Ratio for one eye.

    EAR = (||p1-p5|| + ||p2-p4||) / (2 * ||p0-p3||)
    where p0..p5 are the 6 eye boundary landmarks in order.

    A fully open eye gives EAR ≈ 0.25–0.35.
    A closed eye gives EAR ≈ 0.10 or below.

    Args:
        landmarks    : mediapipe landmark list (face_landmarks.landmark)
        eye_indices  : list of 6 landmark indices
        img_w, img_h : frame dimensions for de-normalising coordinates

    Returns:
        EAR as a float, or 0.0 on error.
    """
    try:
        pts = [
            (int(landmarks[i].x * img_w), int(landmarks[i].y * img_h))
            for i in eye_indices
        ]
        # Vertical distances
        A = euclidean(pts[1], pts[5])
        B = euclidean(pts[2], pts[4])
        # Horizontal distance
        C = euclidean(pts[0], pts[3])
        if C == 0:
            return 0.0
        return (A + B) / (2.0 * C)
    except Exception:
        return 0.0


def average_ear(landmarks, img_w: int, img_h: int) -> float:
    """Return the mean EAR across both eyes."""
    left  = compute_ear(landmarks, LEFT_EYE_IDX,  img_w, img_h)
    right = compute_ear(landmarks, RIGHT_EYE_IDX, img_w, img_h)
    return (left + right) / 2.0


# ---------------------------------------------------------------------------
# Mouth Aspect Ratio (MAR) — yawn detection
# ---------------------------------------------------------------------------

def compute_mar(landmarks, img_w: int, img_h: int) -> float:
    """
    Compute Mouth Aspect Ratio similarly to EAR.
    MAR > 0.6 typically indicates a yawn.
    """
    try:
        pts = [
            (int(landmarks[i].x * img_w), int(landmarks[i].y * img_h))
            for i in MOUTH_IDX
        ]
        A = euclidean(pts[1], pts[5])
        B = euclidean(pts[2], pts[4])
        C = euclidean(pts[0], pts[3])
        if C == 0:
            return 0.0
        return (A + B) / (2.0 * C)
    except Exception:
        return 0.0


# ---------------------------------------------------------------------------
# Head pose — yaw estimation (looking left/right)
# ---------------------------------------------------------------------------

def estimate_head_yaw(landmarks, img_w: int, img_h: int) -> float:
    """
    Estimate horizontal head rotation (yaw) using the horizontal
    offset between nose tip and the midpoint of the eye line.

    Returns a value roughly in [-1, 1]:
        0   → facing straight at camera
        > 0 → turned right
        < 0 → turned left

    Threshold of ±0.15 works well for 'looking away' detection.
    """
    try:
        def pt(idx):
            lm = landmarks[idx]
            return (lm.x * img_w, lm.y * img_h)

        nose      = pt(NOSE_TIP)
        left_eye  = pt(LEFT_EYE_LEFT)
        right_eye = pt(RIGHT_EYE_RIGHT)

        eye_mid_x = (left_eye[0] + right_eye[0]) / 2.0
        eye_span  = abs(right_eye[0] - left_eye[0])

        if eye_span == 0:
            return 0.0

        # Normalise offset by eye span so it's scale-independent
        yaw = (nose[0] - eye_mid_x) / eye_span
        return round(yaw, 3)
    except Exception:
        return 0.0


# ---------------------------------------------------------------------------
# Attention score (0–100)
# ---------------------------------------------------------------------------

def compute_attention_score(
    ear: float,
    yaw: float,
    ear_thresh: float = 0.22,
    yaw_thresh: float = 0.20,
) -> int:
    """
    Combine EAR and yaw into a single 0-100 attention score.

    Logic:
      - Start at 100.
      - Penalise proportionally when EAR drops below threshold (eyes closing).
      - Penalise proportionally when |yaw| exceeds threshold (looking away).

    Returns an integer in [0, 100].
    """
    score = 100.0

    # Eye penalty — max 60 points deducted
    if ear < ear_thresh:
        eye_penalty = min(60.0, (ear_thresh - ear) / ear_thresh * 60.0)
        score -= eye_penalty

    # Yaw penalty — max 40 points deducted
    abs_yaw = abs(yaw)
    if abs_yaw > yaw_thresh:
        yaw_penalty = min(40.0, (abs_yaw - yaw_thresh) / yaw_thresh * 40.0)
        score -= yaw_penalty

    return max(0, min(100, int(score)))
