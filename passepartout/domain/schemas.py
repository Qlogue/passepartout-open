"""Validated HTTP request and search output contracts."""

from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Trip(BaseModel):
    message: str = Field(min_length=3, max_length=800)
    budget: str = Field("", max_length=60)
    when: str = Field("", max_length=80)
    detail: int = Field(50, ge=0, le=100)
    breadth: int = Field(20, ge=0, le=100)
    acknowledge_external_processing: bool = False


class Signup(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    consent: bool
    pricing: bool = False


class Login(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(min_length=1, max_length=40)
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{3,30}$")
    confirm: str = Field(max_length=200)
    agree: bool


class SignIn(BaseModel):
    who: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)


class Name(BaseModel):
    name: str = Field(max_length=40)


ShortText = Annotated[str, Field(max_length=200)]
DetailKey = Annotated[str, Field(max_length=40)]


def secure_https_url(value: str) -> str:
    try:
        parts = urlsplit(value)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username
            or parts.password
            or any(c.isspace() or ord(c) < 32 for c in value)
        ):
            raise ValueError
    except ValueError:
        raise ValueError("A valid HTTPS link without embedded credentials is required.")
    return value


class Bookmark(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    price: str = Field("", max_length=300)
    url: str = Field(max_length=2000, pattern=r"^https://")
    why: str = Field("", max_length=200)
    details: dict[DetailKey, ShortText] = Field(default_factory=dict, max_length=5)
    checks: list[ShortText] = Field(default_factory=list, max_length=5)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return secure_https_url(value)


class Email(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Proof(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=200)


class ProviderOption(BaseModel):
    """Constrain untrusted synthesis data before deterministic checks."""

    model_config = ConfigDict(extra="ignore", strict=True)
    title: str = Field(min_length=1, max_length=200)
    price: str = Field(default="", max_length=200)
    amount: float | None = Field(default=None, allow_inf_nan=False)
    currency: str = Field(default="", max_length=3)
    why: str = Field(default="", max_length=200)
    url: str = Field(max_length=2000, pattern=r"^https://")
    details: dict[DetailKey, ShortText] = Field(default_factory=dict, max_length=10)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return secure_https_url(value)


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    label: str = Field(min_length=1, max_length=90)
    ask: str = Field(min_length=1, max_length=160)


class Synthesis(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    top: list[ProviderOption] = Field(default_factory=list, max_length=3)
    others: list[ProviderOption] = Field(default_factory=list, max_length=5)
    suggest: list[Suggestion] = Field(default_factory=list, max_length=8)
