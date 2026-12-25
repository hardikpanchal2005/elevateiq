from pydantic import BaseModel


class ProjectImageResponse(BaseModel):
    width: int
    height: int
    warnings: list[str]
