from __future__ import annotations

import ipaddress
import json
import re
import secrets
import socket
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Literal, Optional
from urllib.parse import urlparse

import requests
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Session

from assistant.db import Base
from assistant.models import UTCDateTime

MAX_SOURCE_BYTES = 400_000
SNIPPET_CHARS = 1_200
REQUEST_TIMEOUT = (5, 15)


class ResearchError(Exception):
    pass


class ResearchBrief(Base):
    __tablename__ = "research_briefs"

    id = Column(String, primary_key=True, default=lambda: secrets.token_hex(16))
    user_id = Column(String, index=True, nullable=False)
    topic = Column(String, nullable=False)
    summary = Column(Text, nullable=False)
    sources = Column(Text, nullable=False, default="[]")
    source_count = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="completed")
    created_at = Column(UTCDateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(UTCDateTime, nullable=True)


class ResearchBriefCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300)
    sources: list[str] = Field(..., min_length=1, max_length=10)


class ResearchSchedule(Base):
    __tablename__ = "research_schedules"

    id = Column(String, primary_key=True, default=lambda: secrets.token_hex(16))
    user_id = Column(String, index=True, nullable=False)
    topic = Column(String, nullable=False)
    sources = Column(Text, nullable=False)
    due_at = Column(UTCDateTime, nullable=False)
    interval_minutes = Column(Integer, nullable=True)
    status = Column(String, nullable=False, default="scheduled")
    claimed_at = Column(UTCDateTime, nullable=True)
    last_run_at = Column(UTCDateTime, nullable=True)
    last_brief_id = Column(String, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(UTCDateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(UTCDateTime, nullable=True)


class ResearchScheduleRun(Base):
    __tablename__ = "research_schedule_runs"
    __table_args__ = (
        UniqueConstraint("schedule_id", "due_at", name="uq_research_schedule_run"),
    )

    id = Column(String, primary_key=True, default=lambda: secrets.token_hex(16))
    schedule_id = Column(String, index=True, nullable=False)
    user_id = Column(String, index=True, nullable=False)
    due_at = Column(UTCDateTime, nullable=False)
    status = Column(String, nullable=False)
    brief_id = Column(String, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(UTCDateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    finished_at = Column(UTCDateTime, nullable=True)


class ResearchScheduleCreate(BaseModel):
    topic: str = Field(..., min_length=1, max_length=300)
    sources: list[str] = Field(..., min_length=1, max_length=10)
    due_at: datetime
    interval_minutes: Optional[int] = Field(None, ge=1, le=10080)


class ResearchScheduleUpdate(BaseModel):
    topic: Optional[str] = Field(None, min_length=1, max_length=300)
    sources: Optional[list[str]] = Field(None, min_length=1, max_length=10)
    due_at: Optional[datetime] = None
    interval_minutes: Optional[int] = Field(None, ge=1, le=10080)
    action: Optional[Literal["pause", "resume", "cancel"]] = None


class ResearchSource(BaseModel):
    index: int
    url: str
    title: str = ""
    snippet: str = ""


class ResearchBriefResponse(BaseModel):
    id: str
    user_id: str
    topic: str
    summary: str
    sources: list[ResearchSource] = []
    source_count: int
    status: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ResearchScheduleRunResponse(BaseModel):
    id: str
    schedule_id: str
    due_at: datetime
    status: str
    brief_id: Optional[str] = None
    error: Optional[str] = None
    finished_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ResearchScheduleResponse(BaseModel):
    id: str
    user_id: str
    topic: str
    sources: list[str]
    due_at: datetime
    interval_minutes: Optional[int] = None
    status: str
    last_run_at: Optional[datetime] = None
    last_brief_id: Optional[str] = None
    last_error: Optional[str] = None
    runs: list[ResearchScheduleRunResponse] = []

    model_config = {"from_attributes": True}


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        elif tag == "title" and self._skip == 0:
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)


def _collapse(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ResearchError("Only public HTTPS source URLs are accepted.")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ResearchError("Source URLs must not contain credentials or custom ports.")
    try:
        infos = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ResearchError("Source host could not be resolved.") from exc
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            raise ResearchError("Source host resolved to an invalid address.") from None
        if not ip.is_global:
            raise ResearchError("Private or local source URLs are not allowed.")
    return url


def _fetch_source(url: str) -> dict[str, str]:
    _validate_url(url)
    try:
        response = requests.get(
            url,
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            headers={"User-Agent": "LOQAI Research Assistant/1.0"},
        )
    except requests.RequestException as exc:
        raise ResearchError("Source could not be retrieved.") from exc
    if 300 <= response.status_code < 400:
        raise ResearchError("Redirecting source URLs are not accepted.")
    if response.status_code >= 400:
        raise ResearchError(f"Source returned HTTP {response.status_code}.")
    content_type = response.headers.get("content-type", "").lower()
    if "html" not in content_type and "text/plain" not in content_type:
        raise ResearchError("Source is not readable HTML or text.")
    encoding = response.encoding or response.apparent_encoding or "utf-8"
    html = response.content[:MAX_SOURCE_BYTES].decode(encoding, errors="replace")
    parser = _HTMLText()
    parser.feed(html)
    title = _collapse(" ".join(parser.title_parts))
    body = _collapse(" ".join(parser.text_parts))
    if not body:
        raise ResearchError("Source did not contain readable text.")
    return {
        "url": url,
        "title": title or url,
        "snippet": body[:SNIPPET_CHARS],
    }


def _to_response(record: ResearchBrief) -> ResearchBriefResponse:
    try:
        sources = json.loads(record.sources or "[]")
    except json.JSONDecodeError:
        sources = []
    return ResearchBriefResponse(
        id=record.id,
        user_id=record.user_id,
        topic=record.topic,
        summary=record.summary,
        sources=sources,
        source_count=record.source_count,
        status=record.status,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _to_schedule_response(db: Session, record: ResearchSchedule) -> ResearchScheduleResponse:
    try:
        sources = json.loads(record.sources or "[]")
    except json.JSONDecodeError:
        sources = []
    runs = (
        db.query(ResearchScheduleRun)
        .filter(ResearchScheduleRun.schedule_id == record.id)
        .order_by(ResearchScheduleRun.created_at.desc())
        .limit(20)
        .all()
    )
    return ResearchScheduleResponse(
        id=record.id,
        user_id=record.user_id,
        topic=record.topic,
        sources=sources,
        due_at=record.due_at,
        interval_minutes=record.interval_minutes,
        status=record.status,
        last_run_at=record.last_run_at,
        last_brief_id=record.last_brief_id,
        last_error=record.last_error,
        runs=[ResearchScheduleRunResponse.model_validate(run) for run in runs],
    )


def create_schedule(
    db: Session, user_id: str, request: ResearchScheduleCreate
) -> ResearchScheduleResponse:
    sources = [source.strip() for source in request.sources if source.strip()]
    if not sources:
        raise ResearchError("At least one source URL is required.")
    for source in sources:
        _validate_url(source)
    record = ResearchSchedule(
        id=secrets.token_hex(16),
        user_id=user_id,
        topic=request.topic.strip(),
        sources=json.dumps(sources),
        due_at=_as_utc(request.due_at),
        interval_minutes=request.interval_minutes,
        status="scheduled",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_schedule_response(db, record)


def list_schedules(db: Session, user_id: str) -> list[ResearchScheduleResponse]:
    records = (
        db.query(ResearchSchedule)
        .filter(ResearchSchedule.user_id == user_id)
        .order_by(ResearchSchedule.due_at.asc())
        .all()
    )
    return [_to_schedule_response(db, record) for record in records]


def get_schedule(db: Session, user_id: str, schedule_id: str) -> ResearchScheduleResponse:
    record = (
        db.query(ResearchSchedule)
        .filter(
            ResearchSchedule.id == schedule_id,
            ResearchSchedule.user_id == user_id,
        )
        .first()
    )
    if record is None:
        raise ResearchError("Research schedule not found.")
    return _to_schedule_response(db, record)


def update_schedule(
    db: Session, user_id: str, schedule_id: str, request: ResearchScheduleUpdate
) -> ResearchScheduleResponse:
    record = (
        db.query(ResearchSchedule)
        .filter(
            ResearchSchedule.id == schedule_id,
            ResearchSchedule.user_id == user_id,
        )
        .first()
    )
    if record is None:
        raise ResearchError("Research schedule not found.")

    updates = request.model_dump(exclude_unset=True)
    action = updates.pop("action", None)
    if "sources" in updates:
        sources = [source.strip() for source in (updates["sources"] or []) if source.strip()]
        if not sources:
            raise ResearchError("At least one source URL is required.")
        for source in sources:
            _validate_url(source)
        updates["sources"] = json.dumps(sources)
    if "topic" in updates:
        updates["topic"] = updates["topic"].strip()
    if "due_at" in updates:
        updates["due_at"] = _as_utc(updates["due_at"])
    for field, value in updates.items():
        setattr(record, field, value)

    if action == "pause":
        record.status = "paused"
    elif action == "resume":
        was_failed = record.status == "failed"
        record.status = "scheduled"
        record.last_error = None
        if was_failed and record.due_at is not None:
            # shortcut: a failed retry needs a new due key; add an attempt column if exact history timestamps matter
            record.due_at = record.due_at - timedelta(seconds=1)
    elif action == "cancel":
        record.status = "cancelled"
    record.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(record)
    return _to_schedule_response(db, record)


def cancel_schedule(db: Session, user_id: str, schedule_id: str) -> ResearchScheduleResponse:
    return update_schedule(
        db, user_id, schedule_id, ResearchScheduleUpdate(action="cancel")
    )


def create_brief(db: Session, user_id: str, request: ResearchBriefCreate) -> ResearchBriefResponse:
    sources: list[dict[str, Any]] = []
    failures: list[str] = []
    for url in request.sources:
        try:
            fetched = _fetch_source(url)
            fetched["index"] = len(sources) + 1
            sources.append(fetched)
        except ResearchError as exc:
            failures.append(f"- {url}: {exc}")
    lines = [f"Topic: {request.topic}", ""]
    if sources:
        for source in sources:
            lines.append(
                f"[{source['index']}] {source['title']}: {source['snippet']}"
            )
        lines.append("")
        lines.append("Only text retrieved from the listed sources is included above.")
    else:
        lines.append("No readable source text was retrieved.")
    if failures:
        lines.extend(["", "Unreadable sources:", *failures])
    record = ResearchBrief(
        user_id=user_id,
        topic=request.topic,
        summary="\n".join(lines),
        sources=json.dumps(sources),
        source_count=len(sources),
        status="completed" if sources else "no_sources",
        updated_at=datetime.now(timezone.utc),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _to_response(record)


def list_briefs(db: Session, user_id: str) -> list[ResearchBriefResponse]:
    records = (
        db.query(ResearchBrief)
        .filter(ResearchBrief.user_id == user_id)
        .order_by(ResearchBrief.created_at.desc())
        .all()
    )
    return [_to_response(record) for record in records]


def get_brief(db: Session, user_id: str, brief_id: str) -> ResearchBriefResponse:
    record = (
        db.query(ResearchBrief)
        .filter(ResearchBrief.user_id == user_id, ResearchBrief.id == brief_id)
        .first()
    )
    if record is None:
        raise ResearchError("Research brief not found.")
    return _to_response(record)


def delete_brief(db: Session, user_id: str, brief_id: str) -> bool:
    count = (
        db.query(ResearchBrief)
        .filter(ResearchBrief.user_id == user_id, ResearchBrief.id == brief_id)
        .delete()
    )
    db.commit()
    return count > 0


def export_markdown(brief: ResearchBriefResponse) -> str:
    lines = [f"# {brief.topic}", "", brief.summary, "", "## Sources", ""]
    for source in brief.sources:
        lines.append(f"[{source.index}] {source.title or source.url}")
        lines.append(source.url)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
