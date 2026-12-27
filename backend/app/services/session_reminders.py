from __future__ import annotations

import argparse
import asyncio
import logging
import smtplib
import time as time_module
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import SessionLocal, engine
from app.models import (
    ExchangeRequest,
    LearningGroup,
    LearningGroupMember,
    LearningGroupSession,
    Notification,
    Session as ExchangeSession,
    SessionReminder,
    Skill,
    User,
)
from app.timezones import APPLICATION_TIMEZONE, exchange_start_utc

logger = logging.getLogger(__name__)
REMINDER_WINDOW = timedelta(hours=1)
RETRY_INTERVAL = timedelta(minutes=5)
SEND_LEASE = timedelta(minutes=5)
POLL_INTERVAL_SECONDS = 60
WORKER_ADVISORY_LOCK = 731904211
GROUP_EMAIL_MARKER_TYPE = "session_reminder_email"
EMAIL_MARKER_TYPE = GROUP_EMAIL_MARKER_TYPE


class SMTPNotConfiguredError(RuntimeError):
    pass


def smtp_is_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(
        settings.EMAIL_BACKEND.lower() == "smtp"
        and settings.SMTP_HOST
        and (settings.SMTP_FROM_EMAIL or settings.EMAIL_FROM)
    )


def _email_content(
    *,
    recipient: str,
    student_name: str,
    partner_name: str,
    skill_exchange: str,
    starts_at: datetime,
    exchange_mode: str | None,
    meeting_link: str | None,
    location: str | None,
    session_id: int,
    recipient_user_id: int,
) -> EmailMessage:
    local_start = starts_at.astimezone(APPLICATION_TIMEZONE)
    mode = "In person" if exchange_mode == "in_person" else "Online"
    message = EmailMessage()
    message["To"] = recipient
    message["Subject"] = "Reminder: Your SkillSwap exchange starts in 1 hour"
    message["Message-ID"] = (
        f"<skillswap-session-{session_id}-user-{recipient_user_id}-one-hour@skillswap.local>"
    )
    message.set_content(
        "\n".join(
            [
                f"Hello {student_name},",
                "",
                f"This is a reminder that your SkillSwap skill exchange with {partner_name} "
                "is scheduled to start in approximately one hour.",
                "",
                "Exchange details:",
                f"Partner: {partner_name}",
                f"Skill exchange: {skill_exchange}",
                f"Date: {local_start.strftime('%A, %B %d, %Y')}",
                f"Time: {local_start.strftime('%I:%M %p')} Asia/Kolkata",
                f"Mode: {mode}",
                f"Meeting link: {meeting_link}" if meeting_link else "",
                f"Location: {location}" if location else "",
                "",
                "Please be ready for your scheduled exchange.",
                "",
                "Happy SkillSwapping!",
                "SkillSwap Team",
            ]
        )
    )
    return message


def send_email(message: EmailMessage, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if not smtp_is_configured(settings):
        raise SMTPNotConfiguredError("SMTP email delivery is not configured.")
    if settings.SMTP_USERNAME and not settings.SMTP_PASSWORD:
        raise SMTPNotConfiguredError("SMTP_PASSWORD is required when SMTP_USERNAME is set.")

    message["From"] = settings.SMTP_FROM_EMAIL or settings.EMAIL_FROM
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as client:
        if settings.SMTP_USE_TLS:
            client.starttls()
        if settings.SMTP_USERNAME:
            client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        client.send_message(message)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _exchange_label(db: Session, exchange: ExchangeRequest | None) -> str:
    if not exchange:
        return "Skill exchange"
    offered = db.get(Skill, exchange.skill_offered_id) if exchange.skill_offered_id else None
    requested = db.get(Skill, exchange.skill_requested_id) if exchange.skill_requested_id else None
    if offered and requested:
        return f"{offered.name} for {requested.name}"
    return offered.name if offered else requested.name if requested else "Skill exchange"


def _record_one_hour_reminder(
    db: Session,
    *,
    session: ExchangeSession,
    user: User,
    partner: User,
    starts_at: datetime,
    exchange: ExchangeRequest | None,
    sender=send_email,
    now: datetime,
) -> bool:
    reminder = db.query(SessionReminder).filter_by(
        session_id=session.id,
        user_id=user.id,
        reminder_type="one_hour",
    ).with_for_update().first()
    if reminder is None:
        reminder = SessionReminder(
            session_id=session.id,
            user_id=user.id,
            reminder_type="one_hour",
            scheduled_at_utc=starts_at,
            status="pending",
        )
        db.add(reminder)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            return False

    if reminder.status in ("sent", "cancelled"):
        return False
    if _as_utc(reminder.scheduled_at_utc) != starts_at:
        reminder.scheduled_at_utc = starts_at
        reminder.status = "pending"
        reminder.next_attempt_at = None
        reminder.lease_until = None
        reminder.last_error_code = None
    if starts_at <= now or starts_at - now > REMINDER_WINDOW:
        return False
    if reminder.status == "sending" and reminder.lease_until and _as_utc(reminder.lease_until) > now:
        return False
    if reminder.next_attempt_at and _as_utc(reminder.next_attempt_at) > now:
        return False

    reminder.status = "sending"
    reminder.attempt_count += 1
    reminder.lease_until = now + SEND_LEASE
    reminder.last_error_code = None
    db.commit()

    try:
        sender(
            _email_content(
                recipient=user.email,
                student_name=user.name,
                partner_name=partner.name,
                skill_exchange=_exchange_label(db, exchange),
                starts_at=starts_at,
                exchange_mode=session.exchange_mode,
                meeting_link=session.meeting_link,
                location=session.location,
                session_id=session.id,
                recipient_user_id=user.id,
            )
        )
    except Exception as exc:
        db.rollback()
        failed = db.query(SessionReminder).filter_by(
            session_id=session.id,
            user_id=user.id,
            reminder_type="one_hour",
        ).with_for_update().first()
        if failed:
            failed.status = "failed"
            failed.next_attempt_at = now + RETRY_INTERVAL
            failed.lease_until = None
            failed.last_error_code = type(exc).__name__[:80]
            db.commit()
        logger.warning(
            "SkillSwap reminder delivery failed for session_id=%s recipient_user_id=%s error_type=%s",
            session.id,
            user.id,
            type(exc).__name__,
        )
        return False

    db.rollback()
    sent = db.query(SessionReminder).filter_by(
        session_id=session.id,
        user_id=user.id,
        reminder_type="one_hour",
    ).with_for_update().first()
    if sent:
        sent.status = "sent"
        sent.sent_at = now
        sent.next_attempt_at = None
        sent.lease_until = None
        sent.last_error_code = None
        db.commit()
        return True
    return False


def send_due_session_reminders(
    db: Session,
    now: datetime | None = None,
    sender=send_email,
) -> int:
    now = _as_utc(now or datetime.now(timezone.utc))
    emails_sent = 0
    sessions = db.query(ExchangeSession).filter(
        ExchangeSession.status.in_(["scheduled", "rescheduled"])
    ).all()
    for session in sessions:
        starts_at = exchange_start_utc(session)
        if starts_at is None or starts_at <= now or starts_at - now > REMINDER_WINDOW:
            continue
        exchange = db.get(ExchangeRequest, session.exchange_request_id) if session.exchange_request_id else None
        if not exchange or exchange.status != "accepted":
            continue
        participant_ids = (session.user_id, session.partner_user_id)
        for participant_id, partner_id in (
            (participant_ids[0], participant_ids[1]),
            (participant_ids[1], participant_ids[0]),
        ):
            user = db.get(User, participant_id)
            partner = db.get(User, partner_id)
            if user and partner:
                emails_sent += _record_one_hour_reminder(
                    db,
                    session=session,
                    user=user,
                    partner=partner,
                    starts_at=starts_at,
                    exchange=exchange,
                    sender=sender,
                    now=now,
                )

    group_sessions = db.query(LearningGroupSession).filter_by(status="scheduled").all()
    for session in group_sessions:
        starts_at = _as_utc(
            datetime.combine(session.session_date, session.start_time).replace(
                tzinfo=APPLICATION_TIMEZONE
            )
        )
        if starts_at <= now or starts_at - now > REMINDER_WINDOW:
            continue
        group = db.get(LearningGroup, session.group_id)
        if not group:
            continue
        skill = db.get(Skill, group.skill_id)
        memberships = db.query(LearningGroupMember).filter_by(group_id=group.id).all()
        for membership in memberships:
            user = db.get(User, membership.user_id)
            if not user:
                continue
            marker = f"session-reminder-email-sent:group:{session.id}:user:{user.id}"
            if db.query(Notification.id).filter_by(
                user_id=user.id,
                notification_type=EMAIL_MARKER_TYPE,
                message=marker,
            ).first():
                continue
            try:
                sender(
                    _email_content(
                        recipient=user.email,
                        student_name=user.name,
                        partner_name="your learning group",
                        skill_exchange=skill.name if skill else "Skill exchange",
                        starts_at=starts_at,
                        exchange_mode="online",
                        meeting_link=session.meeting_link,
                        location=None,
                        session_id=session.id,
                        recipient_user_id=user.id,
                    )
                )
            except Exception as exc:
                logger.warning(
                    "SkillSwap group reminder failed for session_id=%s recipient_user_id=%s error_type=%s",
                    session.id,
                    user.id,
                    type(exc).__name__,
                )
                continue
            db.add(Notification(
                user_id=user.id,
                message=marker,
                notification_type=EMAIL_MARKER_TYPE,
            ))
            db.commit()
            emails_sent += 1
    return emails_sent


def preview_next_reminder(
    db: Session,
    now: datetime | None = None,
) -> EmailMessage | None:
    now = _as_utc(now or datetime.now(timezone.utc))
    upcoming: list[tuple[datetime, ExchangeSession, User, User, ExchangeRequest]] = []
    for session in db.query(ExchangeSession).filter(
        ExchangeSession.status.in_(["scheduled", "rescheduled"])
    ).all():
        starts_at = exchange_start_utc(session)
        if starts_at is None or starts_at <= now:
            continue
        exchange = db.get(ExchangeRequest, session.exchange_request_id) if session.exchange_request_id else None
        if not exchange or exchange.status != "accepted":
            continue
        user = db.get(User, session.user_id)
        partner = db.get(User, session.partner_user_id)
        if user and partner:
            upcoming.append((starts_at, session, user, partner, exchange))
    if not upcoming:
        return None
    starts_at, session, user, partner, exchange = min(upcoming, key=lambda row: row[0])
    return _email_content(
        recipient=user.email,
        student_name=user.name,
        partner_name=partner.name,
        skill_exchange=_exchange_label(db, exchange),
        starts_at=starts_at,
        exchange_mode=session.exchange_mode,
        meeting_link=session.meeting_link,
        location=session.location,
        session_id=session.id,
        recipient_user_id=user.id,
    )


def run_reminder_cycle() -> int:
    with SessionLocal() as db:
        try:
            return send_due_session_reminders(db)
        except Exception as exc:
            db.rollback()
            logger.error("SkillSwap reminder cycle failed (error_type=%s)", type(exc).__name__)
            return 0


def _acquire_worker_lock():
    if engine.dialect.name != "postgresql":
        return None
    connection = engine.connect()
    acquired = connection.execute(
        select(func.pg_try_advisory_lock(WORKER_ADVISORY_LOCK))
    ).scalar_one()
    if not acquired:
        connection.close()
        raise RuntimeError("Another SkillSwap reminder worker already holds the database lock.")
    return connection


def run_worker() -> None:
    if not smtp_is_configured():
        raise SMTPNotConfiguredError(
            "The reminder worker requires EMAIL_BACKEND=smtp, SMTP_HOST, and a sender email address."
        )
    lock_connection = _acquire_worker_lock()
    if engine.dialect.name == "postgresql" and lock_connection is None:
        raise RuntimeError("Could not acquire the reminder worker lock.")
    logger.info("SkillSwap reminder worker started; polling every %s seconds.", POLL_INTERVAL_SECONDS)
    try:
        while True:
            run_reminder_cycle()
            time_module.sleep(POLL_INTERVAL_SECONDS)
    finally:
        if lock_connection is not None:
            lock_connection.close()


async def reminder_worker() -> None:
    await asyncio.to_thread(run_worker)


def _test_email(recipient: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["To"] = recipient
    message["Subject"] = "SkillSwap SMTP connectivity test"
    message.set_content("This test message confirms that the configured SkillSwap SMTP service can deliver email.")
    send_email(message, settings)
    print(f"Test email accepted by the configured SMTP server for {recipient}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="SkillSwap exchange reminder worker and SMTP tools.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true", help="Run the persistent one-hour reminder worker.")
    mode.add_argument("--once", action="store_true", help="Run one reminder polling cycle.")
    mode.add_argument("--test-email", metavar="ADDRESS", help="Send a real SMTP connectivity test email.")
    args = parser.parse_args()
    if args.run:
        try:
            run_worker()
        except KeyboardInterrupt:
            logger.info("SkillSwap reminder worker stopped.")
    elif args.once:
        print(f"Successfully sent reminders: {run_reminder_cycle()}")
    else:
        _test_email(args.test_email)


if __name__ == "__main__":
    main()
