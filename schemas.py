from pydantic import BaseModel, Field, field_validator
from datetime import datetime, timezone


class EventCreate(BaseModel):
    name: str = Field(..., min_length=1, description="Unique event name")
    total_seats: int = Field(..., gt=0, description="Must be greater than 0")
    event_date: datetime = Field(..., description="Must be a future date")

    @field_validator("event_date")
    @classmethod
    def must_be_future(cls, v: datetime) -> datetime:
        # Make both timezone-aware for comparison
        now = datetime.now(timezone.utc)
        if v.tzinfo is None:
            # treat naive datetime as UTC
            v = v.replace(tzinfo=timezone.utc)
        if v <= now:
            raise ValueError("event_date must be in the future")
        return v


class EventResponse(BaseModel):
    id: int
    name: str
    total_seats: int
    available_seats: int
    event_date: str
    created_at: str
    total_registrations: int


class RegisterRequest(BaseModel):
    user_name: str = Field(..., min_length=1)
    event_id: int


class RegistrationResponse(BaseModel):
    id: int
    event_id: int
    user_name: str
    status: str
    registered_at: str


class MessageResponse(BaseModel):
    message: str
