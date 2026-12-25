from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.security import validate_password
from app.models.enums import RoleName


def validate_username(value: str) -> str:
    value = value.strip()
    if not 3 <= len(value) <= 64:
        raise ValueError("Username must be between 3 and 64 characters")
    return value


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("username")
    @classmethod
    def username_is_valid(cls, value: str) -> str:
        return validate_username(value)

    @field_validator("password")
    @classmethod
    def password_is_valid(cls, value: str) -> str:
        return validate_password(value)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def trim_username(cls, value: str) -> str:
        return value.strip()


class UserRead(BaseModel):
    id: int
    username: str
    role: RoleName
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_is_valid(cls, value: str) -> str:
        return validate_password(value)


class AdminUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=128)
    role: RoleName

    @field_validator("username")
    @classmethod
    def username_is_valid(cls, value: str) -> str:
        return validate_username(value)

    @field_validator("password")
    @classmethod
    def password_is_valid(cls, value: str) -> str:
        return validate_password(value)


class AdminUserUpdate(BaseModel):
    role: RoleName | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def at_least_one_change(self):
        if self.role is None and self.is_active is None:
            raise ValueError("At least one of role or is_active must be provided")
        return self


class RoleUpdate(BaseModel):
    role: RoleName


class StatusUpdate(BaseModel):
    is_active: bool


class PasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_is_valid(cls, value: str) -> str:
        return validate_password(value)


class UserListResponse(BaseModel):
    items: list[UserRead]
    page: int
    page_size: int
    total: int
    pages: int
