from pydantic import BaseModel


class PreviewRequest(BaseModel):
    use_ai: bool = False
    consent: bool = False


class ProjectImageResponse(BaseModel):
    width: int
    height: int
    warnings: list[str]
