from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class QueryRequest(BaseModel):
    model: str = Field(min_length=1)
    messages: list[Message] = Field(min_length=1)
    mode: Literal["sync", "async"] = "sync"
    stream: bool = False
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    metadata: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _stream_only_sync(self):
        if self.stream and self.mode != "sync":
            raise ValueError("stream=true is only valid when mode='sync'")
        return self


class MessageResponse(BaseModel):
    role: str
    content: str


class Choice(BaseModel):
    index: int
    message: MessageResponse
    finish_reason: Optional[str] = None


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class QueryResponse(BaseModel):
    id: str
    model: str
    choices: list[Choice]
    usage: Usage
    trace_id: Optional[str] = None


class JobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    poll_url: Optional[str] = None


class ErrorDetail(BaseModel):
    type: Literal["validation_error", "auth_error", "upstream_error", "internal_error"]
    message: str
    trace_id: Optional[str] = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
