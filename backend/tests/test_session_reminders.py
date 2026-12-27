from datetime import date, datetime, time, timedelta, timezone
from email.message import EmailMessage

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as DbSession, sessionmaker

from app.database import Base
from app.models import (
    LearningGroup,
    LearningGroupMember,
    LearningGroupSession,
    Notification,
    ExchangeRequest,
    Session as ExchangeSession,
    Skill,
    User,
)
from app.routers.platform import list_notifications
from app.services import session_reminders


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        yield db
    engine.dispose()


def make_user(db: DbSession, name: str, email: str) -> User:
    user = User(name=name, email=email, hashed_password="test")
    db.add(user)
    db.flush()
    return user


def test_sends_individual_and_group_email_once_per_recipient(db_session):
    learner = make_user(db_session, "Learner", "learner@example.test")
    partner = make_user(db_session, "Partner", "partner@example.test")
    member = make_user(db_session, "Group member", "member@example.test")
    skill = Skill(name="Python", category="Technology")
    db_session.add(skill)
    db_session.flush()

    now = datetime(2026, 10, 8, 4, 30, tzinfo=timezone.utc)
    starts_at = now + timedelta(minutes=50)
    local_starts_at = starts_at.astimezone(session_reminders.APPLICATION_TIMEZONE)
    exchange = ExchangeRequest(
        sender_id=learner.id,
        receiver_id=partner.id,
        skill_offered_id=skill.id,
        skill_requested_id=skill.id,
        status="accepted",
    )
    db_session.add(exchange)
    db_session.flush()
    individual = ExchangeSession(
        user_id=learner.id,
        partner_user_id=partner.id,
        exchange_request_id=exchange.id,
        skill_offered_id=skill.id,
        session_date=local_starts_at.date(),
        start_time=local_starts_at.time(),
        end_time=(local_starts_at + timedelta(hours=1)).time(),
        meeting_link="https://example.test/individual",
        status="scheduled",
    )
    group = LearningGroup(skill_id=skill.id, creator_id=learner.id, name="Python Circle", level="Beginner")
    db_session.add_all([individual, group])
    db_session.flush()
    db_session.add_all([
        LearningGroupMember(group_id=group.id, user_id=learner.id),
        LearningGroupMember(group_id=group.id, user_id=member.id),
        LearningGroupSession(
            group_id=group.id,
            host_id=learner.id,
            title="Python practice",
            session_date=local_starts_at.date(),
            start_time=local_starts_at.time(),
            end_time=(local_starts_at + timedelta(hours=1)).time(),
            meeting_link="https://example.test/group",
            status="scheduled",
        ),
    ])
    db_session.commit()

    sent: list[EmailMessage] = []
    assert session_reminders.send_due_session_reminders(db_session, now, sent.append) == 4
    assert session_reminders.send_due_session_reminders(db_session, now, sent.append) == 0
    assert len(sent) == 4
    assert {message["To"] for message in sent} == {
        "learner@example.test", "partner@example.test", "member@example.test",
    }
    assert all("Python" in message.get_content() for message in sent)
    assert any("https://example.test/individual" in message.get_content() for message in sent)
    assert any("https://example.test/group" in message.get_content() for message in sent)
    assert db_session.query(Notification).filter_by(
        notification_type=session_reminders.EMAIL_MARKER_TYPE,
    ).count() == 2
    assert db_session.query(session_reminders.SessionReminder).filter_by(status="sent").count() == 2
    db_session.add(Notification(user_id=learner.id, message="Your Python session starts soon.", notification_type="session_reminder"))
    db_session.commit()
    notification_feed = list_notifications(learner, db_session)
    assert [item["message"] for item in notification_feed["items"]] == ["Your Python session starts soon."]


def test_smtp_delivery_uses_registered_recipient_and_message_details(monkeypatch):
    captured = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            captured.update(host=host, port=port)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def starttls(self):
            captured["tls"] = True

        def login(self, username, password):
            captured["login"] = (username, password)

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(session_reminders.smtplib, "SMTP", FakeSMTP)
    settings = session_reminders.Settings(
        EMAIL_BACKEND="smtp",
        SMTP_HOST="smtp.example.test",
        SMTP_PORT=587,
        SMTP_USERNAME="mailer",
        SMTP_PASSWORD="test-password",
        SMTP_FROM_EMAIL=None,
        EMAIL_FROM="noreply@example.test",
        SMTP_USE_TLS=True,
    )
    message = session_reminders._email_content(
        recipient="registered@example.test",
        student_name="Learner",
        partner_name="Teacher",
        skill_exchange="Spanish",
        exchange_mode="online",
        location=None,
        session_id=42,
        starts_at=datetime(2026, 10, 8, 5, 30, tzinfo=timezone.utc),
        meeting_link="https://example.test/meet",
        recipient_user_id=7,
    )

    session_reminders.send_email(message, settings)

    assert captured["host"] == "smtp.example.test"
    assert captured["tls"] is True
    assert captured["login"] == ("mailer", "test-password")
    delivered = captured["message"]
    assert delivered["To"] == "registered@example.test"
    assert delivered["From"] == "noreply@example.test"
    assert "Spanish" in delivered.get_content()
    assert "October 08, 2026" in delivered.get_content()
    assert "11:00 AM Asia/Kolkata" in delivered.get_content()
    assert "https://example.test/meet" in delivered.get_content()


def test_preview_at_future_time_never_sends_or_records(db_session):
    user = make_user(db_session, "Learner", "learner@example.test")
    skill = Skill(name="Guitar", category="Music")
    db_session.add(skill)
    db_session.flush()
    starts_at = datetime(2026, 10, 8, 11, 0)
    partner = make_user(db_session, "Teacher", "teacher@example.test")
    exchange = ExchangeRequest(
        sender_id=user.id,
        receiver_id=partner.id,
        skill_offered_id=skill.id,
        skill_requested_id=skill.id,
        status="accepted",
    )
    db_session.add(exchange)
    db_session.flush()
    db_session.add(ExchangeSession(
        user_id=user.id,
        partner_user_id=partner.id,
        exchange_request_id=exchange.id,
        skill_offered_id=skill.id,
        session_date=date(2026, 10, 8),
        start_time=time(11, 0),
        end_time=time(12, 0),
        status="scheduled",
    ))
    db_session.commit()

    message = session_reminders.preview_next_reminder(
        db_session, now=datetime(2026, 10, 8, 4, 10, tzinfo=timezone.utc)
    )

    assert message is not None
    assert message["To"] == "learner@example.test"
    assert "Guitar" in message.get_content()
    assert db_session.query(Notification).filter_by(
        notification_type=session_reminders.EMAIL_MARKER_TYPE,
    ).count() == 0


def test_failed_reminder_retries_after_backoff_without_duplicate_success(db_session):
    learner = make_user(db_session, "Retry Learner", "retry-learner@example.test")
    partner = make_user(db_session, "Retry Partner", "retry-partner@example.test")
    skill = Skill(name="Guitar", category="Music")
    db_session.add(skill)
    db_session.flush()
    exchange = ExchangeRequest(
        sender_id=learner.id,
        receiver_id=partner.id,
        skill_offered_id=skill.id,
        skill_requested_id=skill.id,
        status="accepted",
    )
    db_session.add(exchange)
    db_session.flush()
    now = datetime(2026, 10, 8, 4, 30, tzinfo=timezone.utc)
    local_start = (now + timedelta(minutes=50)).astimezone(session_reminders.APPLICATION_TIMEZONE)
    db_session.add(ExchangeSession(
        user_id=learner.id,
        partner_user_id=partner.id,
        exchange_request_id=exchange.id,
        skill_offered_id=skill.id,
        session_date=local_start.date(),
        start_time=local_start.time(),
        end_time=(local_start + timedelta(hours=1)).time(),
        status="scheduled",
    ))
    db_session.commit()

    calls = []

    def fail_once(message):
        calls.append(message)
        if len(calls) == 1:
            raise ConnectionError("temporary SMTP failure")

    assert session_reminders.send_due_session_reminders(db_session, now, fail_once) == 1
    assert session_reminders.send_due_session_reminders(
        db_session, now + timedelta(minutes=4), fail_once
    ) == 0
    assert session_reminders.send_due_session_reminders(
        db_session, now + timedelta(minutes=5), fail_once
    ) == 1
    assert session_reminders.send_due_session_reminders(
        db_session, now + timedelta(minutes=6), fail_once
    ) == 0
    reminders = db_session.query(session_reminders.SessionReminder).all()
    assert len(reminders) == 2
    assert all(reminder.status == "sent" for reminder in reminders)
    assert sorted(reminder.attempt_count for reminder in reminders) == [1, 2]
    assert len(calls) == 3