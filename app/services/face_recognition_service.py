"""
Face Recognition Service - Face embedding extraction and verification.
Uses MediaPipe for face detection and landmark-based feature embeddings.
No heavy C++ dependencies (no insightface, no dlib).
"""

import io
import logging
import numpy as np
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.6

# Lazy-loaded globals
_face_detector = None


def get_face_detector():
    """Lazy-load MediaPipe face detection."""
    global _face_detector
    if _face_detector is None:
        import mediapipe as mp
        _face_detector = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=2,
            refine_landmarks=True,
            min_detection_confidence=0.5,
        )
        logger.info("MediaPipe FaceMesh loaded successfully.")
    return _face_detector


def _extract_landmark_features(landmarks, img_shape) -> np.ndarray:
    """
    Extract a feature vector from 468 face landmarks.
    Normalizes landmarks relative to face bounding box, then computes
    distances and angles between key landmark pairs for a robust embedding.
    """
    h, w = img_shape[:2]
    points = np.array([[lm.x * w, lm.y * h, lm.z * w] for lm in landmarks])

    # Normalize to face bounding box
    min_pt = points.min(axis=0)
    max_pt = points.max(axis=0)
    extent = max_pt - min_pt
    extent[extent == 0] = 1
    normalized = (points - min_pt) / extent

    # Key landmark indices
    key_indices = [
        33, 133, 160, 144, 153, 154, 155, 157, 158, 159,
        362, 263, 387, 373, 380, 381, 382, 384, 385, 386,
        1, 2, 4, 5, 6, 19, 94, 168,
        0, 11, 12, 13, 14, 15, 16, 17, 37, 39, 40, 61, 78, 80, 81, 82,
        146, 178, 181, 185, 191, 267, 269, 270, 291, 308, 310, 311, 312,
        10, 21, 54, 58, 67, 93, 103, 109, 132, 136, 148, 149, 150, 152,
        46, 52, 53, 55, 65, 66, 70, 105, 107, 276, 282, 283, 285, 295, 296, 300, 334, 336,
        234, 454, 227, 447, 356, 127,
    ]
    valid_indices = [i for i in key_indices if i < len(normalized)]
    key_points = normalized[valid_indices]
    pos_features = key_points.flatten()

    # Pairwise distances
    dist_pairs = [
        (33, 133), (362, 263), (33, 362), (1, 152), (10, 152),
        (61, 291), (0, 17), (33, 61), (263, 291), (1, 4),
        (168, 6), (54, 284),
    ]
    distances = []
    for i, j in dist_pairs:
        if i < len(normalized) and j < len(normalized):
            distances.append(np.linalg.norm(normalized[i] - normalized[j]))
    dist_features = np.array(distances)

    # Angles between key triangles
    angle_triples = [(33, 1, 263), (61, 1, 291), (33, 152, 263), (10, 1, 152)]
    angles = []
    for a, b, c in angle_triples:
        if a < len(normalized) and b < len(normalized) and c < len(normalized):
            v1 = normalized[a] - normalized[b]
            v2 = normalized[c] - normalized[b]
            cos_angle = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-8)
            angles.append(cos_angle)
    angle_features = np.array(angles)

    embedding = np.concatenate([pos_features, dist_features, angle_features])
    norm = np.linalg.norm(embedding)
    if norm > 0:
        embedding = embedding / norm
    return embedding


def extract_embedding_from_bytes(image_bytes: bytes) -> List[float]:
    """
    Extract a face embedding from raw image bytes using MediaPipe.
    Raises ValueError if no face or multiple faces detected.
    """
    import cv2

    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if img is None:
        raise ValueError("Invalid image data — could not decode")

    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    detector = get_face_detector()
    results = detector.process(rgb)

    if not results.multi_face_landmarks:
        raise ValueError("No face detected in the image")
    if len(results.multi_face_landmarks) > 1:
        raise ValueError("Multiple faces detected — please provide a photo with exactly one face")

    landmarks = results.multi_face_landmarks[0].landmark
    embedding = _extract_landmark_features(landmarks, img.shape)
    return embedding.tolist()


def verify_face(live_embedding: List[float], stored_embedding: List[float]) -> Dict:
    """
    Compare a live face embedding against a stored embedding.
    Returns match status, confidence, and similarity score.
    """
    live = np.array(live_embedding)
    stored = np.array(stored_embedding)

    # Cosine similarity
    similarity = float(np.dot(live, stored) / (np.linalg.norm(live) * np.linalg.norm(stored)))
    confidence = round(similarity * 100, 2)
    similarity = round(similarity, 3)

    if similarity >= SIMILARITY_THRESHOLD:
        return {
            "status": "MATCH",
            "verified": True,
            "confidence_percent": confidence,
            "similarity_score": similarity,
            "message": "Face verified: Same person",
        }
    else:
        return {
            "status": "NO_MATCH",
            "verified": False,
            "confidence_percent": confidence,
            "similarity_score": similarity,
            "message": "Face verification failed: Different person",
        }


def find_best_match(live_embedding: List[float], candidates: List[Dict]) -> Optional[Dict]:
    """
    Search through a list of candidate documents (each with 'face_embedding' field)
    and return the best match above threshold, or None.
    Each candidate dict should have: _id, user_id, first_name, last_name, face_embedding, etc.
    """
    live = np.array(live_embedding)
    best_match = None
    best_score = -1.0

    for candidate in candidates:
        stored = np.array(candidate.get("face_embedding", []))
        if stored.size == 0:
            continue

        similarity = float(np.dot(live, stored) / (np.linalg.norm(live) * np.linalg.norm(stored)))

        if similarity > best_score:
            best_score = similarity
            best_match = candidate

    if best_match and best_score >= SIMILARITY_THRESHOLD:
        return {
            "matched": True,
            "user_id": best_match.get("user_id"),
            "registration_id": str(best_match.get("_id", "")),
            "first_name": best_match.get("first_name", ""),
            "last_name": best_match.get("last_name", ""),
            "email": best_match.get("email", ""),
            "ticket_tier": best_match.get("ticket_tier", ""),
            "confidence_percent": round(best_score * 100, 2),
            "similarity_score": round(best_score, 3),
        }
    else:
        return {
            "matched": False,
            "confidence_percent": round(best_score * 100, 2) if best_score > 0 else 0,
            "similarity_score": round(best_score, 3) if best_score > 0 else 0,
            "message": "No matching face found in the database",
        }
