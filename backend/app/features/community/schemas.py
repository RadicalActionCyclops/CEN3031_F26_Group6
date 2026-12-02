from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


# Validates incoming requests to create a community post.
class PostCreate(BaseModel):
    # Rejects unexpected fields instead of silently accepting them.
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=5000)

    @field_validator('content')
    @classmethod
    def validate_content(cls, value: str) -> str:
        # Strips surrounding whitespace while allowing for leading paragraph indentations.
        value = value.lstrip(" \b\f\n\r").rstrip(" \b\f\n\r\t")
        if not value.strip():
            raise ValueError("Post content cannot be empty.")
        return value


# Validates incoming requests to edit an existing post.
class PostUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=5000)

    @field_validator('content')
    @classmethod
    def validate_content(cls, value: str) -> str:
        # Apply the same content restrictions used when creating a post.
        value = value.lstrip(" \b\f\n\r").rstrip(" \b\f\n\r\t")
        if not value.strip():
            raise ValueError("Post content cannot be empty.")
        return value


# Defines the information returned when a post is requested.
class PostResponse(BaseModel):
    id: int
    user_id: str
    author_name: str
    content: str
    created_at: datetime
    updated_at: datetime


# Defines the information returned for each job listing.
class JobResponse(BaseModel):
    # Allows SQLAlchemy model objects to be converted into Pydantic responses.
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    description: str
    employment_type: str
    work_arrangement: str
    field: str
    location: str
    application_url: str
    created_at: datetime