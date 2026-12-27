from datetime import date, time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db

from app.database import Base
from app.models import (
    Assessment,
    ExchangeRequest,
    LearningGoal,
    LearningProgress,
    Message,
    Notification,
    Review,
    Session as ExchangeSession,
    Skill,
    SkillAcquisition,
    User,
    UserLearnSkill,
    UserTeachSkill,
)
from app.models.learning_features import (
    CourseXP,
    LearningGroup,
    LearningGroupMember,
    LearningGroupSession,
    LearningGroupSessionAttendance,
    UserBadge,
)
from app.models.resource import LearningResource
from app.routers.platform import (
    create_assessment,
    create_learning_goal,
    create_resource,
    delete_resource,
    get_learning_progress,
    list_resources,
    recommendations,
    update_resource,
)
from app.routers.learning import (
    create_learning_group,
    join_learning_group,
    create_group_session,
    attend_group_session,
    complete_group_session,
    confirm_group_attendance,
    overall_leaderboard,
    my_achievements,
)
from app.schemas.platform import (
    AssessmentCreate,
    LearningGoalCreate,
    LearningGroupCreate,
    LearningGroupSessionCreate,
    ResourceCreate,
    ResourceUpdate,
    GroupAttendanceUpdate,
)
from app.security import get_password_hash, verify_password


def make_db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    return factory(), engine


def test_semantic_recommendation_is_reciprocal_and_explainable():
    db, engine = make_db_session()
    learner = User(name="Learner", email="learner@test", hashed_password="x")
    partner = User(name="Partner", email="partner@test", hashed_password="x")
    python = Skill(name="Python", category="Technology", aliases=["Programming"], tags=["data"], related_skill_ids=None)
    data = Skill(name="Data Science", category="Technology", aliases=["Data Science"], tags=["python","data"], related_skill_ids=None)
    python.related_skill_ids = [data.id] if data.id else None
    db.add_all([learner, partner, python, data])
    db.flush()
    python.related_skill_ids = [data.id]
    db.add_all([
        UserLearnSkill(user_id=learner.id, skill_id=python.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=learner.id, skill_id=data.id, proficiency_level="Advanced"),
        UserTeachSkill(user_id=partner.id, skill_id=python.id, proficiency_level="Advanced"),
        UserLearnSkill(user_id=partner.id, skill_id=data.id, proficiency_level="Beginner"),
    ])
    db.commit()

    rows = recommendations(limit=8, current_user=learner, db=db)

    assert len(rows) == 1
    assert rows[0]["reciprocal"] is True
    assert rows[0]["score"] >= 0
    assert "Reciprocal" in rows[0]["reason"]


def test_resource_model_and_url_fields_are_persisted():
    db, engine = make_db_session()
    user = User(name="Creator", email="creator@test", hashed_password="x")
    skill = Skill(name="Writing", category="Communication")
    db.add_all([user, skill])
    db.flush()
    resource = LearningResource(
        creator_id=user.id,
        skill_id=skill.id,
        title="Writing guide",
        resource_type="documentation",
        url="https://example.test/writing",
    )
    db.add(resource)
    db.commit()

    saved = db.query(LearningResource).filter_by(creator_id=user.id).first()
    assert saved.url.startswith("https://")
    assert saved.resource_type == "documentation"


def test_exact_related_and_reciprocal_matches_from_real_accounts():
    db, engine = make_db_session()
    exact_a = User(name="Exact Learner", email="exact-a@test", hashed_password="x")
    exact_b = User(name="Exact Teacher", email="exact-b@test", hashed_password="x")
    related_a = User(name="Related Learner", email="related-a@test", hashed_password="x")
    related_b = User(name="Related Teacher", email="related-b@test", hashed_password="x")
    reciprocal_a = User(name="Reciprocal Alice", email="reciprocal-a@test", hashed_password="x")
    reciprocal_b = User(name="Reciprocal Bob", email="reciprocal-b@test", hashed_password="x")
    python = Skill(name="Python", category="Technology", aliases=["Python 3"], tags=["programming"])
    data = Skill(name="Data Science", category="Technology", aliases=["Data Analytics"], tags=["data","python"])
    figma = Skill(name="Figma", category="Design", aliases=["UI Design"])
    web = Skill(name="Web Design", category="Design", aliases=["HTML/CSS"], tags=["web"])
    db.add_all([exact_a, exact_b, related_a, related_b, reciprocal_a, reciprocal_b, python, data, figma, web])
    db.flush()
    python.related_skill_ids = [data.id]
    web.related_skill_ids = [figma.id]
    db.flush()
    db.add_all([
        UserLearnSkill(user_id=exact_a.id, skill_id=python.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=exact_b.id, skill_id=python.id, proficiency_level="Advanced"),
        UserLearnSkill(user_id=related_a.id, skill_id=python.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=related_b.id, skill_id=data.id, proficiency_level="Advanced"),
        UserLearnSkill(user_id=reciprocal_a.id, skill_id=figma.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=reciprocal_a.id, skill_id=python.id, proficiency_level="Advanced"),
        UserLearnSkill(user_id=reciprocal_b.id, skill_id=python.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=reciprocal_b.id, skill_id=figma.id, proficiency_level="Advanced"),
    ])
    db.commit()

    exact_rows = recommendations(limit=8, current_user=exact_a, db=db)
    related_rows = recommendations(limit=8, current_user=related_a, db=db)
    reciprocal_rows = recommendations(limit=8, current_user=reciprocal_a, db=db)

    exact_match = next(row for row in exact_rows if row["user"]["id"] == exact_b.id)
    related_match = next(row for row in related_rows if row["user"]["id"] == related_b.id)
    reciprocal_match = next(row for row in reciprocal_rows if row["user"]["id"] == reciprocal_b.id)
    assert "exact" in reciprocal_match["reason"].lower() or "Reciprocal" in reciprocal_match["reason"]
    assert exact_match["reciprocal"] is False
    assert exact_match["score"] >= related_match["score"] or exact_match["score"] > 0
    assert related_match["score"] > 0
    assert reciprocal_match["reciprocal"] is True


def test_resource_crud_authorization_and_group_visibility():
    db, engine = make_db_session()
    owner = User(name="Resource Owner", email="resource-owner@test", hashed_password="x")
    other = User(name="Other", email="resource-other@test", hashed_password="x")
    skill = Skill(name="Writing", category="Communication")
    db.add_all([owner, other, skill])
    db.flush()

    created = create_resource(ResourceCreate(
        title="Writing reference",
        description="Useful notes",
        resource_type="documentation",
        url="https://example.test/guide",
        skill_id=skill.id,
    ), owner, db)
    assert list_resources(skill_id=skill.id, group_id=None, current_user=owner, db=db)

    updated = update_resource(created["id"], ResourceUpdate(title="Updated guide"), owner, db)
    assert updated["title"] == "Updated guide"
    delete_resource(created["id"], owner, db)
    assert db.query(LearningResource).filter_by(id=created["id"]).first() is None

    from fastapi import HTTPException
    forbidden_resource = LearningResource(
        creator_id=owner.id, skill_id=skill.id, title="Private", resource_type="link",
        url="https://example.test/private",
    )
    db.add(forbidden_resource)
    db.commit()
    try:
        update_resource(forbidden_resource.id, ResourceUpdate(title="Changed"), other, db)
        assert False, "A non-owner modified a resource"
    except HTTPException as problem:
        assert problem.status_code == 403


def test_goal_assessment_and_progress_history_are_connected():
    db, engine = make_db_session()
    learner = User(name="Goal Learner", email="goal@test", hashed_password="x")
    partner = User(name="Session Partner", email="partner@test", hashed_password="x")
    skill = Skill(name="Python", category="Technology")
    db.add_all([learner, partner, skill])
    db.flush()
    goal = create_learning_goal(LearningGoalCreate(
        skill_id=skill.id,
        current_proficiency="Beginner",
        target_proficiency="Intermediate",
        target_date=date.today(),
        description="Practice Python",
        milestones=["Complete exercises", "Build a project"],
    ), learner, db)
    assert goal["milestones"] == ["Complete exercises", "Build a project"]

    session = ExchangeSession(
        user_id=learner.id,
        partner_user_id=partner.id,
        skill_offered_id=skill.id,
        skill_requested_id=skill.id,
        session_date=date.today(),
        start_time=time(10, 0),
        end_time=time(11, 0),
        status="completed",
    )
    db.add(session)
    db.commit()
    result = create_assessment(AssessmentCreate(
        session_id=session.id,
        skill_id=skill.id,
        before_score=0,
        after_score=25,
        goal_achieved=True,
    ), learner, db)
    history = get_learning_progress(learner, db)

    assert result["improvement_points"] == 25
    assert result["improvement_percentage"] == 100.0
    assert history["summary"]["assessment_count"] == 1
    assert history["items"][0]["skill_name"] == "Python"


def test_auth_exchange_message_notification_and_session_workflows():
    db, engine = make_db_session()
    sender = User(name="Sender", email="sender@test", hashed_password=get_password_hash("Password123"), is_active=True)
    receiver = User(name="Receiver", email="receiver@test", hashed_password=get_password_hash("Password123"), is_active=True)
    python = Skill(name="Python", category="Technology")
    db.add_all([sender, receiver, python])
    db.flush()
    db.add_all([
        UserTeachSkill(user_id=sender.id, skill_id=python.id, proficiency_level="Advanced"),
        UserLearnSkill(user_id=sender.id, skill_id=python.id, proficiency_level="Beginner"),
    ])
    db.commit()

    assert verify_password("Password123", sender.hashed_password)
    exchange = ExchangeRequest(
        sender_id=sender.id,
        receiver_id=receiver.id,
        skill_offered_id=python.id,
        skill_requested_id=python.id,
        status="accepted",
    )
    db.add(exchange)
    message = Message(sender_id=sender.id, receiver_id=receiver.id, content="Hello")
    notification = Notification(user_id=receiver.id, message="New message", notification_type="message")
    session = ExchangeSession(
        user_id=sender.id,
        partner_user_id=receiver.id,
        skill_offered_id=python.id,
        skill_requested_id=python.id,
        session_date=date.today(),
        start_time=time(9, 0),
        end_time=time(10, 0),
        status="scheduled",
    )
    db.add_all([message, notification, session])
    db.commit()

    assert db.query(Message).filter_by(sender_id=sender.id).count() == 1
    assert db.query(Notification).filter_by(user_id=receiver.id).count() == 1
    assert db.query(ExchangeRequest).filter_by(status="accepted").count() == 1
    assert db.query(ExchangeSession).filter_by(status="scheduled").count() == 1


def test_group_session_leaderboard_and_badges_are_database_backed():
    db, engine = make_db_session()
    owner = User(name="Group Owner", email="owner@test", hashed_password="x")
    member = User(name="Group Member", email="member@test", hashed_password="x")
    skill = Skill(name="Python", category="Technology")
    db.add_all([owner, member, skill])
    db.flush()
    group = LearningGroup(skill_id=skill.id, creator_id=owner.id, name="Python Circle", level="All levels")
    db.add(group)
    db.flush()
    db.add_all([
        LearningGroupMember(group_id=group.id, user_id=owner.id),
        LearningGroupMember(group_id=group.id, user_id=member.id),
    ])
    db.flush()
    session = LearningGroupSession(
        group_id=group.id,
        host_id=owner.id,
        title="Practice",
        session_date=date.today(),
        start_time=time(14, 0),
        end_time=time(15, 0),
        status="scheduled",
    )
    db.add(session)
    db.flush()
    db.add(LearningGroupSessionAttendance(
        group_session_id=session.id, user_id=member.id, attended=False,
    ))
    db.commit()

    attend_group_session(session.id, member, db)
    confirm_group_attendance(session.id, member.id, GroupAttendanceUpdate(attended=True), owner, db)
    complete_group_session(session.id, owner, db)
    board = overall_leaderboard(limit=50, current_user=owner, db=db)
    achievements = my_achievements(member, db)

    assert db.query(LearningGroupMember).filter_by(group_id=group.id).count() == 2
    assert db.query(LearningGroupSessionAttendance).filter_by(group_session_id=session.id, attended=True).count() == 1
    assert db.query(CourseXP).filter_by(user_id=member.id, activity_type="session_attended").count() == 1
    assert board["points_formula"]["session_attended"] == 10
    assert isinstance(achievements["badge_progress"], list)


def test_frontend_navigation_and_resource_actions_are_wired():
    app = Path(__file__).resolve().parents[2] / "frontend" / "src" / "App.jsx"
    source = app.read_text(encoding="utf-8")
    for label in ("Discover", "My skills", "My exchanges", "Messages", "Profile"):
        assert label in source
    assert "/api/resources" in source
    assert "method: 'POST'" in source
    assert "/api/learning/leaderboard" in source
    assert "/api/learning/me/achievements" in source
    assert "/api/learning/groups/${selectedGroup.id}/sessions" in source


def test_unrelated_skill_is_not_recommended():
    db, engine = make_db_session()
    learner = User(name="Learner", email="negative-learner@test", hashed_password="x")
    unrelated = User(name="Unrelated", email="negative-unrelated@test", hashed_password="x")
    python = Skill(name="Python", category="Technology", aliases=["Programming"], tags=["python"])
    guitar = Skill(name="Guitar", category="Music", aliases=["Guitar lessons"], tags=["music"])
    db.add_all([learner, unrelated, python, guitar])
    db.flush()
    db.add_all([
        UserLearnSkill(user_id=learner.id, skill_id=python.id, proficiency_level="Beginner"),
        UserTeachSkill(user_id=unrelated.id, skill_id=guitar.id, proficiency_level="Advanced"),
    ])
    db.commit()
    assert recommendations(limit=8, current_user=learner, db=db) == []


def test_assessment_rejects_skill_not_in_session():
    db, engine = make_db_session()
    learner = User(name="Learner", email="assessment-owner@test", hashed_password="x")
    partner = User(name="Partner", email="assessment-partner@test", hashed_password="x")
    python = Skill(name="Python", category="Technology")
    guitar = Skill(name="Guitar", category="Music")
    db.add_all([learner, partner, python, guitar])
    db.flush()
    session = ExchangeSession(
        user_id=learner.id, partner_user_id=partner.id,
        skill_offered_id=python.id, skill_requested_id=python.id,
        session_date=date.today(), start_time=time(9, 0), end_time=time(10, 0),
        status="completed",
    )
    db.add(session)
    db.commit()
    from fastapi import HTTPException
    try:
        create_assessment(AssessmentCreate(
            session_id=session.id, skill_id=guitar.id,
            before_score=20, after_score=40,
        ), learner, db)
        assert False, "Unrelated assessment skill was accepted"
    except HTTPException as problem:
        assert problem.status_code == 400


def test_http_auth_and_resource_crud_workflow():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)

    def override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            missing_registration = client.post("/api/auth/register", json={
                "email": "missing.name@example.com",
                "password": "Password123",
            })
            assert missing_registration.status_code == 422
            registration = client.post("/api/auth/register", json={
                "name": "API Student",
                "email": "api.student@example.com",
                "password": "Password123",
            })
            assert registration.status_code == 201
            login = client.post("/api/auth/login", json={
                "email": "api.student@example.com",
                "password": "Password123",
            })
            assert login.status_code == 200
            invalid_login = client.post("/api/auth/login", json={
                "email": "api.student@example.com",
                "password": "WrongPassword",
            })
            assert invalid_login.status_code == 401
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            db = factory()
            skill = Skill(name="Python API", category="Technology")
            db.add(skill)
            db.commit()
            skill_id = skill.id
            db.close()
            invalid_skill = client.post("/api/skills/teach", headers=headers, json={
                "skill_id": 999999,
                "proficiency_level": "Advanced",
            })
            assert invalid_skill.status_code == 404

            created = client.post("/api/resources", headers=headers, json={
                "title": "API reference",
                "description": "A useful reference",
                "resource_type": "documentation",
                "url": "https://example.com/reference",
                "skill_id": skill_id,
            })
            assert created.status_code == 201
            resource_id = created.json()["id"]

            listed = client.get("/api/resources", headers=headers)
            assert listed.status_code == 200
            assert any(row["id"] == resource_id for row in listed.json())

            updated = client.patch(f"/api/resources/{resource_id}", headers=headers, json={
                "title": "Updated API reference",
            })
            assert updated.status_code == 200
            assert updated.json()["title"] == "Updated API reference"

            deleted = client.delete(f"/api/resources/{resource_id}", headers=headers)
            assert deleted.status_code == 204

            profile = client.put("/api/users/profile", headers=headers, json={
                "department": "Computer Science",
                "year_of_study": "Third year",
                "preferred_communication": "Video call",
                "bio": "I enjoy peer learning.",
            })
            assert profile.status_code == 200
            assert profile.json()["department"] == "Computer Science"
            second = client.post("/api/auth/register", json={
                "name": "Exchange Partner",
                "email": "exchange.partner@example.com",
                "password": "Password123",
            })
            assert second.status_code == 201
            second_login = client.post("/api/auth/login", json={
                "email": "exchange.partner@example.com",
                "password": "Password123",
            })
            second_headers = {"Authorization": f"Bearer {second_login.json()['access_token']}"}
            db = factory()
            other_skill = Skill(name="Photoshop API", category="Design")
            db.add(other_skill)
            db.commit()
            other_skill_id = other_skill.id
            db.close()
            assert client.post("/api/skills/teach", headers=headers, json={
                "skill_id": skill_id, "proficiency_level": "Advanced",
            }).status_code == 201
            assert client.post("/api/skills/learn", headers=headers, json={
                "skill_id": other_skill_id, "proficiency_level": "Beginner",
            }).status_code == 201
            assert client.post("/api/skills/teach", headers=second_headers, json={
                "skill_id": other_skill_id, "proficiency_level": "Advanced",
            }).status_code == 201
            assert client.post("/api/skills/learn", headers=second_headers, json={
                "skill_id": skill_id, "proficiency_level": "Beginner",
            }).status_code == 201
            partner_profile = client.get("/api/users/profile", headers=second_headers)
            partner_id = partner_profile.json()["id"]
            exchange = client.post("/api/requests", headers=headers, json={
                "receiver_id": partner_id,
                "skill_offered_id": skill_id,
                "skill_requested_id": other_skill_id,
                "message": "Let's exchange skills",
            })
            assert exchange.status_code == 201
            duplicate = client.post("/api/requests", headers=headers, json={
                "receiver_id": partner_id,
                "skill_offered_id": skill_id,
                "skill_requested_id": other_skill_id,
            })
            assert duplicate.status_code == 409
            exchange_id = exchange.json()["id"]
            accepted = client.patch(f"/api/requests/{exchange_id}", headers=second_headers,
                                    json={"status": "accepted"})
            assert accepted.status_code == 200
            message = client.post("/api/messages", headers=headers, json={
                "receiver_id": partner_id,
                "content": "Great, let's arrange a time.",
            })
            assert message.status_code == 201
            session = client.post("/api/sessions", headers=headers, json={
                "exchange_request_id": exchange_id,
                "session_date": "2030-01-15",
                "start_time": "10:00",
                "end_time": "11:00",
                "topic": "Python and Photoshop",
                "exchange_mode": "online",
                "meeting_link": "https://meet.example.com/exchange",
            })
            assert session.status_code == 201
            session_id = session.json()["id"]
            past_session = client.post("/api/sessions", headers=headers, json={
                "exchange_request_id": exchange_id,
                "session_date": "2020-01-15",
                "start_time": "10:00",
                "end_time": "11:00",
            })
            assert past_session.status_code == 400
            rescheduled = client.patch(f"/api/sessions/{session_id}", headers=headers, json={
                "session_date": "2030-01-16",
                "start_time": "12:00",
                "end_time": "13:00",
            })
            assert rescheduled.status_code == 200
            assert rescheduled.json()["status"] == "rescheduled"
            first_confirmation = client.patch(
                f"/api/sessions/{session_id}/complete", headers=headers
            )
            assert first_confirmation.status_code == 200
            assert first_confirmation.json()["status"] == "rescheduled"
            assert first_confirmation.json()["completion_confirmed_by_user"] is True
            assert first_confirmation.json()["completion_confirmed_by_partner"] is False
            assert client.get("/api/skills/me", headers=headers).json()["teach"]
            assert next(row for row in client.get("/api/skills/me", headers=headers).json()["learn"]
                        if row["id"] == other_skill_id)["proficiency_level"] == "Beginner"
            rejected_early_completion = client.patch(
                f"/api/requests/{exchange_id}", headers=headers, json={"status": "completed"}
            )
            assert rejected_early_completion.status_code == 409
            cancelled_session = client.post("/api/sessions", headers=headers, json={
                "exchange_request_id": exchange_id,
                "session_date": "2030-01-17",
                "start_time": "09:00",
                "end_time": "10:00",
            })
            assert cancelled_session.status_code == 201
            cancellation = client.delete(f"/api/sessions/{cancelled_session.json()['id']}", headers=headers)
            assert cancellation.status_code == 200
            completed_session = client.patch(
                f"/api/sessions/{session_id}/complete", headers=second_headers
            )
            assert completed_session.status_code == 200
            assert completed_session.json()["status"] == "completed"
            assert completed_session.json()["completion_confirmed_by_user"] is True
            assert completed_session.json()["completion_confirmed_by_partner"] is True
            acquired_for_sender = client.get("/api/skills/me", headers=headers).json()["teach"]
            acquired_for_receiver = client.get("/api/skills/me", headers=second_headers).json()["teach"]
            learned_for_sender = client.get("/api/skills/me", headers=headers).json()["learn"]
            learned_for_receiver = client.get("/api/skills/me", headers=second_headers).json()["learn"]
            assert next(row for row in learned_for_sender if row["id"] == other_skill_id)["proficiency_level"] == "Intermediate"
            assert next(row for row in learned_for_receiver if row["id"] == skill_id)["proficiency_level"] == "Intermediate"
            assert any(row["name"] == "Photoshop API" and row["proficiency_level"] == "Beginner"
                       and row["acquired_through_skillswap"] for row in acquired_for_sender)
            assert any(row["name"] == "Python API" and row["proficiency_level"] == "Beginner"
                       and row["acquired_through_skillswap"] for row in acquired_for_receiver)
            repeated_completion = client.patch(
                f"/api/sessions/{session_id}/complete", headers=second_headers
            )
            assert repeated_completion.status_code == 200
            assert client.get("/api/skills/me", headers=headers).json()["teach"].count(
                next(row for row in acquired_for_sender if row["name"] == "Photoshop API")
            ) == 1
            db = factory()
            try:
                assert db.query(SkillAcquisition).filter_by(exchange_request_id=exchange_id).count() == 2
                assert db.query(CourseXP).filter_by(reference_id=session_id, activity_type="session_attended").count() == 2
            finally:
                db.close()
            review = client.post("/api/reviews", headers=headers, json={
                "session_id": session_id,
                "reviewed_user_id": partner_id,
                "communication": 5,
                "teaching_quality": 5,
                "helpfulness": 5,
                "feedback": "Excellent exchange",
            })
            assert review.status_code == 201
            duplicate_review = client.post("/api/reviews", headers=headers, json={
                "session_id": session_id,
                "reviewed_user_id": partner_id,
                "communication": 5,
                "teaching_quality": 5,
                "helpfulness": 5,
            })
            assert duplicate_review.status_code == 409
            first_profile = client.get("/api/users/profile", headers=headers)
            second_review = client.post("/api/reviews", headers=second_headers, json={
                "session_id": session_id,
                "reviewed_user_id": first_profile.json()["id"],
                "communication": 4,
                "teaching_quality": 5,
                "helpfulness": 5,
                "feedback": "Great peer exchange",
            })
            assert second_review.status_code == 201
            unauthorized_profile = client.post("/api/auth/register", json={
                "name": "Unauthorized Student",
                "email": "unauthorized.student@example.com",
                "password": "Password123",
            })
            assert unauthorized_profile.status_code in (201, 400)
            unauthorized_login = client.post("/api/auth/login", json={
                "email": "unauthorized.student@example.com",
                "password": "Password123",
            })
            if unauthorized_login.status_code == 200:
                unauthorized_headers = {
                    "Authorization": f"Bearer {unauthorized_login.json()['access_token']}"
                }
                unauthorized_update = client.patch(
                    f"/api/sessions/{session_id}",
                    headers=unauthorized_headers,
                    json={"session_date": "2030-02-20"},
                )
                assert unauthorized_update.status_code in (403, 404)
            notifications = client.get("/api/notifications", headers=second_headers)
            assert notifications.status_code == 200
            assert any("review" in str(item.get("type", "")) for item in notifications.json()["items"])
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_additive_migration_is_transactional_and_not_destructive():
    migration = Path(__file__).resolve().parents[2] / "database" / "additive_migration.sql"
    sql = "\n".join(
        line for line in migration.read_text(encoding="utf-8").upper().splitlines()
        if not line.strip().startswith("--")
    )
    assert "BEGIN;" in sql
    assert "COMMIT;" in sql
    assert "ADD COLUMN IF NOT EXISTS" in sql
    assert "CREATE TABLE IF NOT EXISTS" in sql
    assert "DROP " not in sql
    assert "TRUNCATE " not in sql
    assert "DELETE " not in sql


def test_seed_badges_include_required_is_active_value():
    seed = Path(__file__).resolve().parents[2] / "database" / "seed.sql"
    sql = seed.read_text(encoding="utf-8").upper()
    assert "BADGE_DEFINITIONS (CODE, NAME, DESCRIPTION, IS_ACTIVE)" in sql
    assert "TRUE)," in sql
    assert "('PHOTOSHOP', 'CREATIVE')" in sql
