"""ORM models — every domain object the app cares about lives here."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str] = mapped_column(String(64), default="")
    last_name: Mapped[str] = mapped_column(String(64), default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    photo_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class MatchingSession(Base):
    """One row per matching run. Replaces session_meta.json + history.json."""
    __tablename__ = "matching_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    session_type: Mapped[str] = mapped_column(String(32), nullable=False)  # "photo_matching" | "google_matching"
    company_name: Mapped[str] = mapped_column(String(256), default="")
    status: Mapped[str] = mapped_column(String(32), default="in_progress")  # in_progress | completed | error
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Upload-to-external-server tracking (used by /api/upload-to-server).
    upload_status: Mapped[str] = mapped_column(String(32), default="not_uploaded")
    upload_stats_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    upload_details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    upload_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    upload_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    upload_completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    deleted_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Persons mapping built from the input Excel (employee_id -> pin), used by
    # the upload-to-server flow. Stored as JSON text so we don't keep
    # persons.json on disk.
    persons_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MatchingResult(Base):
    """Per-employee row for a matching session."""
    __tablename__ = "matching_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("matching_sessions.session_id", ondelete="CASCADE"), index=True, nullable=False
    )
    # User-supplied data — keep these unbounded so a long Excel ID or photo
    # filename never blows the row up.
    employee_id: Mapped[str] = mapped_column(Text, nullable=False)
    fio_excel: Mapped[str] = mapped_column(Text, default="")
    fio_system: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_photo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    photo_link: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    match_percent: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # matched | no_photo | no_link
    action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


Index("ix_matching_results_session_emp", MatchingResult.session_id, MatchingResult.employee_id)


class UploadSettings(Base):
    """External-server upload settings per session. Password is never stored."""
    __tablename__ = "upload_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    host: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False)
    filial_id: Mapped[str] = mapped_column(Text, nullable=False)
    project_code: Mapped[str] = mapped_column(Text, default="vhr")
    upload_route: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SessionFile(Base):
    """
    Binary blobs tied to a matching session — photos, the input Excel, the
    result Excel, etc. Lives in the DB so we can stop relying on the disk
    layout entirely.

    `kind` values:
        - "input_excel"        — the spreadsheet uploaded by the user
        - "links_xlsx"         — Google Drive flow: file with photo links
        - "employees_xlsx"     — Google Drive flow: employees spreadsheet
        - "matched_photo"      — photo that was matched to an employee
        - "unmatched_photo"    — photo that no employee claimed
        - "result_xlsx"        — generated matching_result.xlsx
        - "upload_results_xlsx"— generated upload_results.xlsx
    """
    __tablename__ = "session_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("matching_sessions.session_id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    # employee_id and filename are user-driven (filenames inside ZIP can be
    # arbitrarily long), so we use Text instead of a tight VARCHAR.
    employee_id: Mapped[Optional[str]] = mapped_column(Text, index=True, nullable=True)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(255), default="application/octet-stream")
    bytes_size: Mapped[int] = mapped_column(BigInteger, default=0)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


Index("ix_session_files_session_kind", SessionFile.session_id, SessionFile.kind)
Index("ix_session_files_session_emp", SessionFile.session_id, SessionFile.employee_id)


class AuditLog(Base):
    """One row per significant action: login attempts, user CRUD, matches, uploads, etc."""
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    actor_username: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    target_username: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
