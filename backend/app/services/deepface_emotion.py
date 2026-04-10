from __future__ import annotations

import importlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Literal

from app.core.config import settings
from app.services.face import decode_image


EmotionStatus = Literal["ok", "no_face", "error"]
EmotionLabel = Literal["angry", "surprised", "happy", "sad", "neutral"]
ALLOWED_EMOTIONS: tuple[EmotionLabel, ...] = ("angry", "surprised", "happy", "sad", "neutral")
_emotion_history: dict[str, deque[tuple[EmotionLabel, float]]] = defaultdict(deque)


class DeepFaceBackendUnavailable(RuntimeError):
    pass


@dataclass
class DeepFaceEmotionResult:
    status: EmotionStatus
    emotion: EmotionLabel | None
    confidence: float | None
    raw_emotions: dict[str, float] | None
    latency_ms: int


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _load_deepface():
    if not settings.EMOTION_DETECTOR_ENABLE_DEEPFACE:
        raise DeepFaceBackendUnavailable("DeepFace emotion detector is disabled")
    try:
        module = importlib.import_module("deepface.DeepFace")
    except (ImportError, ModuleNotFoundError, ValueError) as exc:
        raise DeepFaceBackendUnavailable("DeepFace backend unavailable") from exc
    return module


def _analyze_with_deepface(image_base64: str) -> dict:
    deepface = _load_deepface()
    image = decode_image(image_base64)
    try:
        result = deepface.analyze(
            img_path=image,
            actions=["emotion"],
            detector_backend=settings.EMOTION_DETECTOR_BACKEND,
            enforce_detection=True,
            silent=True,
        )
    except TypeError:
        result = deepface.analyze(
            img_path=image,
            actions=["emotion"],
            detector_backend=settings.EMOTION_DETECTOR_BACKEND,
            enforce_detection=True,
        )
    except ValueError as exc:
        message = str(exc).lower()
        if "face" in message or "detected" in message:
            raise
        raise

    if isinstance(result, list):
        if not result:
            raise ValueError("No face detected")
        return result[0]
    if not isinstance(result, dict):
        raise RuntimeError("DeepFace returned an invalid emotion response")
    return result


def _normalize_allowed_emotions(raw_emotions: dict[str, object]) -> dict[EmotionLabel, float]:
    normalized = {emotion: 0.0 for emotion in ALLOWED_EMOTIONS}
    for raw_label, raw_score in raw_emotions.items():
        try:
            score = max(0.0, float(raw_score))
        except (TypeError, ValueError):
            continue
        key = str(raw_label).strip().lower()
        if key == "surprise":
            normalized["surprised"] += score
        elif key in normalized:
            normalized[key] += score

    total = sum(normalized.values())
    if total <= 0:
        return {emotion: (1.0 if emotion == "neutral" else 0.0) for emotion in ALLOWED_EMOTIONS}
    return {emotion: round(score / total, 4) for emotion, score in normalized.items()}


def _pick_emotion(raw_emotions: dict[EmotionLabel, float]) -> tuple[EmotionLabel, float]:
    label = max(raw_emotions, key=raw_emotions.get)
    confidence = raw_emotions[label]
    if label != "neutral" and confidence < settings.EMOTION_DETECTOR_CONFIDENCE_THRESHOLD:
        fallback_confidence = max(raw_emotions.get("neutral", 0.0), min(0.99, 1.0 - confidence + 0.05))
        return "neutral", round(fallback_confidence, 4)
    return label, round(confidence, 4)


def _smooth_prediction(key: str, emotion: EmotionLabel, confidence: float) -> tuple[EmotionLabel, float]:
    window = max(1, settings.EMOTION_DETECTOR_SMOOTHING_WINDOW)
    history = _emotion_history[key]
    history.append((emotion, confidence))
    while len(history) > window:
        history.popleft()

    totals = {label: 0.0 for label in ALLOWED_EMOTIONS}
    total_confidence = 0.0
    for item_emotion, item_confidence in history:
        totals[item_emotion] += item_confidence
        total_confidence += item_confidence

    stable_emotion = max(totals, key=totals.get)
    if total_confidence <= 0:
        return stable_emotion, 0.0
    stable_confidence = totals[stable_emotion] / total_confidence
    return stable_emotion, round(_clamp(stable_confidence, 0.0, 1.0), 4)


def clear_emotion_history(key: str) -> None:
    _emotion_history.pop(key, None)


def analyze_emotion_frame(image_base64: str, *, smoother_key: str) -> DeepFaceEmotionResult:
    started = time.perf_counter()
    try:
        result = _analyze_with_deepface(image_base64)
    except ValueError:
        return DeepFaceEmotionResult(status="no_face", emotion=None, confidence=None, raw_emotions=None, latency_ms=int((time.perf_counter() - started) * 1000))

    raw_emotions = _normalize_allowed_emotions(result.get("emotion", {}))
    emotion, confidence = _pick_emotion(raw_emotions)
    smoothed_emotion, smoothed_confidence = _smooth_prediction(smoother_key, emotion, confidence)
    return DeepFaceEmotionResult(
        status="ok",
        emotion=smoothed_emotion,
        confidence=smoothed_confidence,
        raw_emotions=raw_emotions,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
