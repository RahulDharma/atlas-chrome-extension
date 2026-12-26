from pydantic import BaseModel, Field, field_validator


class ApplicationCreateRequest(BaseModel):
    name: str = Field(..., max_length=120)
    description: str = Field(default="", max_length=1000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Application name cannot be empty")
        return trimmed

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return value.strip()


class ApplicationItem(BaseModel):
    id: str
    name: str
    description: str
    created_at: str


class ApplicationResponse(BaseModel):
    success: bool = True
    application: ApplicationItem


class ApplicationListResponse(BaseModel):
    success: bool = True
    applications: list[ApplicationItem]
