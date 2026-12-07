from datetime import datetime
from pydantic import BaseModel, EmailStr, ConfigDict, Field
import uuid
from typing import Optional

class UserBase(BaseModel):
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None

class UserCreate(UserBase):
    password: str
    organization_id: Optional[uuid.UUID] = None
    is_superuser: bool = False

class TeamMemberCreate(BaseModel):
    email: EmailStr
    password: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_superuser: bool = False

class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    is_active: Optional[bool] = None

class ProfileUpdate(BaseModel):
    """Fields a user may change on their own profile. Email changes need verification, so they're not here."""

    first_name: Optional[str] = Field(None, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(UserBase):
    id: uuid.UUID
    is_active: bool
    is_superuser: bool
    organization_id: Optional[uuid.UUID]
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
