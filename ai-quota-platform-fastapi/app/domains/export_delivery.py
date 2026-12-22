"""Large exports use a separate Poller claim on the transactional outbox.

The immutable intent contains filters and high-water marks, never row content,
credentials, a client-provided destination, or an arbitrary file path.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing
from datetime import UTC, datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import tempfile
from typing import Any
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import anyio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import apply_enterprise_filter, async_session
from app.domains.accounting.models import OutboxEvent
from app.domains.alerting.transports import deliver_smtp
from app.domains.api_support import ApiBoundaryError
from app.domains.configuration.models import NotificationChannel
from app.domains.configuration.secrets import read_configuration_secret
from app.domains.platform.models.enterprise import Enterprise
from app.domains.platform.models.user import User
from app.domains.platform.permission_catalog import can_access_function
from app.utils import bulk
from app.utils.file_io import file_sha256
from app.utils.time_utils import utc_naive_now


EVENT = "email_data_export"
_MAILBOX = re.compile(r"[^@\s<>,;:\x00-\x1f]+@[^@\s<>,;:\x00-\x1f]+")
_ROUTES = {"usage": "export_usage", "audit": "export_audit_logs", "compliance": "download_compliance_report"}


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _actor(user: User) -> str:
    return _hash(
        [
            user.id,
            user.enterprise_id,
            user.role,
            user.department_id,
            user.custom_role_id,
            user.auth_version,
            (user.email or "").strip(),
        ]
    )


def _transport(channel: NotificationChannel) -> str:
    return _hash([channel.id, channel.credential_id, channel.public_config])


async def _channel(db: AsyncSession, enterprise_id: int | None, channel_id: int | None = None) -> NotificationChannel:
    """Never choose a tenant's SMTP credentials for a platform-wide export."""
    if not enterprise_id:
        raise ApiBoundaryError("EXPORT_ENTERPRISE_REQUIRED", status_code=422)
    query = select(NotificationChannel).where(
        NotificationChannel.enterprise_id == enterprise_id,
        NotificationChannel.status == "active",
        NotificationChannel.channel_type == "smtp",
        NotificationChannel.credential_id.is_not(None),
    )
    if channel_id is not None:
        query = query.where(NotificationChannel.id == channel_id)
    channel = await db.scalar(query.order_by(NotificationChannel.id).limit(1))
    if channel is None:
        raise ApiBoundaryError("EXPORT_SMTP_REQUIRED", status_code=409)
    return channel


async def enqueue(
    db: AsyncSession,
    user: User,
    enterprise_id: int | None,
    kind: str,
    filters: dict,
    *,
    max_id: int = 0,
    count: int,
    filename: str,
) -> str:
    """Bind one tenant, requester, verified filter object and transport to a durable intent."""
    if not _MAILBOX.fullmatch((user.email or "").strip()):
        raise ApiBoundaryError("EXPORT_EMAIL_REQUIRED", status_code=422)
    if (enterprise_id != user.enterprise_id and not user.is_admin()) or not can_access_function(user, _ROUTES[kind]):
        raise ApiBoundaryError("AUTH_PERMISSION_DENIED", status_code=403)
    channel = await _channel(db, enterprise_id)
    now = utc_naive_now()
    payload = {
        "user": user.id,
        "actor": _actor(user),
        "kind": kind,
        "filters": {k: v.isoformat() if isinstance(v, datetime) else v for k, v in filters.items()},
        "max_id": max_id,
        "count": count,
        "filename": filename,
        "channel": channel.id,
        "transport": _transport(channel),
    }
    digest = _hash(payload)
    # Serialize identical clicks from this user without retaining a lock while generating or sending.
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    existing = await db.scalar(
        select(OutboxEvent.event_id)
        .where(
            OutboxEvent.enterprise_id == enterprise_id,
            OutboxEvent.aggregate_type == EVENT,
            OutboxEvent.aggregate_id == str(user.id),
            OutboxEvent.payload_hash == digest,
            OutboxEvent.published_at.is_(None),
        )
        .with_for_update()
        .limit(1)
    )
    if existing:
        await db.rollback()
        return existing
    job_id = uuid4().hex
    db.add(
        OutboxEvent(
            event_id=job_id,
            enterprise_id=enterprise_id,
            event_type=EVENT,
            aggregate_type=EVENT,
            aggregate_id=str(user.id),
            payload=payload,
            payload_hash=digest,
            occurred_at=now,
            available_at=now,
        )
    )
    await db.commit()
    return job_id


async def export_size(
    db: AsyncSession,
    statement,
    key,
    *,
    columns=None,
    mail: dict | None = None,
    intent: dict | None = None,
    extra_rows: int = 0,
) -> int:
    """Decide the channel from filtered rows before loading payloads. The worker checks the frozen count."""
    query = apply_enterprise_filter(statement).order_by(None).with_only_columns(key, maintain_column_froms=True)
    source = query.subquery()
    total, maximum = (await db.execute(select(func.count(), func.max(source.c[key.key])).select_from(source))).one()
    total = int(total)
    combined = total + extra_rows
    if mail is not None:
        if combined != mail["count"]:
            raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=409)
        return total
    if combined > bulk.DIRECT_DOWNLOAD_ROWS:
        if intent is None:
            raise ApiBoundaryError("BULK_TOO_MANY_ROWS", status_code=413)
        job_id = await enqueue(db, **intent, max_id=maximum or 0, count=combined)
        raise bulk.EmailExportQueued(job_id)
    return await bulk.check_query_budget(db, statement, columns=columns, max_rows=bulk.DIRECT_DOWNLOAD_ROWS)


def _parts(archive: Path, root: Path) -> list[Path]:
    """Keep ordinary ZIPs intact. Very large ZIPs use numbered binary volumes, one per message."""
    limit = settings.EXPORT_MAX_ATTACHMENT_BYTES
    size = archive.stat().st_size
    if size > settings.EXPORT_MAX_FILE_BYTES or size > limit * 100:
        raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
    if size <= limit:
        return [archive]
    parts: list[Path] = []
    with archive.open("rb") as source:
        while block := source.read(limit):
            path = root / f"{archive.name}.{len(parts) + 1:03d}"
            path.write_bytes(block)
            parts.append(path)
    return parts


async def send_archive(
    root: Path,
    filename: str,
    source: AsyncIterator[bytes],
    config: dict,
    password: str,
    metadata: dict,
    *,
    verify: Callable | None = None,
) -> None:
    """Bound writes and TLS attachments. Never load a whole result set into memory."""
    # Volumes from different deliveries must never share the same basename.
    reference = metadata.get("job_id")
    suffix = f"-{reference}" if isinstance(reference, str) and re.fullmatch(r"[0-9a-f]{32}", reference) else ""
    archive = root / (Path(filename).stem + suffix + ".zip")
    with (
        ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=5) as bundle,
        bundle.open(Path(filename).name, "w", force_zip64=True) as handle,
    ):
        async for block in source:
            await anyio.to_thread.run_sync(handle.write, block)
            if archive.stat().st_size > settings.EXPORT_MAX_FILE_BYTES:
                raise ApiBoundaryError("BULK_FILE_TOO_LARGE", status_code=413)
    await deliver_archive(archive, config, password, metadata, verify=verify)


async def deliver_archive(
    archive: Path,
    config: dict,
    password: str,
    metadata: dict,
    *,
    verify: Callable | None = None,
) -> None:
    """Only keep the original ZIP. Numbered volumes are temporary and private to this job."""
    with tempfile.TemporaryDirectory(prefix="export-parts-") as root:
        parts = await anyio.to_thread.run_sync(_parts, archive, Path(root))
        digest = await anyio.to_thread.run_sync(file_sha256, archive)
        for index, path in enumerate(parts, 1):
            if verify:
                await verify()
            info = dict(metadata, file_name=archive.name, file_sha256=digest, part=index, parts=len(parts))
            if len(parts) > 1:
                info["instructions"] = (
                    "请收齐全部分卷，用 7-Zip 打开 .zip.001。Open .zip.001 with 7-Zip after saving all volumes."
                )
            await deliver_smtp(
                {**config, "subject": f"Bustoken {archive.name} ({index}/{len(parts)})"},
                info,
                password,
                attachment_path=path,
            )


async def file_blocks(path: Path) -> AsyncGenerator[bytes, None]:
    """Read a server-owned report in bounded blocks."""
    async with await anyio.open_file(path, "rb") as handle:
        while block := await handle.read(1024 * 1024):
            yield block


async def _access(db: AsyncSession, payload: dict, enterprise_id: int) -> tuple[User, NotificationChannel]:
    user = await db.get(User, payload["user"])
    enterprise = await db.get(Enterprise, enterprise_id)
    if (
        user is None
        or user.deleted_at
        or not user.is_active
        or not user.email
        or _actor(user) != payload["actor"]
        or (not user.is_admin() and user.enterprise_id != enterprise_id)
        or not can_access_function(user, _ROUTES[payload["kind"]])
        or not enterprise
        or not enterprise.is_active
    ):
        raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=403)
    channel = await _channel(db, enterprise_id, payload["channel"])
    if _transport(channel) != payload["transport"]:
        raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=403)
    if payload["kind"] == "compliance":
        from app.domains.platform.api.audit_compliance import _is_compliance_reader

        if not _is_compliance_reader(user):
            raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=403)
    return user, channel


async def _claim() -> tuple[int, str, int, dict, int] | None:
    """A crashed worker can be reclaimed. Normal accounting dispatch excludes these jobs."""
    async with async_session() as db:
        now = utc_naive_now()
        candidate = await db.scalar(
            select(OutboxEvent.id)
            .where(
                OutboxEvent.event_type == EVENT,
                OutboxEvent.published_at.is_(None),
                OutboxEvent.available_at <= now,
            )
            .order_by(OutboxEvent.available_at, OutboxEvent.id)
            .limit(1)
        )
        if candidate is None:
            return None
        job = await db.scalar(select(OutboxEvent).where(OutboxEvent.id == candidate).with_for_update(skip_locked=True))
        if not job or job.published_at or job.available_at > now:
            return None
        if job.payload_hash != _hash(job.payload) or job.publish_attempts >= 3 or job.last_error_code == "sending":
            job.last_error_code = "delivery_unconfirmed" if job.last_error_code == "sending" else "export_aborted"
            job.published_at = max(job.occurred_at, now)
            await db.commit()
            return None
        job.publish_attempts += 1
        job.available_at = now + timedelta(minutes=30)
        job.last_error_code = "generating"
        result = job.id, job.event_id, job.enterprise_id, job.payload, job.publish_attempts
        await db.commit()
        return result


async def _deliver(job_id: int, reference: str, tenant: int, payload: dict, attempt: int) -> None:
    async with async_session() as db:
        user, channel = await _access(db, payload, tenant)
        if not user.email or channel.credential_id is None:
            raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=403)
        secret = await read_configuration_secret(
            db,
            enterprise_id=tenant,
            credential_id=channel.credential_id,
            domain="notification",
            purpose="smtp_password",
        )
        config = {**channel.public_config, "recipient": user.email.strip()}
        bind = db.bind
        if payload["kind"] == "compliance":
            from app.domains.platform.models.audit_compliance import AuditComplianceReportJob
            from app.domains.platform.services.audit_compliance import report_path

            report = await db.get(AuditComplianceReportJob, payload["filters"]["id"])
            if (
                not report
                or report.enterprise_id != tenant
                or report.status != "completed"
                or not report.expires_at
                or report.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
            ):
                raise ApiBoundaryError("AUDIT_REPORT_EXPIRED", status_code=410)
            path = report_path(report)
            if (
                report.file_sha256 != payload["filters"]["file_sha256"]
                or report.row_count != payload["count"]
                or await anyio.to_thread.run_sync(file_sha256, path) != report.file_sha256
            ):
                raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=409)
            source = file_blocks(path)
        elif payload["kind"] == "audit":
            from app.domains.platform.api.audit import audit_file_chunks

            source = audit_file_chunks(bind, user, payload["filters"], mail=payload)
        else:
            from app.domains.accounting.api import usage_file_chunks

            source = usage_file_chunks(bind, user, payload["filters"], mail=payload)
        db.expunge_all()

    async def verify() -> None:
        async with async_session() as check:
            _, current = await _access(check, payload, tenant)
            job = await check.get(OutboxEvent, job_id, with_for_update=True)
            if (
                not job
                or job.published_at
                or job.publish_attempts != attempt
                or job.event_id != reference
                or job.enterprise_id != tenant
                or job.payload_hash != _hash(payload)
                or job.payload != payload
                or current.credential_id != channel.credential_id
                or current.public_config != channel.public_config
            ):
                raise ApiBoundaryError("EXPORT_SCOPE_CHANGED", status_code=409)
            job.last_error_code = "sending"
            await check.commit()

    with tempfile.TemporaryDirectory(prefix="bustoken-export-") as root:
        async with aclosing(source):
            await send_archive(
                Path(root),
                payload["filename"],
                source,
                config,
                secret,
                {"job_id": reference, "records": payload["count"]},
                verify=verify,
            )


async def run_email_export_pass() -> int:
    """Only retry generation failures. A lost SMTP acknowledgement must not replay sensitive attachments."""
    claim = await _claim()
    if claim is None:
        return 0
    job_id, reference, tenant, payload, attempt = claim
    outcome = None
    try:
        with anyio.fail_after(25 * 60):
            await _deliver(job_id, reference, tenant, payload, attempt)
    except ApiBoundaryError as exc:
        outcome = exc.code
    except Exception:
        outcome = "export_delivery_error"
    async with async_session() as db:
        job = await db.get(OutboxEvent, job_id, with_for_update=True)
        if job is None or job.publish_attempts != attempt or job.published_at:
            return 0
        now = utc_naive_now()
        if outcome == "export_delivery_error" and job.last_error_code == "generating" and attempt < 3:
            job.available_at = now + timedelta(minutes=attempt)
        else:
            job.published_at = max(now, job.occurred_at)
            if outcome and job.last_error_code == "sending":
                outcome = "delivery_unconfirmed"
        job.last_error_code = outcome[:64] if outcome else None
        await db.commit()
    return int(outcome is None)


async def job_status(db: AsyncSession, requester: User, job_id: str) -> dict[str, str]:
    """Return delivery state to the requesting account without exposing recipients or filters."""
    job = await db.scalar(
        select(OutboxEvent).where(
            OutboxEvent.event_type == EVENT,
            OutboxEvent.aggregate_type == EVENT,
            OutboxEvent.event_id == job_id,
            OutboxEvent.aggregate_id == str(requester.id),
        )
    )
    if (
        not job
        or job.payload.get("user") != requester.id
        or (not requester.is_admin() and job.enterprise_id != requester.enterprise_id)
        or job.payload.get("kind") not in _ROUTES
        or not can_access_function(requester, _ROUTES[job.payload["kind"]])
    ):
        raise ApiBoundaryError("EXPORT_JOB_NOT_FOUND", status_code=404)
    if job.published_at is None:
        state = job.last_error_code if job.last_error_code in {"generating", "sending"} else "queued"
    elif job.last_error_code == "delivery_unconfirmed":
        state = "unconfirmed"
    elif job.last_error_code:
        state = "failed"
    else:
        state = "accepted"
    return {"job_id": job.event_id, "delivery": "email", "status": state}
