from typing import Literal

from pydantic import BaseModel, Field

EmotionLabel = Literal["neutral", "happy", "sad", "angry", "surprised"]
RobotCommandName = Literal["neutral", "happy", "sad", "angry", "surprised", "lookleft", "lookright", "center"]


class EmotionCommandRequest(BaseModel):
    emotion: EmotionLabel


class RobotEmotionEvent(BaseModel):
    type: Literal["emotion"] = "emotion"
    emotion: EmotionLabel
    ts: int


class RobotCommandRequest(BaseModel):
    command: RobotCommandName
    robot_id: str = Field(default="robot-1", min_length=1, max_length=64)


class RobotCommandPayload(BaseModel):
    command_id: str
    robot_id: str
    command: RobotCommandName
    source: str
    issued_at: int


class RobotCommandResponse(BaseModel):
    pending: bool
    command: RobotCommandPayload | None = None
