from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel

from scheduler_api.validators import Algorithm


class Status(str, Enum):
  pending = "pending"
  running = "running"
  succeeded = "succeeded"
  failed = "failed"


class RoomOut(BaseModel):
  name: str
  start_hour: int
  end_hour: int
  days: list[int]


class EntryOut(BaseModel):
  course: str
  room: str
  day: int
  start_hour: int
  end_hour: int


class ScheduleResult(BaseModel):
  entries: list[EntryOut]
  conflicts: int
  rooms: list[RoomOut]
  invalid_courses: list[str]


class JobCreated(BaseModel):
  id: UUID


class ValidationIssue(BaseModel):
  line: int
  message: str


class JobView(BaseModel):
  id: UUID
  status: Status
  algorithm: Algorithm
  created_at: datetime
  result: ScheduleResult | None = None
  error: str | None = None
  validation_errors: list[ValidationIssue] | None = None
  validation_error_total: int | None = None


class JobRecord(JobView):
  """Persisted form of a Job (job.json): the JobView fields plus source_url."""
  source_url: str | None = None
