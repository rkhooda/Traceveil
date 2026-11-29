from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ImageMetadata(BaseModel):
    original_filename: str
    mime_type: str
    image_format: str
    width: int
    height: int
    file_size: int


class InvestigationResponse(BaseModel):
    id: str
    status: Literal["uploaded", "queued", "processing", "completed", "failed"]
    created_at: datetime
    image: ImageMetadata


class InvestigationListResponse(BaseModel):
    investigations: list[InvestigationResponse]
