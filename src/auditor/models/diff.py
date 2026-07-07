from typing import Literal

from pydantic import BaseModel, Field


class ChangedFile(BaseModel):
    path: str
    change_type: Literal["added", "modified", "deleted", "renamed"]
    language: Literal["python", "javascript", "typescript", "markdown", "other"]
    added_lines: list[int] = Field(default_factory=list)
    removed_lines: list[int] = Field(default_factory=list)
    is_binary: bool = False


class DiffResult(BaseModel):
    repo_path: str
    base_ref: str
    head_ref: str
    changed_files: list[ChangedFile] = Field(default_factory=list)
