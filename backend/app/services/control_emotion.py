from typing import Literal


EmotionLabel = Literal["neutral", "happy", "sad", "angry", "surprised"]
HISTOGRAM_SIZE = 16


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def infer_emotion(face_embedding: list[float]) -> tuple[EmotionLabel, float]:
    if len(face_embedding) < HISTOGRAM_SIZE:
        raise ValueError("Emotion embedding is too small")

    histogram = [max(0.0, float(value)) for value in face_embedding[:HISTOGRAM_SIZE]]
    extras = [float(value) for value in face_embedding[HISTOGRAM_SIZE:]]
    while len(extras) < 9:
        extras.append(0.0)

    total = sum(histogram) or 1.0
    weighted_index = sum(index * value for index, value in enumerate(histogram)) / total
    dark_mass = sum(histogram[:4]) / total
    mid_mass = sum(histogram[4:12]) / total
    bright_mass = sum(histogram[12:]) / total

    brightness, spread, upper_mean, lower_mean, left_mean, right_mean, upper_texture, lower_texture, center_mean = extras[:9]
    lower_lift = lower_mean - upper_mean
    side_delta = abs(right_mean - left_mean)

    happy_score = (
        max(0.0, brightness - 0.55) * 1.6
        + max(0.0, lower_lift - 0.05) * 2.0
        + max(0.0, lower_texture - upper_texture) * 1.6
        + max(0.0, center_mean - 0.58) * 1.2
        + max(0.0, bright_mass - dark_mass) * 0.9
        + max(0.0, weighted_index - 9.5) * 0.04
    )

    sad_score = (
        max(0.0, 0.42 - brightness) * 2.2
        + max(0.0, upper_mean - lower_mean - 0.05) * 1.6
        + max(0.0, 0.12 - spread) * 1.2
        + max(0.0, dark_mass - bright_mass) * 0.8
        + max(0.0, 6.5 - weighted_index) * 0.05
    )

    angry_score = (
        max(0.0, spread - 0.18) * 1.8
        + max(0.0, upper_texture - 0.18) * 1.9
        + max(0.0, side_delta - 0.04) * 1.6
        + max(0.0, 0.54 - brightness) * 0.7
        + max(0.0, mid_mass - 0.45) * 0.6
    )

    surprised_score = (
        max(0.0, brightness - 0.56) * 1.3
        + max(0.0, spread - 0.18) * 1.5
        + max(0.0, upper_texture - 0.16) * 1.0
        + max(0.0, lower_texture - 0.16) * 1.0
        + max(0.0, center_mean - 0.57) * 1.2
        + max(0.0, bright_mass - 0.25) * 0.4
    )

    neutral_penalty = (
        max(happy_score - 0.18, 0.0)
        + max(sad_score - 0.18, 0.0)
        + max(angry_score - 0.18, 0.0)
        + max(surprised_score - 0.18, 0.0)
    )
    neutral_score = (
        0.58
        - abs(brightness - 0.5) * 1.2
        - abs(lower_lift) * 1.0
        - abs(spread - 0.12) * 1.2
        - side_delta * 0.8
        - neutral_penalty * 0.35
    )

    scores: dict[EmotionLabel, float] = {
        "happy": happy_score,
        "sad": sad_score,
        "angry": angry_score,
        "surprised": surprised_score,
        "neutral": neutral_score,
    }
    emotion = max(scores, key=scores.get)
    score = scores[emotion]

    if emotion == "neutral":
        confidence = _clamp(0.52 + max(0.0, score) * 0.28, 0.5, 0.74)
    else:
        confidence = _clamp(0.5 + max(0.0, score) * 0.35, 0.5, 0.95)

    return emotion, round(confidence, 4)
