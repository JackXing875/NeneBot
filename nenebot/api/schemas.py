"""Request and response models for the API."""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from nenebot.character import Messages
from nenebot.locales import Language


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(..., min_length=1, max_length=4000, description="The user's message.")
    session_id: Optional[str] = Field(
        None,
        pattern=r"^[A-Za-z0-9_-]{8,64}$",
        description="Session id from a previous response. Omit to start a new session.",
    )
    top_k: int = Field(3, ge=1, le=10, description="Number of reference samples to retrieve.")


class ReferenceMeta(BaseModel):
    historical_query: str
    bot_response: str
    similarity_score: float = Field(..., description="Cosine similarity (higher is closer).")


class ChatResponse(BaseModel):
    reply: str
    session_id: str = Field(..., description="Pass this back to continue the conversation.")
    references: List[ReferenceMeta] = Field(default_factory=list)


class CharacterInfo(BaseModel):
    """What a client needs to present the character."""

    id: str
    name: str
    short_name: str
    language: Language = Field(..., description="The character's own language.")
    greeting: str = Field(..., description="Opening line to show before the first message.")
    messages: Messages = Field(..., description="In-character texts for failures.")
    sprite_url: Optional[str] = None
    background_url: Optional[str] = None
