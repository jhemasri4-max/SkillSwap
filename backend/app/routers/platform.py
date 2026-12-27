from __future__ import annotations

from datetime import date

from sqlalchemy import func, or_
from sqlalchemy.orm import Session as DbSession

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.database import get_db
from app.models.assessment import Assessment
from app.models.availability import Availability
from app.models.exchange_request import ExchangeRequest
from app.models.learning_features import CourseXP, LearningGroupMember, LearningGroupSessionAttendance, UserBadge, UserBlock
from app.models.resource import LearningResource
from app.models.learning_progress import LearningProgress
from app.models.learning_goal import LearningGoal
from app.models.match import Match
from app.models.message import Message
from app.models.notification import Notification
from app.models.review import Review
from app.models.session import Session as ExchangeSession
from app.models.session_reminder import SessionReminder
from app.models.skill import Skill
from app.models.skill import SkillSuggestion
from app.models.skill_acquisition import SkillAcquisition
from app.models.user import User
from app.models.user_learn_skill import UserLearnSkill
from app.models.user_teach_skill import UserTeachSkill
from app.schemas.platform import (
    AssessmentCreate,
    ExchangeRequestCreate,
    ExchangeRequestUpdate,
    LearningGoalCreate,
    LearningGoalRead,
    LearningGoalUpdate,
    MessageCreate,
    ReviewCreate,
    SessionUpdate,
    ResourceCreate,
    ResourceUpdate,
    SessionCreate,
    SkillLinkCreate,
    SkillSuggestionCreate,
)
from app.security import get_current_user
from app.services.session_reminders import smtp_is_configured
from app.timezones import exchange_start_utc, local_exchange_start_to_utc

router = APIRouter(tags=["platform"])

DEFAULT_SKILLS = [
    ("Python", "Technology"), ("JavaScript", "Technology"), ("Web design", "Design"),
    ("Data analysis", "Technology"), ("Photography", "Creative"), ("Graphic design", "Design"),
    ("Spanish", "Language"), ("French", "Language"), ("Public speaking", "Communication"),
    ("Writing", "Communication"), ("Guitar", "Music"), ("Piano", "Music"),
    ("Cooking", "Lifestyle"), ("Digital marketing", "Business"), ("Video editing", "Creative"),
]
PROFICIENCY_LEVELS = ("Beginner", "Intermediate", "Advanced", "Expert")
PROFICIENCY_RANK = {level: rank for rank, level in enumerate(PROFICIENCY_LEVELS)}


def serialize_skill(skill: Skill) -> dict:
    return {"id": skill.id, "name": skill.name, "category": skill.category, "description": skill.description}


def serialize_request(exchange: ExchangeRequest, db: DbSession) -> dict:
    sender = db.get(User, exchange.sender_id)
    receiver = db.get(User, exchange.receiver_id)
    offered = db.get(Skill, exchange.skill_offered_id) if exchange.skill_offered_id else None
    requested = db.get(Skill, exchange.skill_requested_id) if exchange.skill_requested_id else None
    return {
        "id": exchange.id,
        "sender_id": exchange.sender_id,
        "sender_name": sender.name if sender else "Member",
        "receiver_id": exchange.receiver_id,
        "receiver_name": receiver.name if receiver else "Member",
        "skill_offered": serialize_skill(offered) if offered else None,
        "skill_requested": serialize_skill(requested) if requested else None,
        "message": exchange.message,
        "status": exchange.status,
        "created_at": exchange.created_at,
    }


def create_notification(db: DbSession, user_id: int, message: str, notification_type: str) -> None:
    db.add(Notification(user_id=user_id, message=message, notification_type=notification_type))


def exchange_request_for_session(db: DbSession, session: ExchangeSession) -> ExchangeRequest | None:
    if session.exchange_request_id:
        exchange = db.get(ExchangeRequest, session.exchange_request_id)
        if exchange and {exchange.sender_id, exchange.receiver_id} == {session.user_id, session.partner_user_id}:
            return exchange
        return None

    candidates = db.query(ExchangeRequest).filter(
        ExchangeRequest.status.in_(["accepted", "completed"]),
        or_(
            (ExchangeRequest.sender_id == session.user_id) & (ExchangeRequest.receiver_id == session.partner_user_id),
            (ExchangeRequest.sender_id == session.partner_user_id) & (ExchangeRequest.receiver_id == session.user_id),
        ),
    ).all()
    matching = [
        exchange
        for exchange in candidates
        if exchange.skill_offered_id == session.skill_offered_id
        and exchange.skill_requested_id == session.skill_requested_id
    ]
    return matching[0] if len(matching) == 1 else None


def serialize_learning_goal(goal: LearningGoal, skill: Skill) -> dict:
    if goal.status == "completed":
        progress = 100
    else:
        target_rank = PROFICIENCY_RANK[goal.target_proficiency]
        progress = round((PROFICIENCY_RANK[goal.current_proficiency] + 1) / (target_rank + 1) * 100)
    return {
        "id": goal.id,
        "skill_id": goal.skill_id,
        "skill_name": skill.name,
        "current_proficiency": goal.current_proficiency,
        "target_proficiency": goal.target_proficiency,
        "target_date": goal.target_date,
        "description": goal.description,
        "status": goal.status,
        "progress_percentage": min(100, progress),
        "milestones": goal.milestones or [],
    }


@router.get("/skills")
def list_skills(db: DbSession = Depends(get_db)) -> list[dict]:
    skills = db.query(Skill).order_by(Skill.category, Skill.name).all()
    if not skills:
        db.add_all([Skill(name=name, category=category) for name, category in DEFAULT_SKILLS])
        db.commit()
        skills = db.query(Skill).order_by(Skill.category, Skill.name).all()
    return [serialize_skill(skill) for skill in skills]


@router.post("/skills/suggest", status_code=status.HTTP_201_CREATED)
def suggest_skill(payload: SkillSuggestionCreate, current_user: User = Depends(get_current_user),
                 db: DbSession = Depends(get_db)) -> dict:
    name = payload.name.strip()
    existing = db.query(Skill).filter(func.lower(Skill.name) == name.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="This skill already exists in the catalog")
    pending = db.query(SkillSuggestion).filter(
        SkillSuggestion.user_id == current_user.id,
        func.lower(SkillSuggestion.name) == name.lower(),
        SkillSuggestion.status == "pending",
    ).first()
    if pending:
        raise HTTPException(status_code=409, detail="You already suggested this skill")
    suggestion = SkillSuggestion(user_id=current_user.id, name=name, category=payload.category)
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return {"id": suggestion.id, "name": suggestion.name, "status": suggestion.status}


@router.get("/skills/me")
def my_skills(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    teach_links = db.query(UserTeachSkill).filter(UserTeachSkill.user_id == current_user.id).all()
    learn_links = db.query(UserLearnSkill).filter(UserLearnSkill.user_id == current_user.id).all()
    acquisitions = db.query(SkillAcquisition).filter(
        SkillAcquisition.user_id == current_user.id,
        SkillAcquisition.was_already_teaching.is_(False),
    ).order_by(SkillAcquisition.created_at.desc()).all()
    acquired_by_skill = {}
    for acquisition in acquisitions:
        acquired_by_skill.setdefault(acquisition.skill_id, acquisition)
    return {
        "teach": [
            {
                **serialize_skill(db.get(Skill, link.skill_id)),
                "link_id": link.id,
                "proficiency_level": link.proficiency_level,
                "acquired_through_skillswap": link.skill_id in acquired_by_skill,
                "acquired_at": acquired_by_skill[link.skill_id].created_at if link.skill_id in acquired_by_skill else None,
            }
            for link in teach_links
        ],
        "learn": [{**serialize_skill(db.get(Skill, link.skill_id)), "link_id": link.id, "proficiency_level": link.proficiency_level} for link in learn_links],
    }


def add_skill_link(link_model, user_id: int, payload: SkillLinkCreate, db: DbSession) -> dict:
    skill = db.get(Skill, payload.skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    existing = db.query(link_model).filter_by(user_id=user_id, skill_id=payload.skill_id).first()
    if existing:
        existing.proficiency_level = payload.proficiency_level
        link = existing
    else:
        link = link_model(user_id=user_id, skill_id=payload.skill_id, proficiency_level=payload.proficiency_level)
        db.add(link)
    db.commit()
    db.refresh(link)
    return {**serialize_skill(skill), "link_id": link.id, "proficiency_level": link.proficiency_level}


@router.post("/skills/teach", status_code=status.HTTP_201_CREATED)
def add_teaching_skill(payload: SkillLinkCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    return add_skill_link(UserTeachSkill, current_user.id, payload, db)


@router.post("/skills/learn", status_code=status.HTTP_201_CREATED)
def add_learning_skill(payload: SkillLinkCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    return add_skill_link(UserLearnSkill, current_user.id, payload, db)


@router.delete("/skills/teach/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_teaching_skill(link_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    link = db.query(UserTeachSkill).filter_by(id=link_id, user_id=current_user.id).first()
    if not link:
        raise HTTPException(status_code=404, detail="Skill link not found")
    db.delete(link)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/skills/learn/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_learning_skill(link_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    link = db.query(UserLearnSkill).filter_by(id=link_id, user_id=current_user.id).first()
    if not link:
        raise HTTPException(status_code=404, detail="Skill link not found")
    db.delete(link)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/learning-goals", response_model=list[LearningGoalRead])
def list_learning_goals(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    goals = db.query(LearningGoal).filter_by(user_id=current_user.id).order_by(
        LearningGoal.target_date.asc(), LearningGoal.created_at.desc()
    ).all()
    return [serialize_learning_goal(goal, db.get(Skill, goal.skill_id)) for goal in goals]


@router.post("/learning-goals", response_model=LearningGoalRead, status_code=status.HTTP_201_CREATED)
def create_learning_goal(
    payload: LearningGoalCreate,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    skill = db.get(Skill, payload.skill_id)
    if not skill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Skill not found")
    if payload.target_date < date.today():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Target date must be today or later")
    if PROFICIENCY_RANK[payload.target_proficiency] <= PROFICIENCY_RANK[payload.current_proficiency]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Target proficiency must be higher than current proficiency",
        )
    goal = LearningGoal(
        user_id=current_user.id,
        skill_id=skill.id,
        current_proficiency=payload.current_proficiency,
        target_proficiency=payload.target_proficiency,
        target_date=payload.target_date,
        description=payload.description,
        milestones=payload.milestones,
        status="active",
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return serialize_learning_goal(goal, skill)


@router.patch("/learning-goals/{goal_id}", response_model=LearningGoalRead)
def update_learning_goal(
    goal_id: int,
    payload: LearningGoalUpdate,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    goal = db.query(LearningGoal).filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning goal not found")
    original_status = goal.status
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(goal, field, value)
    if goal.status == "completed":
        goal.current_proficiency = goal.target_proficiency
    elif PROFICIENCY_RANK[goal.current_proficiency] > PROFICIENCY_RANK[goal.target_proficiency]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Current proficiency cannot be higher than the target proficiency",
        )
    elif PROFICIENCY_RANK[goal.current_proficiency] == PROFICIENCY_RANK[goal.target_proficiency]:
        goal.status = "completed"
    if goal.target_date < date.today() and goal.status == "active":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Active goal target date must be today or later")
    if goal.status == "completed" and original_status != "completed":
        db.add(CourseXP(user_id=current_user.id, skill_id=goal.skill_id, activity_type="goal_completed", points=25, reference_id=goal.id))
        if not db.query(UserBadge).filter_by(user_id=current_user.id, badge_code="course_finisher").first():
            db.add(UserBadge(user_id=current_user.id, badge_code="course_finisher", badge_name="Course Finisher"))
        create_notification(db, current_user.id, f"You completed your {db.get(Skill, goal.skill_id).name} learning goal.", "goal_milestone")
    db.commit()
    db.refresh(goal)
    return serialize_learning_goal(goal, db.get(Skill, goal.skill_id))


@router.delete("/learning-goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_learning_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> Response:
    goal = db.query(LearningGoal).filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning goal not found")
    db.delete(goal)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/recommendations")
def recommendations(
    limit: int = Query(default=8, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    # Configurable, transparent rule-based score. Values add to 100 when every
    # positive signal is present; semantic and category matches never replace
    # exact skill matches.
    weights = {
        "exact_skill": 50,
        "semantic_skill": 30,
        "reciprocal": 10,
        "rating": 5,
        "completed_outcome": 5,
        "assessment_improvement": 5,
        "feedback": 5,
        "negative_history_penalty": 5,
    }

    def normalized_skill_text(skill: Skill) -> set[str]:
        parts = [*(skill.aliases or []), *(skill.tags or [])]
        return {part.lower().strip() for part in parts if part and part.strip()}

    def skill_relationship(left_id: int, right_id: int, left: Skill, right: Skill) -> str:
        if left_id == right_id:
            return "exact"
        if right_id in (left.related_skill_ids or []) or left_id in (right.related_skill_ids or []):
            return "semantic"
        if normalized_skill_text(left) & normalized_skill_text(right):
            return "semantic"
        return "none"

    my_teach = {row.skill_id: row for row in db.query(UserTeachSkill).filter_by(user_id=current_user.id).all()}
    my_learn = {row.skill_id: row for row in db.query(UserLearnSkill).filter_by(user_id=current_user.id).all()}
    if not my_teach and not my_learn:
        return []

    blocked = {
        request.receiver_id if request.sender_id == current_user.id else request.sender_id
        for request in db.query(ExchangeRequest).filter(
            or_(ExchangeRequest.sender_id == current_user.id, ExchangeRequest.receiver_id == current_user.id),
            ExchangeRequest.status.in_(["pending", "accepted"]),
        ).all()
    }
    blocked.update(row.blocked_id for row in db.query(UserBlock).filter_by(blocker_id=current_user.id).all())
    blocked.update(row.blocker_id for row in db.query(UserBlock).filter_by(blocked_id=current_user.id).all())
    candidates = db.query(User).filter(User.id != current_user.id, User.is_active.is_(True)).all()
    results = []
    for candidate in candidates:
        if candidate.id in blocked:
            continue
        candidate_teach = {row.skill_id for row in db.query(UserTeachSkill).filter_by(user_id=candidate.id).all()}
        candidate_learn = {row.skill_id for row in db.query(UserLearnSkill).filter_by(user_id=candidate.id).all()}
        they_can_teach: set[int] = set()
        i_can_teach: set[int] = set()
        match_types: dict[int, str] = {}
        for candidate_skill_id in candidate_teach:
            candidate_skill = db.get(Skill, candidate_skill_id)
            for desired_id in my_learn:
                desired = db.get(Skill, desired_id)
                if candidate_skill and desired:
                    relation = skill_relationship(candidate_skill_id, desired_id, candidate_skill, desired)
                    if relation != "none":
                        they_can_teach.add(desired_id)
                        match_types[desired_id] = relation
        for my_skill_id in my_teach:
            my_skill = db.get(Skill, my_skill_id)
            for desired_id in candidate_learn:
                candidate_desired = db.get(Skill, desired_id)
                if my_skill and candidate_desired:
                    relation = skill_relationship(my_skill_id, desired_id, my_skill, candidate_desired)
                    if relation != "none":
                        i_can_teach.add(desired_id)
                        match_types.setdefault(desired_id, relation)
        if not they_can_teach and not i_can_teach:
            continue
        reciprocal = bool(they_can_teach and i_can_teach)
        types = list(match_types.values())
        exact_count = types.count("exact")
        semantic_count = types.count("semantic")
        skill_fit = (
            weights["exact_skill"] if exact_count else 0
            + (weights["semantic_skill"] if semantic_count else 0)
        )
        review_rows = db.query(Review).filter_by(reviewed_user_id=candidate.id).all()
        ratings = [row.rating for row in review_rows if row.rating is not None]
        rating_signal = weights["rating"] * (sum(ratings) / len(ratings) / 5.0) if ratings else 0
        feedback_signal = weights["feedback"] if review_rows else 0
        total_sessions = db.query(ExchangeSession).filter(
            or_(ExchangeSession.user_id == candidate.id, ExchangeSession.partner_user_id == candidate.id)
        ).count()
        completed_sessions = db.query(ExchangeSession).filter(
            ExchangeSession.status == "completed",
            or_(ExchangeSession.user_id == candidate.id, ExchangeSession.partner_user_id == candidate.id),
        ).count()
        outcome_signal = weights["completed_outcome"] * (completed_sessions / total_sessions) if total_sessions else 0
        progress_rows = db.query(LearningProgress).filter_by(user_id=candidate.id).all()
        improved = sum(row.after_score > row.before_score for row in progress_rows)
        improvement_signal = weights["assessment_improvement"] * (improved / len(progress_rows)) if progress_rows else 0
        failed = sum(row.after_score <= row.before_score for row in progress_rows)
        failed_penalty = weights["negative_history_penalty"] if progress_rows and failed > improved else 0
        my_availability = db.query(Availability).filter_by(user_id=current_user.id).all()
        candidate_availability = db.query(Availability).filter_by(user_id=candidate.id).all()
        availability_overlap = any(
            mine.day_of_week == theirs.day_of_week
            and mine.start_time < theirs.end_time
            and theirs.start_time < mine.end_time
            for mine in my_availability
            for theirs in candidate_availability
        )
        availability_signal = 5 if availability_overlap or not my_availability or not candidate_availability else 0
        rank = {"Beginner": 1, "Intermediate": 2, "Advanced": 3, "Expert": 4}
        candidate_teach_rows = db.query(UserTeachSkill).filter_by(user_id=candidate.id).all()
        proficiency_signal = 0
        desired_teach_ids = set(my_learn)
        relevant_levels = [
            rank.get(row.proficiency_level, 2)
            for row in candidate_teach_rows
            if row.skill_id in desired_teach_ids
        ]
        if relevant_levels:
            proficiency_signal = 5 if max(relevant_levels) >= 3 else 3
        score = round(min(100, max(0, skill_fit + (weights["reciprocal"] if reciprocal else 0)
                                 + rating_signal + feedback_signal + outcome_signal + improvement_signal
                                 + availability_signal + proficiency_signal - failed_penalty)), 1)
        give_names = [db.get(Skill, skill_id).name for skill_id in sorted(they_can_teach) if db.get(Skill, skill_id)]
        receive_names = [db.get(Skill, skill_id).name for skill_id in sorted(i_can_teach) if db.get(Skill, skill_id)]
        reason_parts = []
        if reciprocal:
            reason_parts.append("Reciprocal exchange: you can both teach and learn")
        if exact_count:
            reason_parts.append(f"{exact_count} exact skill match")
        if semantic_count:
            reason_parts.append(f"{semantic_count} related-skill match")
        if ratings:
            reason_parts.append(f"Peer rating {sum(ratings) / len(ratings):.1f}/5")
        if total_sessions:
            reason_parts.append(f"{completed_sessions}/{total_sessions} sessions completed")
        if improved:
            reason_parts.append("Positive learning assessment history")
        reason = "; ".join(reason_parts) or "One-way learning opportunity"
        match = db.query(Match).filter_by(user_id=current_user.id, matched_user_id=candidate.id).first()
        if match is None:
            match = Match(user_id=current_user.id, matched_user_id=candidate.id)
            db.add(match)
        match.match_score = score
        match.matched_skills = give_names + receive_names
        match.reason = reason
        results.append({
            "user": {"id": candidate.id, "name": candidate.name, "location": candidate.location,
                     "bio": candidate.bio, "department": candidate.department,
                     "year_of_study": candidate.year_of_study,
                     "preferred_communication": candidate.preferred_communication,
                     "profile_picture": candidate.profile_picture,
                     "rating": candidate.rating, "completed_sessions": candidate.completed_sessions},
            "score": score,
            "reciprocal": reciprocal,
            "can_teach_you": give_names,
            "can_learn_from_you": receive_names,
            "reason": match.reason,
        })
    db.commit()
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:limit]


@router.get("/requests")
def list_requests(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    rows = db.query(ExchangeRequest).filter(
        or_(ExchangeRequest.sender_id == current_user.id, ExchangeRequest.receiver_id == current_user.id)
    ).order_by(ExchangeRequest.created_at.desc()).all()
    return [serialize_request(row, db) for row in rows]


@router.get("/messages/conversations")
def list_conversations(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    messages = db.query(Message).filter(
        or_(Message.sender_id == current_user.id, Message.receiver_id == current_user.id)
    ).order_by(Message.created_at.desc()).all()
    latest: dict[int, Message] = {}
    unread: dict[int, int] = {}
    for message in messages:
        partner_id = message.receiver_id if message.sender_id == current_user.id else message.sender_id
        latest.setdefault(partner_id, message)
        if message.receiver_id == current_user.id and not message.is_read:
            unread[partner_id] = unread.get(partner_id, 0) + 1
    accepted = db.query(ExchangeRequest).filter(
        ExchangeRequest.status.in_(["accepted", "completed"]),
        or_(ExchangeRequest.sender_id == current_user.id, ExchangeRequest.receiver_id == current_user.id),
    ).all()
    for exchange in accepted:
        partner_id = exchange.receiver_id if exchange.sender_id == current_user.id else exchange.sender_id
        latest.setdefault(partner_id, None)
    result = []
    for partner_id, last_message in latest.items():
        partner = db.get(User, partner_id)
        if partner:
            result.append({
                "user": {"id": partner.id, "name": partner.name, "profile_picture": partner.profile_picture},
                "last_message": last_message.content if last_message else None,
                "last_message_at": last_message.created_at if last_message else None,
                "unread_count": unread.get(partner_id, 0),
            })
    result.sort(key=lambda item: item["last_message_at"].isoformat() if item["last_message_at"] else "", reverse=True)
    return result


@router.get("/messages/{partner_id}")
def get_conversation(partner_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    partner = db.get(User, partner_id)
    if not partner or partner.id == current_user.id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    exchange = db.query(ExchangeRequest).filter(
        ExchangeRequest.status.in_(["accepted", "completed"]),
        or_(
            (ExchangeRequest.sender_id == current_user.id) & (ExchangeRequest.receiver_id == partner_id),
            (ExchangeRequest.sender_id == partner_id) & (ExchangeRequest.receiver_id == current_user.id),
        ),
    ).first()
    if not exchange:
        raise HTTPException(status_code=403, detail="Messaging is available only for exchange partners")
    rows = db.query(Message).filter(
        or_(
            (Message.sender_id == current_user.id) & (Message.receiver_id == partner_id),
            (Message.sender_id == partner_id) & (Message.receiver_id == current_user.id),
        )
    ).order_by(Message.created_at.asc()).all()
    for message in rows:
        if message.receiver_id == current_user.id:
            message.is_read = True
    db.commit()
    return [{"id": row.id, "sender_id": row.sender_id, "receiver_id": row.receiver_id,
             "content": row.content, "is_read": row.is_read, "created_at": row.created_at} for row in rows]


@router.post("/messages", status_code=status.HTTP_201_CREATED)
def send_message(payload: MessageCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    receiver = db.get(User, payload.receiver_id)
    if not receiver or receiver.id == current_user.id:
        raise HTTPException(status_code=404, detail="Member not found")
    accepted = db.query(ExchangeRequest).filter(
        ExchangeRequest.status.in_(["accepted", "completed"]),
        or_(
            (ExchangeRequest.sender_id == current_user.id) & (ExchangeRequest.receiver_id == receiver.id),
            (ExchangeRequest.sender_id == receiver.id) & (ExchangeRequest.receiver_id == current_user.id),
        ),
    ).first()
    if not accepted:
        raise HTTPException(status_code=403, detail="Messaging is available only for accepted skill exchanges")
    message = Message(sender_id=current_user.id, receiver_id=receiver.id, content=payload.content.strip())
    if not message.content:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    db.add(message)
    create_notification(db, receiver.id, f"{current_user.name} sent you a message.", "message")
    db.commit()
    db.refresh(message)
    return {"id": message.id, "sender_id": message.sender_id, "receiver_id": message.receiver_id,
            "content": message.content, "is_read": message.is_read, "created_at": message.created_at}


@router.get("/notifications")
def list_notifications(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    visible_notifications = db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.notification_type != "session_reminder_email",
    )
    rows = visible_notifications.order_by(Notification.created_at.desc()).limit(30).all()
    unread_count = visible_notifications.filter(Notification.is_read.is_(False)).count()
    return {"items": [{"id": row.id, "message": row.message, "type": row.notification_type,
                       "is_read": row.is_read, "created_at": row.created_at} for row in rows],
            "unread_count": unread_count}


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    notification = db.query(Notification).filter_by(id=notification_id, user_id=current_user.id).first()
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.is_read = True
    db.commit()
    return {"id": notification.id, "is_read": notification.is_read}


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_request(payload: ExchangeRequestCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if payload.receiver_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot request an exchange with yourself")
    receiver = db.get(User, payload.receiver_id)
    offered = db.get(Skill, payload.skill_offered_id)
    requested = db.get(Skill, payload.skill_requested_id)
    if not receiver or not offered or not requested:
        raise HTTPException(status_code=404, detail="Member or skill not found")
    has_offer = db.query(UserTeachSkill).filter_by(user_id=current_user.id, skill_id=offered.id).first()
    has_request = db.query(UserLearnSkill).filter_by(user_id=current_user.id, skill_id=requested.id).first()
    partner_offer = db.query(UserTeachSkill).filter_by(user_id=receiver.id, skill_id=requested.id).first()
    partner_request = db.query(UserLearnSkill).filter_by(user_id=receiver.id, skill_id=offered.id).first()
    if not (has_offer and has_request and partner_offer):
        raise HTTPException(status_code=400, detail="This exchange does not match the listed teaching and learning skills")
    existing = db.query(ExchangeRequest).filter(
        or_(
            (ExchangeRequest.sender_id == current_user.id) & (ExchangeRequest.receiver_id == receiver.id),
            (ExchangeRequest.sender_id == receiver.id) & (ExchangeRequest.receiver_id == current_user.id),
        ),
        ExchangeRequest.status.in_(["pending", "accepted"]),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="An active request already exists")
    exchange = ExchangeRequest(sender_id=current_user.id, receiver_id=receiver.id,
        skill_offered_id=offered.id, skill_requested_id=requested.id, message=payload.message)
    db.add(exchange)
    create_notification(db, receiver.id, f"{current_user.name} proposed a skill exchange.", "exchange_request")
    db.commit()
    db.refresh(exchange)
    return serialize_request(exchange, db)


@router.patch("/requests/{request_id}")
def update_request(request_id: int, payload: ExchangeRequestUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    exchange = db.get(ExchangeRequest, request_id)
    if not exchange:
        raise HTTPException(status_code=404, detail="Request not found")
    if payload.status == "completed":
        raise HTTPException(status_code=409, detail="Confirm completion from the scheduled exchange so both participants can agree.")
    if payload.status == "cancelled":
        allowed = exchange.sender_id == current_user.id
    elif payload.status in ("accepted", "declined", "rejected"):
        allowed = exchange.receiver_id == current_user.id
    else:
        allowed = False
    if not allowed or exchange.status != "pending":
        raise HTTPException(status_code=403, detail="You cannot change this request")
    exchange.status = "declined" if payload.status == "rejected" else payload.status
    other_user_id = exchange.sender_id if current_user.id == exchange.receiver_id else exchange.receiver_id
    create_notification(db, other_user_id, f"{current_user.name} {payload.status} your exchange request.", "exchange_update")
    db.commit()
    db.refresh(exchange)
    return serialize_request(exchange, db)


@router.get("/sessions")
def list_sessions(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    rows = db.query(ExchangeSession).filter(
        or_(ExchangeSession.user_id == current_user.id, ExchangeSession.partner_user_id == current_user.id)
    ).order_by(ExchangeSession.session_date.asc()).all()
    serialized = []
    for row in rows:
        partner_id = row.partner_user_id if row.user_id == current_user.id else row.user_id
        partner = db.get(User, partner_id)
        reminder = db.query(SessionReminder).filter_by(
            session_id=row.id,
            user_id=current_user.id,
            reminder_type="one_hour",
        ).first()
        offered = db.get(Skill, row.skill_offered_id) if row.skill_offered_id else None
        requested = db.get(Skill, row.skill_requested_id) if row.skill_requested_id else None
        serialized.append({
            "id": row.id,
            "user_id": row.user_id,
            "partner_user_id": row.partner_user_id,
            "partner_name": partner.name if partner else "Member",
            "session_date": row.session_date,
            "start_time": row.start_time,
            "end_time": row.end_time,
            "starts_at_utc": row.starts_at_utc,
            "status": row.status,
            "meeting_link": row.meeting_link,
            "notes": row.notes,
            "topic": row.topic,
            "exchange_mode": row.exchange_mode,
            "location": row.location,
            "skill_offered_id": row.skill_offered_id,
            "skill_requested_id": row.skill_requested_id,
            "skill_offered": serialize_skill(offered) if offered else None,
            "skill_requested": serialize_skill(requested) if requested else None,
            "exchange_request_id": row.exchange_request_id,
            "completion_confirmed_by_user": row.completion_confirmed_by_user,
            "completion_confirmed_by_partner": row.completion_confirmed_by_partner,
            "my_completion_confirmed": (
                row.completion_confirmed_by_user if current_user.id == row.user_id
                else row.completion_confirmed_by_partner
            ),
            "partner_completion_confirmed": (
                row.completion_confirmed_by_partner if current_user.id == row.user_id
                else row.completion_confirmed_by_user
            ),
            "reminder_status": reminder.status if reminder else "scheduled",
            "email_reminder_enabled": smtp_is_configured(),
        })
    return serialized


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    exchange = db.get(ExchangeRequest, payload.exchange_request_id)
    if not exchange or exchange.status != "accepted" or current_user.id not in (exchange.sender_id, exchange.receiver_id):
        raise HTTPException(status_code=404, detail="Accepted exchange not found")
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="End time must be after start time")
    if payload.session_date < date.today():
        raise HTTPException(status_code=400, detail="Exchange date must be today or later")
    session = ExchangeSession(user_id=current_user.id,
        partner_user_id=exchange.receiver_id if current_user.id == exchange.sender_id else exchange.sender_id,
        exchange_request_id=exchange.id,
        skill_offered_id=exchange.skill_offered_id, skill_requested_id=exchange.skill_requested_id,
        session_date=payload.session_date, start_time=payload.start_time, end_time=payload.end_time,
        starts_at_utc=local_exchange_start_to_utc(payload.session_date, payload.start_time),
        meeting_link=payload.meeting_link, notes=payload.notes,
        topic=payload.topic, exchange_mode=payload.exchange_mode, location=payload.location)
    db.add(session)
    create_notification(db, session.partner_user_id, f"{current_user.name} scheduled a skill exchange.", "session")
    db.commit()
    db.refresh(session)
    return {"id": session.id, "status": session.status, "session_date": session.session_date,
            "start_time": session.start_time, "end_time": session.end_time}


@router.patch("/sessions/{session_id}")
def update_session(session_id: int, payload: SessionUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(ExchangeSession, session_id)
    if not session or current_user.id not in (session.user_id, session.partner_user_id):
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status not in ("scheduled", "rescheduled"):
        raise HTTPException(status_code=409, detail="This session cannot be changed")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(session, field, value)
    if session.end_time and session.start_time and session.end_time <= session.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time")
    if session.session_date and session.session_date < date.today():
        raise HTTPException(status_code=422, detail="Exchange date must be today or later")
    if session.session_date and session.start_time:
        session.starts_at_utc = local_exchange_start_to_utc(session.session_date, session.start_time)
    session.status = "rescheduled"
    partner_id = session.partner_user_id if current_user.id == session.user_id else session.user_id
    create_notification(db, partner_id, f"{current_user.name} rescheduled your skill exchange.", "session_rescheduled")
    db.commit()
    db.refresh(session)
    return {"id": session.id, "status": session.status, "session_date": session.session_date,
            "start_time": session.start_time, "end_time": session.end_time,
            "topic": session.topic, "exchange_mode": session.exchange_mode, "location": session.location}


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
def cancel_session(session_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(ExchangeSession, session_id)
    if not session or current_user.id not in (session.user_id, session.partner_user_id):
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status == "completed":
        raise HTTPException(status_code=409, detail="Completed sessions cannot be cancelled")
    session.status = "cancelled"
    db.query(SessionReminder).filter(
        SessionReminder.session_id == session.id,
        SessionReminder.status.in_(["pending", "failed"]),
    ).update({"status": "cancelled"}, synchronize_session=False)
    partner_id = session.partner_user_id if current_user.id == session.user_id else session.user_id
    create_notification(db, partner_id, f"{current_user.name} cancelled your skill exchange.", "session_cancelled")
    db.commit()
    return {"id": session.id, "status": session.status}


@router.patch("/sessions/{session_id}/complete")
def complete_session(session_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.query(ExchangeSession).filter_by(id=session_id).with_for_update().first()
    if not session or current_user.id not in (session.user_id, session.partner_user_id):
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status == "cancelled":
        raise HTTPException(status_code=409, detail="Cancelled exchanges cannot be completed")
    if session.status == "completed":
        return {
            "id": session.id,
            "status": session.status,
            "completion_confirmed_by_user": session.completion_confirmed_by_user,
            "completion_confirmed_by_partner": session.completion_confirmed_by_partner,
            "acquired_skills": [],
        }

    exchange = exchange_request_for_session(db, session)
    if (
        not exchange
        or exchange.status != "accepted"
        or not exchange.skill_offered_id
        or not exchange.skill_requested_id
    ):
        raise HTTPException(
            status_code=409,
            detail="Completion requires a session linked to an accepted skill exchange.",
        )

    is_owner = current_user.id == session.user_id
    confirmation_field = "completion_confirmed_by_user" if is_owner else "completion_confirmed_by_partner"
    if getattr(session, confirmation_field):
        return {
            "id": session.id,
            "status": session.status,
            "completion_confirmed_by_user": session.completion_confirmed_by_user,
            "completion_confirmed_by_partner": session.completion_confirmed_by_partner,
            "acquired_skills": [],
        }
    setattr(session, confirmation_field, True)
    partner_id = session.partner_user_id if is_owner else session.user_id
    newly_acquired: list[dict[str, str | int]] = []

    if not (session.completion_confirmed_by_user and session.completion_confirmed_by_partner):
        create_notification(
            db,
            partner_id,
            f"{current_user.name} confirmed that your SkillSwap exchange is complete. Please confirm to finish the exchange.",
            "exchange_completion_confirmation",
        )
        db.commit()
        return {
            "id": session.id,
            "status": session.status,
            "completion_confirmed_by_user": session.completion_confirmed_by_user,
            "completion_confirmed_by_partner": session.completion_confirmed_by_partner,
            "acquired_skills": newly_acquired,
        }

    acquisitions = (
        (exchange.sender_id, exchange.skill_requested_id),
        (exchange.receiver_id, exchange.skill_offered_id),
    )
    for learner_id, skill_id in acquisitions:
        skill = db.get(Skill, skill_id)
        if not skill:
            db.rollback()
            raise HTTPException(status_code=409, detail="An exchanged skill is no longer available.")
        learn_link = db.query(UserLearnSkill).filter_by(user_id=learner_id, skill_id=skill_id).first()
        if learn_link:
            current_level = PROFICIENCY_RANK.get(learn_link.proficiency_level)
            if current_level is not None and current_level < len(PROFICIENCY_LEVELS) - 1:
                learn_link.proficiency_level = PROFICIENCY_LEVELS[current_level + 1]
        teach_link = db.query(UserTeachSkill).filter_by(user_id=learner_id, skill_id=skill_id).first()
        was_already_teaching = teach_link is not None
        if not teach_link:
            teach_link = UserTeachSkill(
                user_id=learner_id,
                skill_id=skill_id,
                proficiency_level="Beginner",
            )
            db.add(teach_link)
            newly_acquired.append({"user_id": learner_id, "skill_id": skill_id, "skill_name": skill.name})
        db.add(SkillAcquisition(
            exchange_request_id=exchange.id,
            user_id=learner_id,
            skill_id=skill_id,
            proficiency_level=teach_link.proficiency_level if was_already_teaching else "Beginner",
            was_already_teaching=was_already_teaching,
        ))

    session.status = "completed"
    exchange.status = "completed"
    for member_id, skill_id in acquisitions:
        member = db.get(User, member_id)
        if member:
            member.total_sessions += 1
            member.completed_sessions += 1
            if not db.query(CourseXP).filter_by(
                user_id=member_id,
                skill_id=skill_id,
                activity_type="session_attended",
                reference_id=session.id,
            ).first():
                db.add(CourseXP(
                    user_id=member_id,
                    skill_id=skill_id,
                    activity_type="session_attended",
                    points=10,
                    reference_id=session.id,
                ))
        skill = db.get(Skill, skill_id)
        if skill:
            newly_added = any(item["user_id"] == member_id and item["skill_id"] == skill_id for item in newly_acquired)
            message = (
                f"You successfully acquired {skill.name} through your SkillSwap exchange! "
                "It has been added to your Skills I Can Teach."
                if newly_added
                else f"Your SkillSwap exchange is complete. {skill.name} was already in your Skills I Can Teach."
            )
            create_notification(db, member_id, message, "skill_acquired")
    for member_id in (session.user_id, session.partner_user_id):
        member = db.get(User, member_id)
        completed_count = member.completed_sessions if member else 0
        if member and completed_count >= 5 and not db.query(UserBadge).filter_by(
            user_id=member_id, badge_code="five_sessions"
        ).first():
            db.add(UserBadge(user_id=member_id, badge_code="five_sessions", badge_name="5 Sessions Completed"))
        if member and completed_count >= 10 and not db.query(UserBadge).filter_by(
            user_id=member_id, badge_code="ten_sessions"
        ).first():
            db.add(UserBadge(user_id=member_id, badge_code="ten_sessions", badge_name="10 Sessions Completed"))
    create_notification(db, session.user_id, "Both participants confirmed the completed exchange.", "exchange_update")
    create_notification(db, session.partner_user_id, "Both participants confirmed the completed exchange.", "exchange_update")
    db.commit()
    return {
        "id": session.id,
        "status": session.status,
        "completion_confirmed_by_user": session.completion_confirmed_by_user,
        "completion_confirmed_by_partner": session.completion_confirmed_by_partner,
        "acquired_skills": newly_acquired,
    }


@router.get("/learning-progress")
def get_learning_progress(
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    records = db.query(LearningProgress).filter_by(user_id=current_user.id).order_by(
        LearningProgress.created_at.desc()
    ).all()
    items = []
    for record in records:
        skill = db.get(Skill, record.skill_id) if record.skill_id else None
        items.append({
            "id": record.id,
            "skill_id": record.skill_id,
            "skill_name": skill.name if skill else "Skill not specified",
            "before_score": record.before_score,
            "after_score": record.after_score,
            "improvement_points": record.after_score - record.before_score,
            "improvement_percentage": record.improvement_percentage,
            "goal_achieved": record.goal_achieved,
            "created_at": record.created_at,
        })
    average_before = round(sum(item["before_score"] for item in items) / len(items), 1) if items else 0.0
    average_after = round(sum(item["after_score"] for item in items) / len(items), 1) if items else 0.0
    average_points = round(sum(item["improvement_points"] for item in items) / len(items), 1) if items else 0.0
    completed_sessions = db.query(ExchangeSession).filter(
        ExchangeSession.status == "completed",
        or_(ExchangeSession.user_id == current_user.id, ExchangeSession.partner_user_id == current_user.id),
    ).count()
    group_attendance = db.query(LearningGroupMember).filter_by(user_id=current_user.id).count()
    completed_goals = db.query(LearningGoal).filter_by(user_id=current_user.id, status="completed").count()
    active_goals = db.query(LearningGoal).filter_by(user_id=current_user.id, status="active").count()
    group_sessions_attended = db.query(LearningGroupSessionAttendance).filter_by(
        user_id=current_user.id, attended=True
    ).count()
    learned_skill_ids = {row.skill_id for row in db.query(UserLearnSkill).filter_by(user_id=current_user.id).all()}
    return {
        "summary": {
            "assessment_count": len(items),
            "average_before_score": average_before,
            "average_after_score": average_after,
            "average_improvement_points": average_points,
            "positive_improvements": sum(item["improvement_points"] > 0 for item in items),
            "goals_achieved": sum(item["goal_achieved"] for item in items),
            "completed_individual_sessions": completed_sessions,
            "group_memberships": group_attendance,
            "completed_learning_goals": completed_goals,
            "active_learning_goals": active_goals,
            "group_sessions_attended": group_sessions_attended,
            "skills_currently_learning": len(learned_skill_ids),
        },
        "items": items,
    }


@router.post("/assessments", status_code=status.HTTP_201_CREATED)
def create_assessment(payload: AssessmentCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(ExchangeSession, payload.session_id)
    if not session or current_user.id not in (session.user_id, session.partner_user_id):
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "completed":
        raise HTTPException(status_code=400, detail="Complete the session before recording its assessment")
    if db.query(Assessment).filter_by(user_id=current_user.id, session_id=session.id).first():
        raise HTTPException(status_code=409, detail="An assessment already exists for this session")
    skill = db.get(Skill, payload.skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    session_skill_ids = {
        skill_id for skill_id in (session.skill_offered_id, session.skill_requested_id)
        if skill_id is not None
    }
    if payload.skill_id not in session_skill_ids:
        raise HTTPException(status_code=400, detail="Assessment skill does not belong to this completed session")
    existing_xp = db.query(CourseXP).filter_by(
        user_id=current_user.id,
        skill_id=skill.id,
        activity_type="assessment_completed",
        reference_id=session.id,
    ).first()
    if payload.before_score == 0:
        improvement = 100.0 if payload.after_score > 0 else 0.0
    else:
        improvement = round((payload.after_score - payload.before_score) / payload.before_score * 100, 1)
    assessment = Assessment(user_id=current_user.id, session_id=session.id, before_score=payload.before_score,
        after_score=payload.after_score, improvement_percentage=improvement, goal_achieved=payload.goal_achieved)
    progress = LearningProgress(user_id=current_user.id, skill_id=skill.id,
        before_score=payload.before_score, after_score=payload.after_score,
        improvement_percentage=improvement, goal_achieved=payload.goal_achieved)
    db.add_all([assessment, progress])
    if not existing_xp:
        db.add(CourseXP(user_id=current_user.id, skill_id=skill.id, activity_type="assessment_completed", points=20, reference_id=session.id))
    if payload.after_score > payload.before_score and not db.query(UserBadge).filter_by(
        user_id=current_user.id, badge_code="assessment_improver"
    ).first():
        db.add(UserBadge(user_id=current_user.id, badge_code="assessment_improver", badge_name="Assessment Improver"))
    db.commit()
    return {
        "id": assessment.id,
        "improvement_percentage": improvement,
        "improvement_points": payload.after_score - payload.before_score,
        "goal_achieved": assessment.goal_achieved,
    }


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
def create_review(payload: ReviewCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(ExchangeSession, payload.session_id)
    if not session or session.status != "completed" or current_user.id not in (session.user_id, session.partner_user_id):
        raise HTTPException(status_code=400, detail="A completed session with this member is required")
    if payload.reviewed_user_id not in (session.user_id, session.partner_user_id) or payload.reviewed_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Review must be for your session partner")
    if db.query(Review).filter_by(user_id=current_user.id, session_id=session.id).first():
        raise HTTPException(status_code=409, detail="You have already reviewed this session")
    rating = round((payload.communication + payload.teaching_quality + payload.helpfulness) / 3, 2)
    review = Review(user_id=current_user.id, reviewed_user_id=payload.reviewed_user_id, session_id=session.id,
        communication=payload.communication, teaching_quality=payload.teaching_quality,
        helpfulness=payload.helpfulness, overall_experience=rating, rating=rating, feedback=payload.feedback)
    db.add(review)
    db.flush()
    reviewed_user = db.get(User, payload.reviewed_user_id)
    reviewed_user.rating = db.query(func.avg(Review.rating)).filter_by(reviewed_user_id=reviewed_user.id).scalar() or rating
    review_count = db.query(Review).filter_by(reviewed_user_id=reviewed_user.id).count()
    if review_count >= 3 and reviewed_user.rating >= 4.7 and not db.query(UserBadge).filter_by(
        user_id=reviewed_user.id, badge_code="top_peer_teacher"
    ).first():
        db.add(UserBadge(user_id=reviewed_user.id, badge_code="top_peer_teacher", badge_name="Top Peer Teacher"))
    create_notification(db, payload.reviewed_user_id,
                        f"{current_user.name} left you a {rating:.1f}/5 exchange review.", "review")
    db.commit()
    return {"id": review.id, "rating": rating}


def serialize_resource(resource: LearningResource, db: DbSession) -> dict:
    creator = db.get(User, resource.creator_id)
    skill = db.get(Skill, resource.skill_id) if resource.skill_id else None
    return {
        "id": resource.id,
        "creator_id": resource.creator_id,
        "creator_name": creator.name if creator else "Member",
        "skill_id": resource.skill_id,
        "skill_name": skill.name if skill else None,
        "group_id": resource.group_id,
        "title": resource.title,
        "description": resource.description,
        "resource_type": resource.resource_type,
        "url": resource.url,
        "created_at": resource.created_at,
    }


@router.get("/resources")
def list_resources(
    skill_id: int | None = None,
    group_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    query = db.query(LearningResource)
    if skill_id:
        query = query.filter_by(skill_id=skill_id)
    if group_id:
        if not db.query(LearningGroupMember).filter_by(group_id=group_id, user_id=current_user.id).first():
            raise HTTPException(status_code=403, detail="Join this group to view its resources")
        query = query.filter_by(group_id=group_id)
    else:
        query = query.filter(LearningResource.group_id.is_(None))
    rows = query.order_by(LearningResource.created_at.desc()).limit(200).all()
    return [serialize_resource(row, db) for row in rows]


@router.post("/resources", status_code=status.HTTP_201_CREATED)
def create_resource(payload: ResourceCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if payload.skill_id and not db.get(Skill, payload.skill_id):
        raise HTTPException(status_code=404, detail="Skill not found")
    if payload.group_id:
        from app.models.learning_features import LearningGroup
        group = db.get(LearningGroup, payload.group_id)
        if not group or not db.query(LearningGroupMember).filter_by(group_id=group.id, user_id=current_user.id).first():
            raise HTTPException(status_code=403, detail="Join this group to share resources")
    resource = LearningResource(
        creator_id=current_user.id,
        skill_id=payload.skill_id,
        group_id=payload.group_id,
        title=payload.title,
        description=payload.description,
        resource_type=payload.resource_type,
        url=str(payload.url),
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return serialize_resource(resource, db)


@router.patch("/resources/{resource_id}")
def update_resource(resource_id: int, payload: ResourceUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    resource = db.get(LearningResource, resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
    if resource.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the resource creator can modify this resource")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(resource, field, str(value) if field == "url" else value)
    db.commit()
    db.refresh(resource)
    return serialize_resource(resource, db)


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(resource_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    resource = db.get(LearningResource, resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail="Resource not found")
    if resource.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the resource creator can remove this resource")
    db.delete(resource)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)