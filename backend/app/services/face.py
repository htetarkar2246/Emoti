import base64
import importlib
import json
import math
from dataclasses import dataclass


LEGACY_EMBEDDING_SIZE = 16
FACE_FEATURE_EMBEDDING_SIZE = 25
LEFT_MEAN_INDEX = 4
RIGHT_MEAN_INDEX = 5
CASCADE_FILES = (
    "haarcascade_frontalface_default.xml",
    "haarcascade_frontalface_alt.xml",
    "haarcascade_frontalface_alt2.xml",
    "haarcascade_profileface.xml",
)


@dataclass
class FaceSample:
    legacy_embedding: list[float]
    enhanced_embedding: list[float]


def _normalize_embedding(values: list[float]) -> list[float]:
    clipped = [max(0.0, float(value)) for value in values]
    total = sum(clipped)
    if total <= 0:
        return []
    return [value / total for value in clipped]


def _smooth_embedding(values: list[float]) -> list[float]:
    if not values:
        return []
    if len(values) == 1:
        return values[:]
    smoothed: list[float] = []
    for index, value in enumerate(values):
        left = values[index - 1] if index > 0 else value
        right = values[index + 1] if index < len(values) - 1 else value
        smoothed.append((left * 0.25) + (value * 0.5) + (right * 0.25))
    return smoothed


def _centered_embedding(values: list[float]) -> list[float]:
    if not values:
        return []
    mean = sum(values) / len(values)
    centered = [value - mean for value in values]
    norm = math.sqrt(sum(value * value for value in centered))
    if norm == 0:
        return []
    return [value / norm for value in centered]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(value * value for value in left))
    norm_right = math.sqrt(sum(value * value for value in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


def _mean_absolute_difference(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 1.0
    return sum(abs(a - b) for a, b in zip(left, right)) / len(left)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _parse_embedding(stored_embedding_json: str) -> list[float]:
    values = json.loads(stored_embedding_json)
    if not isinstance(values, list):
        return []
    try:
        return [float(value) for value in values]
    except (TypeError, ValueError):
        return []


def _cascades():
    cv2 = importlib.import_module("cv2")
    cascades = []
    for filename in CASCADE_FILES:
        classifier = cv2.CascadeClassifier(cv2.data.haarcascades + filename)
        if not classifier.empty():
            cascades.append(classifier)
    if not cascades:
        raise RuntimeError("OpenCV face cascade is unavailable")
    return cascades


def _decode_image(image_base64: str):
    cv2 = importlib.import_module("cv2")
    np = importlib.import_module("numpy")
    raw = image_base64.strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    image_bytes = base64.b64decode(raw, validate=True)
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ValueError("Unable to decode image")
    return image


def decode_image(image_base64: str):
    return _decode_image(image_base64)


def _extract_primary_face(image_base64: str):
    cv2 = importlib.import_module("cv2")
    image = _decode_image(image_base64)
    frame_height, frame_width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    min_face = max(24, min(frame_width, frame_height) // 12)

    best_face = None
    best_area = 0
    for cascade in _cascades():
        for scale_factor, min_neighbors in ((1.05, 3), (1.1, 4), (1.18, 5)):
            faces = cascade.detectMultiScale(
                gray,
                scaleFactor=scale_factor,
                minNeighbors=min_neighbors,
                minSize=(min_face, min_face),
            )
            for x, y, width, height in faces:
                area = int(width) * int(height)
                if area <= best_area:
                    continue
                best_face = (int(x), int(y), int(width), int(height))
                best_area = area

    if not best_face:
        return None

    x, y, width, height = best_face
    face_crop = image[y : y + height, x : x + width]
    if face_crop.size == 0:
        return None
    return face_crop


def _legacy_embedding_from_face(face_bgr) -> list[float]:
    cv2 = importlib.import_module("cv2")
    resized = cv2.resize(face_bgr, (64, 64), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    hist = cv2.calcHist([gray], [0], None, [LEGACY_EMBEDDING_SIZE], [0, 256]).flatten().astype(float)
    total = float(hist.sum())
    if total <= 0:
        return [0.0] * LEGACY_EMBEDDING_SIZE
    return [round(float(value / total), 6) for value in hist]


def _enhanced_embedding_from_face(face_bgr) -> list[float]:
    cv2 = importlib.import_module("cv2")
    resized = cv2.resize(face_bgr, (64, 64), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    hist = cv2.calcHist([gray], [0], None, [LEGACY_EMBEDDING_SIZE], [0, 256]).flatten().astype(float)
    total = float(hist.sum())
    if total <= 0:
        return [0.0] * FACE_FEATURE_EMBEDDING_SIZE

    normalized_hist = [round(float(value / total), 6) for value in hist]
    normalized_gray = gray.astype(float) / 255.0

    upper_half = normalized_gray[:32, :]
    lower_half = normalized_gray[32:, :]
    left_half = normalized_gray[:, :32]
    right_half = normalized_gray[:, 32:]
    center_patch = normalized_gray[16:48, 16:48]

    extras = [
        float(normalized_gray.mean()),
        float(normalized_gray.std()),
        float(upper_half.mean()),
        float(lower_half.mean()),
        float(left_half.mean()),
        float(right_half.mean()),
        float(upper_half.std()),
        float(lower_half.std()),
        float(center_patch.mean()),
    ]
    return normalized_hist + [round(_clamp(value, 0.0, 1.0), 6) for value in extras]


def extract_face_sample(image_base64: str) -> FaceSample | None:
    face_crop = _extract_primary_face(image_base64)
    if face_crop is None:
        return None
    return FaceSample(
        legacy_embedding=_legacy_embedding_from_face(face_crop),
        enhanced_embedding=_enhanced_embedding_from_face(face_crop),
    )


def _matches_legacy_profile(stored: list[float], probe_embedding: list[float], threshold: float) -> bool:
    raw_cosine = _cosine_similarity(stored, probe_embedding)
    normalized_stored = _normalize_embedding(stored)
    normalized_probe = _normalize_embedding(probe_embedding)
    smoothed_stored = _smooth_embedding(normalized_stored)
    smoothed_probe = _smooth_embedding(normalized_probe)
    normalized_cosine = _cosine_similarity(smoothed_stored, smoothed_probe)
    mean_abs_diff = _mean_absolute_difference(normalized_stored, normalized_probe)

    centered_stored = _centered_embedding(smoothed_stored)
    centered_probe = _centered_embedding(smoothed_probe)
    centered_cosine = _cosine_similarity(centered_stored, centered_probe) if centered_stored and centered_probe else 0.0

    if raw_cosine < max(threshold, 0.9):
        return False

    if mean_abs_diff > 0.02:
        return False

    if normalized_cosine >= max(0.84, threshold - 0.02):
        return True

    return raw_cosine >= max(0.92, threshold + 0.03) and centered_cosine >= max(0.82, threshold - 0.01)


def _matches_enhanced_profile(stored: list[float], probe_embedding: list[float], threshold: float) -> bool:
    stored_hist = _normalize_embedding(stored[:LEGACY_EMBEDDING_SIZE])
    probe_hist = _normalize_embedding(probe_embedding[:LEGACY_EMBEDDING_SIZE])
    hist_cosine = _cosine_similarity(stored_hist, probe_hist)
    hist_delta = _mean_absolute_difference(stored_hist, probe_hist)
    centered_hist_cosine = _cosine_similarity(
        _centered_embedding(_smooth_embedding(stored_hist)),
        _centered_embedding(_smooth_embedding(probe_hist)),
    )

    stored_extras = stored[LEGACY_EMBEDDING_SIZE:]
    probe_extras = probe_embedding[LEGACY_EMBEDDING_SIZE:]
    mirrored_probe_extras = probe_extras[:]
    if len(mirrored_probe_extras) > RIGHT_MEAN_INDEX:
        mirrored_probe_extras[LEFT_MEAN_INDEX], mirrored_probe_extras[RIGHT_MEAN_INDEX] = (
            mirrored_probe_extras[RIGHT_MEAN_INDEX],
            mirrored_probe_extras[LEFT_MEAN_INDEX],
        )
    extras_delta = min(
        _mean_absolute_difference(stored_extras, probe_extras),
        _mean_absolute_difference(stored_extras, mirrored_probe_extras),
    )
    extras_centered_cosine = max(
        _cosine_similarity(_centered_embedding(stored_extras), _centered_embedding(probe_extras)),
        _cosine_similarity(_centered_embedding(stored_extras), _centered_embedding(mirrored_probe_extras)),
    )
    overall_cosine = _cosine_similarity(stored, probe_embedding)
    overall_delta = _mean_absolute_difference(stored, probe_embedding)

    strong_hist_match = (
        hist_cosine >= max(threshold - 0.04, 0.82)
        and hist_delta <= 0.038
        and centered_hist_cosine >= max(threshold - 0.11, 0.71)
    )
    strong_feature_match = (
        overall_cosine >= max(threshold - 0.06, 0.8)
        and overall_delta <= 0.075
        and extras_centered_cosine >= 0.9
    )
    relaxed_feature_match = (
        overall_cosine >= max(threshold - 0.08, 0.78)
        and overall_delta <= 0.085
        and extras_centered_cosine >= 0.92
    )

    return (
        (strong_hist_match and strong_feature_match and extras_delta <= 0.12)
        or (strong_hist_match and relaxed_feature_match and extras_delta <= 0.08)
    )


def embeddings_match(stored_embedding_json: str, probe_embedding: list[float], threshold: float = 0.78) -> bool:
    stored = _parse_embedding(stored_embedding_json)
    if not stored or len(stored) != len(probe_embedding):
        return False
    if len(stored) == LEGACY_EMBEDDING_SIZE:
        return _matches_legacy_profile(stored, probe_embedding, threshold)
    if len(stored) == FACE_FEATURE_EMBEDDING_SIZE:
        return _matches_enhanced_profile(stored, probe_embedding, threshold)
    return False


def blend_embeddings(stored_embedding_json: str, probe_embedding: list[float], alpha: float = 0.8) -> str:
    stored = _parse_embedding(stored_embedding_json)
    if not stored or len(stored) != len(probe_embedding):
        return stored_embedding_json
    merged = [(alpha * a) + ((1 - alpha) * b) for a, b in zip(stored, probe_embedding)]
    return json.dumps([round(v, 6) for v in merged])


def liveness_passed(blink_score: float, motion_score: float) -> bool:
    return blink_score >= 0.6 and motion_score >= 0.6
