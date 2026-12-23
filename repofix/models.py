from typing import Literal
from pydantic import BaseModel, Field

class Citation(BaseModel):
    path: str
    start: int = Field(ge=1)
    end: int = Field(ge=1)

class Edit(BaseModel):
    path: str
    old: str = Field(min_length=1, max_length=12000)
    new: str = Field(max_length=12000)

class Finding(BaseModel):
    summary: str = Field(max_length=5000)
    cause: str = Field(max_length=8000)
    confidence: Literal['low', 'medium', 'high']
    citations: list[Citation] = Field(min_length=1, max_length=12)
    plan: list[str] = Field(min_length=1, max_length=10)
    test_code: str = Field(max_length=12000)
    edits: list[Edit] = Field(default_factory=list, max_length=5)
    limitations: list[str] = Field(default_factory=list, max_length=10)

class Action(BaseModel):
    action: Literal['search', 'read', 'finish']
    query: str = Field(default='', max_length=300)
    path: str = Field(default='', max_length=300)
    start: int = Field(default=1, ge=1)
    finding: Finding | None = None

class RunRequest(BaseModel):
    repo: str = 'shop'
    github_url: str = Field(default='', max_length=500)
    source_folder: str = Field(default='', max_length=240)
    issue: str = Field(min_length=10, max_length=10000)
    mode: Literal['demo', 'mistral', 'openrouter'] = 'demo'
    baseline: bool = False
