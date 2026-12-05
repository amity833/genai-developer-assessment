"""Request, response and user profile models."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend import config

Language = Literal["he", "en"]
Fund = Literal["מכבי", "מאוחדת", "כללית"]
Tier = Literal["זהב", "כסף", "ארד"]
NINE_DIGITS = r"^[0-9]{9}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UserProfile(StrictModel):
    first_name: str = Field(min_length=1, max_length=60, description="First name")
    last_name: str = Field(min_length=1, max_length=60, description="Last name")
    id_number: str = Field(pattern=NINE_DIGITS, description="ID number, exactly 9 digits")
    gender: str = Field(min_length=1, max_length=30, description="Gender, as stated by the user")
    age: int = Field(ge=0, le=120, description="Age in years")
    hmo: Fund = Field(description="Health fund. Maccabi=מכבי, Meuhedet=מאוחדת, Clalit=כללית")
    hmo_card_number: str = Field(pattern=NINE_DIGITS, description="Health fund card number, exactly 9 digits")
    tier: Tier = Field(description="Membership tier. Gold=זהב, Silver=כסף, Bronze=ארד")


class Message(StrictModel):
    # Only these two roles: a client cannot inject system or tool messages.
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=config.MAX_ASSISTANT_MESSAGE_CHARS)

    @model_validator(mode="after")
    def limit_user_message(self):
        if self.role == "user" and len(self.content) > config.MAX_USER_MESSAGE_CHARS:
            raise ValueError(f"A user message is limited to {config.MAX_USER_MESSAGE_CHARS} characters")
        return self


class CollectRequest(StrictModel):
    messages: list[Message] = Field(default_factory=list, max_length=config.MAX_COLLECT_MESSAGES)
    ui_language: Language = "he"

    @model_validator(mode="after")
    def check_history(self):
        # The collection history is never trimmed, since that would lose fields already given.
        if sum(len(m.content) for m in self.messages) > config.MAX_COLLECT_CHARS:
            raise ValueError("The conversation is too long. Please start a new one.")
        if self.messages and self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user")
        return self


class QARequest(StrictModel):
    profile: UserProfile
    messages: list[Message] = Field(min_length=1, max_length=config.MAX_QA_MESSAGES)
    ui_language: Language = "he"

    @model_validator(mode="after")
    def check_history(self):
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user")
        return self


class CollectResponse(BaseModel):
    reply: str
    profile: UserProfile | None = None


class QAResponse(BaseModel):
    reply: str
