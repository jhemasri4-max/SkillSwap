from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session as DbSession

from app.database import get_db
from app.models import (
    Assessment,
    Availability,
    CourseXP,
    ExchangeRequest,
    IndividualLearningRequest,
    LearningGroup,
    LearningGroupMember,
    LearningGroupPost,
    LearningGroupPostReaction,
    LearningGroupSession,
    LearningGroupSessionAttendance,
    LearningGoal,
    LearningMode,
    LearningProgress,
    Notification,
    Review,
    Session as ExchangeSession,
    Skill,
    User,
    UserBadge,
    BadgeDefinition,
    UserBlock,
    UserLearnSkill,
    UserReport,
    UserTeachSkill,
)
from app.schemas.platform import (
    IndividualLearningRequestCreate,
    LearningGroupCreate,
    LearningGroupUpdate,
    LearningGroupPostCreate,
    LearningGroupPostUpdate,
    LearningGroupProgressUpdate,
    LearningGroupSessionCreate,
    LearningGroupSessionUpdate,
    GroupAttendanceUpdate,
    LearningModeUpdate,
    LearningRequestDecision,
    UserReportCreate,
    AvailabilityUpdate,
)
from app.security import get_current_user

router = APIRouter(prefix="/learning", tags=["learning"])

XP_VALUES = {
    "session_attended": 10,
    "assessment_completed": 20,
    "helped_peer": 15,
    "resource_shared": 10,
    "goal_completed": 25,
    "course_completed": 50,
}
BADGES = {
    "first_group_session": "First Group Session",
    "first_teaching_session": "First Teaching Session",
    "helpful_peer": "Helpful Peer",
    "five_sessions": "5 Sessions Completed",
    "ten_sessions": "10 Sessions Completed",
    "seven_day_streak": "7-Day Learning Streak",
    "course_finisher": "Course Finisher",
    "assessment_improver": "Assessment Improver",
    "top_peer_teacher": "Top Peer Teacher",
}


def notify(db: DbSession, user_id: int, message: str, notification_type: str) -> None:
    db.add(Notification(user_id=user_id, message=message, notification_type=notification_type))


def award_xp(db: DbSession, user_id: int, skill_id: int, activity: str, reference_id: int | None = None) -> None:
    points = XP_VALUES.get(activity, 0)
    if points and not db.query(CourseXP).filter_by(
        user_id=user_id,
        skill_id=skill_id,
        activity_type=activity,
        reference_id=reference_id,
    ).first():
        db.add(CourseXP(user_id=user_id, skill_id=skill_id, activity_type=activity, points=points, reference_id=reference_id))


def award_badge(db: DbSession, user_id: int, code: str) -> None:
    definition = db.query(BadgeDefinition).filter_by(code=code, is_active=True).first()
    name = definition.name if definition else BADGES.get(code)
    if not name or db.query(UserBadge).filter_by(user_id=user_id, badge_code=code).first():
        return
    db.add(UserBadge(user_id=user_id, badge_code=code, badge_name=name))


def membership(db: DbSession, group_id: int, user_id: int) -> LearningGroupMember | None:
    return db.query(LearningGroupMember).filter_by(group_id=group_id, user_id=user_id).first()


def group_summary(db: DbSession, group: LearningGroup, current_user_id: int | None = None) -> dict:
    skill = db.get(Skill, group.skill_id)
    members = db.query(LearningGroupMember).filter_by(group_id=group.id).all()
    sessions = db.query(LearningGroupSession).filter_by(group_id=group.id, status="scheduled").order_by(
        LearningGroupSession.session_date, LearningGroupSession.start_time
    ).all()
    next_session = sessions[0] if sessions else None
    return {
        "id": group.id,
        "name": group.name,
        "skill_id": group.skill_id,
        "skill_name": skill.name if skill else "Unknown skill",
        "description": group.description,
        "level": group.level,
        "member_count": len(members),
        "progress": round(sum(member.current_progress for member in members) / len(members)) if members else 0,
        "next_session": {
            "id": next_session.id,
            "title": next_session.title,
            "date": next_session.session_date,
            "start_time": next_session.start_time,
            "end_time": next_session.end_time,
        } if next_session else None,
        "is_member": current_user_id is not None and membership(db, group.id, current_user_id) is not None,
    }


def issue_badges(db: DbSession, user_id: int) -> None:
    completed_sessions = db.query(ExchangeSession).filter(
        ExchangeSession.status == "completed",
        or_(ExchangeSession.user_id == user_id, ExchangeSession.partner_user_id == user_id),
    ).count()
    group_attendance = db.query(LearningGroupSessionAttendance).filter_by(user_id=user_id, attended=True).count()
    completed_goals = db.query(LearningGoal).filter_by(user_id=user_id, status="completed").count()
    improvements = db.query(LearningProgress).filter_by(user_id=user_id).filter(
        LearningProgress.after_score > LearningProgress.before_score
    ).count()
    reviews_count = db.query(Review).filter_by(reviewed_user_id=user_id).count()
    avg_rating = db.query(func.avg(Review.rating)).filter_by(reviewed_user_id=user_id).scalar() or 0
    if group_attendance:
        award_badge(db, user_id, "first_group_session")
    if completed_sessions and db.query(UserTeachSkill).filter_by(user_id=user_id).count():
        award_badge(db, user_id, "first_teaching_session")
    if completed_sessions >= 5:
        award_badge(db, user_id, "five_sessions")
    if completed_sessions >= 10:
        award_badge(db, user_id, "ten_sessions")
    if completed_goals:
        award_badge(db, user_id, "course_finisher")
    if improvements:
        award_badge(db, user_id, "assessment_improver")
    active_days = db.query(func.count(func.distinct(func.date(CourseXP.created_at)))).filter(
        CourseXP.user_id == user_id,
        CourseXP.created_at >= datetime.now().astimezone() - timedelta(days=6),
    ).scalar() or 0
    if active_days >= 7:
        award_badge(db, user_id, "seven_day_streak")
    if reviews_count >= 3 and avg_rating >= 4.7:
        award_badge(db, user_id, "top_peer_teacher")


@router.get("/modes")
def get_learning_modes(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    rows = db.query(LearningMode).filter_by(user_id=current_user.id).all()
    grouped: dict[int, dict] = {}
    for row in rows:
        entry = grouped.setdefault(row.skill_id, {"skill_id": row.skill_id, "skill_name": db.get(Skill, row.skill_id).name, "modes": [], "current_proficiency": row.current_proficiency})
        entry["modes"].append(row.mode)
    return list(grouped.values())


@router.put("/modes")
def set_learning_modes(payload: LearningModeUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    db.query(LearningMode).filter_by(user_id=current_user.id).delete(synchronize_session=False)
    for entry in payload.entries:
        if not db.get(Skill, entry.skill_id):
            raise HTTPException(status_code=404, detail=f"Skill {entry.skill_id} not found")
        if len(entry.modes) != len(set(entry.modes)):
            raise HTTPException(status_code=422, detail="Each learning mode may be selected only once per skill")
        proficiency = entry.current_proficiency or ("Intermediate" if "teach" in entry.modes else "Beginner")
        for mode in entry.modes:
            db.add(LearningMode(user_id=current_user.id, skill_id=entry.skill_id, mode=mode, current_proficiency=proficiency))
        if "teach" in entry.modes:
            link = db.query(UserTeachSkill).filter_by(user_id=current_user.id, skill_id=entry.skill_id).first()
            if not link:
                db.add(UserTeachSkill(user_id=current_user.id, skill_id=entry.skill_id, proficiency_level=proficiency))
        if "individual" in entry.modes or "group" in entry.modes:
            learn_link = db.query(UserLearnSkill).filter_by(user_id=current_user.id, skill_id=entry.skill_id).first()
            if not learn_link:
                db.add(UserLearnSkill(user_id=current_user.id, skill_id=entry.skill_id, proficiency_level=proficiency))
            else:
                learn_link.proficiency_level = proficiency
    db.commit()
    return get_learning_modes(current_user, db)


@router.get("/availability/me")
def get_my_availability(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    rows = db.query(Availability).filter_by(user_id=current_user.id).order_by(Availability.day_of_week, Availability.start_time).all()
    return [{"id": row.id, "day_of_week": row.day_of_week, "start_time": row.start_time,
             "end_time": row.end_time, "timezone": row.timezone} for row in rows]


@router.put("/availability/me")
def set_my_availability(payload: AvailabilityUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    if any(slot.end_time <= slot.start_time for slot in payload.slots):
        raise HTTPException(status_code=422, detail="Availability end time must follow its start time")
    db.query(Availability).filter_by(user_id=current_user.id).delete(synchronize_session=False)
    db.add_all([Availability(user_id=current_user.id, day_of_week=slot.day_of_week,
        start_time=slot.start_time, end_time=slot.end_time, timezone=slot.timezone) for slot in payload.slots])
    db.commit()
    return get_my_availability(current_user, db)


@router.get("/teachers")
def find_individual_teachers(
    skill_id: int = Query(gt=0),
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    skill = db.get(Skill, skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    blocked_ids = {row.blocked_id for row in db.query(UserBlock).filter_by(blocker_id=current_user.id).all()}
    blocked_ids |= {row.blocker_id for row in db.query(UserBlock).filter_by(blocked_id=current_user.id).all()}
    teachers = db.query(UserTeachSkill, User).join(User, UserTeachSkill.user_id == User.id).filter(
        UserTeachSkill.skill_id == skill_id, User.id != current_user.id, User.is_active.is_(True)
    ).all()
    results = []
    for teach, teacher in teachers:
        if teacher.id in blocked_ids:
            continue
        availability = db.query(Availability).filter_by(user_id=teacher.id).order_by(Availability.day_of_week).all()
        reviews = db.query(func.avg(Review.rating), func.count(Review.id)).filter_by(reviewed_user_id=teacher.id).one()
        completed = db.query(ExchangeSession).filter(
            ExchangeSession.status == "completed",
            or_(ExchangeSession.user_id == teacher.id, ExchangeSession.partner_user_id == teacher.id),
        ).count()
        xp = db.query(func.coalesce(func.sum(CourseXP.points), 0)).filter_by(user_id=teacher.id, skill_id=skill_id).scalar()
        results.append({
            "user_id": teacher.id,
            "name": teacher.name,
            "bio": teacher.bio,
            "location": teacher.location,
            "proficiency": teach.proficiency_level,
            "rating": round(float(reviews[0] or teacher.rating or 0), 1),
            "review_count": reviews[1],
            "completed_sessions": completed,
            "course_xp": int(xp or 0),
            "availability": [{"day": item.day_of_week, "start": item.start_time, "end": item.end_time, "timezone": item.timezone} for item in availability],
        })
    return sorted(results, key=lambda row: (-row["rating"], -row["completed_sessions"], row["name"]))


@router.post("/individual-requests", status_code=status.HTTP_201_CREATED)
def request_individual_learning(payload: IndividualLearningRequestCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    teacher = db.get(User, payload.teacher_id)
    if not teacher or teacher.id == current_user.id or not teacher.is_active:
        raise HTTPException(status_code=404, detail="Teacher not found")
    skill = db.get(Skill, payload.skill_id)
    if not skill or not db.query(UserTeachSkill).filter_by(user_id=teacher.id, skill_id=skill.id).first():
        raise HTTPException(status_code=400, detail="This member is not listed as teaching that skill")
    blocked = db.query(UserBlock).filter(or_(
        (UserBlock.blocker_id == current_user.id) & (UserBlock.blocked_id == teacher.id),
        (UserBlock.blocker_id == teacher.id) & (UserBlock.blocked_id == current_user.id),
    )).first()
    if blocked:
        raise HTTPException(status_code=403, detail="You cannot contact this member")
    existing = db.query(IndividualLearningRequest).filter_by(learner_id=current_user.id, teacher_id=teacher.id, skill_id=skill.id, status="pending").first()
    if existing:
        raise HTTPException(status_code=409, detail="An individual learning request is already pending")
    request = IndividualLearningRequest(learner_id=current_user.id, teacher_id=teacher.id, skill_id=skill.id, message=payload.message)
    db.add(request)
    notify(db, teacher.id, f"{current_user.name} requested individual {skill.name} learning.", "learning_request")
    db.commit()
    db.refresh(request)
    return {"id": request.id, "learner_id": request.learner_id, "teacher_id": request.teacher_id, "skill_id": skill.id, "skill_name": skill.name, "status": request.status, "message": request.message}


@router.get("/individual-requests")
def list_individual_requests(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    rows = db.query(IndividualLearningRequest).filter(or_(
        IndividualLearningRequest.learner_id == current_user.id,
        IndividualLearningRequest.teacher_id == current_user.id,
    )).order_by(IndividualLearningRequest.created_at.desc()).all()
    return [{"id": row.id, "learner_id": row.learner_id, "learner_name": db.get(User, row.learner_id).name,
             "teacher_id": row.teacher_id, "teacher_name": db.get(User, row.teacher_id).name,
             "skill_id": row.skill_id, "skill_name": db.get(Skill, row.skill_id).name,
             "message": row.message, "status": row.status, "session_date": row.session_date,
             "start_time": row.start_time, "meeting_link": row.meeting_link, "session_id": row.session_id} for row in rows]


@router.patch("/individual-requests/{request_id}")
def decide_individual_request(request_id: int, payload: LearningRequestDecision, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    request = db.get(IndividualLearningRequest, request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Learning request not found")
    if payload.status == "cancelled":
        if request.learner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Only the learner can cancel this request")
    elif request.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the teacher can decide this request")
    if request.status != "pending":
        raise HTTPException(status_code=409, detail="This request has already been decided")
    request.status = payload.status
    skill = db.get(Skill, request.skill_id)
    if payload.status == "accepted":
        if not payload.session_date or not payload.start_time or not payload.end_time or payload.end_time <= payload.start_time:
            raise HTTPException(status_code=422, detail="Acceptance requires a date and a valid start/end time")
        session = ExchangeSession(user_id=request.learner_id, partner_user_id=request.teacher_id,
            skill_offered_id=request.skill_id, skill_requested_id=None, session_date=payload.session_date,
            start_time=payload.start_time, end_time=payload.end_time, meeting_link=payload.meeting_link,
            notes=f"Individual learning session: {skill.name}")
        db.add(session)
        db.flush()
        request.session_id = session.id
        request.session_date = payload.session_date
        request.start_time = payload.start_time
        request.end_time = payload.end_time
        request.meeting_link = payload.meeting_link
        notify(db, request.learner_id, f"Your {skill.name} learning request was accepted and a session was scheduled.", "session")
    else:
        notify(db, request.learner_id, f"Your {skill.name} learning request was {payload.status}.", "learning_request")
    db.commit()
    return {"id": request.id, "status": request.status, "session_id": request.session_id}


@router.get("/groups")
def list_learning_groups(
    skill_id: int | None = None,
    search: str | None = Query(default=None, max_length=100),
    current_user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    query = db.query(LearningGroup).filter_by(is_active=True)
    if skill_id:
        query = query.filter_by(skill_id=skill_id)
    if search:
        query = query.filter(LearningGroup.name.ilike(f"%{search}%"))
    groups = query.order_by(LearningGroup.created_at.desc()).limit(100).all()
    return [group_summary(db, group, current_user.id) for group in groups]


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_learning_group(payload: LearningGroupCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if not db.get(Skill, payload.skill_id):
        raise HTTPException(status_code=404, detail="Skill not found")
    group = LearningGroup(skill_id=payload.skill_id, creator_id=current_user.id, name=payload.name,
                          description=payload.description, level=payload.level)
    db.add(group)
    db.flush()
    db.add(LearningGroupMember(group_id=group.id, user_id=current_user.id))
    db.commit()
    db.refresh(group)
    return group_summary(db, group, current_user.id)


@router.patch("/groups/{group_id}")
def update_learning_group(group_id: int, payload: LearningGroupUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    group = db.get(LearningGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Learning group not found")
    if group.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group owner can modify this group")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(group, field, value)
    db.commit()
    db.refresh(group)
    return group_summary(db, group, current_user.id)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_learning_group(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    group = db.get(LearningGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Learning group not found")
    if group.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the group owner can delete this group")
    group.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/groups/mine")
def my_learning_groups(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    group_ids = db.query(LearningGroupMember.group_id).filter_by(user_id=current_user.id).subquery()
    groups = db.query(LearningGroup).filter(LearningGroup.id.in_(group_ids), LearningGroup.is_active.is_(True)).all()
    return [group_summary(db, group, current_user.id) for group in groups]


@router.post("/groups/{group_id}/join")
def join_learning_group(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    group = db.get(LearningGroup, group_id)
    if not group or not group.is_active:
        raise HTTPException(status_code=404, detail="Learning group not found")
    if not membership(db, group.id, current_user.id):
        db.add(LearningGroupMember(group_id=group.id, user_id=current_user.id))
        notify(db, group.creator_id, f"{current_user.name} joined {group.name}.", "group")
        db.commit()
    return group_summary(db, group, current_user.id)


@router.delete("/groups/{group_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_learning_group(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    member = membership(db, group_id, current_user.id)
    if not member:
        raise HTTPException(status_code=404, detail="You are not a member of this group")
    db.delete(member)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/groups/{group_id}/members")
def group_members(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    if not membership(db, group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join this group to view its members")
    rows = db.query(LearningGroupMember, User).join(User, User.id == LearningGroupMember.user_id).filter(
        LearningGroupMember.group_id == group_id
    ).order_by(LearningGroupMember.joined_at).all()
    return [{"user_id": member.user_id, "name": user.name, "bio": user.bio, "current_progress": member.current_progress,
             "joined_at": member.joined_at} for member, user in rows]


@router.patch("/groups/{group_id}/progress")
def update_group_progress(group_id: int, payload: LearningGroupProgressUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    member = membership(db, group_id, current_user.id)
    if not member:
        raise HTTPException(status_code=403, detail="Join this group before updating progress")
    member.current_progress = payload.current_progress
    db.commit()
    return {"group_id": group_id, "current_progress": member.current_progress}


@router.get("/groups/{group_id}/posts")
def list_group_posts(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    if not membership(db, group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join this group to view discussions")
    posts = db.query(LearningGroupPost).filter_by(group_id=group_id).order_by(LearningGroupPost.created_at.desc()).all()
    return [{"id": post.id, "user_id": post.user_id, "author": db.get(User, post.user_id).name,
             "post_type": post.post_type, "title": post.title, "content": post.content,
             "resource_url": post.resource_url, "reaction_count": db.query(LearningGroupPostReaction).filter_by(post_id=post.id).count(),
             "created_at": post.created_at} for post in posts]


@router.post("/groups/{group_id}/posts", status_code=status.HTTP_201_CREATED)
def create_group_post(group_id: int, payload: LearningGroupPostCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if not membership(db, group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join this group to post")
    group = db.get(LearningGroup, group_id)
    post = LearningGroupPost(group_id=group_id, user_id=current_user.id, post_type=payload.post_type,
                             title=payload.title, content=payload.content, resource_url=payload.resource_url)
    db.add(post)
    if payload.post_type == "resource":
        award_xp(db, current_user.id, group.skill_id, "resource_shared", post.id)
    elif payload.post_type in ("tip", "solution"):
        award_xp(db, current_user.id, group.skill_id, "helped_peer", post.id)
        award_badge(db, current_user.id, "helpful_peer")
    db.commit()
    db.refresh(post)
    return {"id": post.id, "group_id": group_id, "post_type": post.post_type, "title": post.title,
            "content": post.content, "resource_url": post.resource_url, "author": current_user.name}


@router.patch("/groups/posts/{post_id}")
def update_group_post(post_id: int, payload: LearningGroupPostUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    post = db.get(LearningGroupPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Group post not found")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the post author can modify this post")
    if not membership(db, post.group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join this group to modify posts")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(post, field, value)
    db.commit()
    db.refresh(post)
    return {"id": post.id, "post_type": post.post_type, "title": post.title,
            "content": post.content, "resource_url": post.resource_url}


@router.delete("/groups/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group_post(post_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    post = db.get(LearningGroupPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Group post not found")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the post author can delete this post")
    db.delete(post)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/groups/posts/{post_id}/react")
def toggle_group_post_reaction(post_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    post = db.get(LearningGroupPost, post_id)
    if not post or not membership(db, post.group_id, current_user.id):
        raise HTTPException(status_code=404, detail="Group post not found")
    reaction = db.query(LearningGroupPostReaction).filter_by(post_id=post_id, user_id=current_user.id).first()
    if reaction:
        db.delete(reaction)
        reacted = False
    else:
        db.add(LearningGroupPostReaction(post_id=post_id, user_id=current_user.id))
        reacted = True
        if current_user.id != post.user_id:
            group = db.get(LearningGroup, post.group_id)
            existing_xp = db.query(CourseXP).filter_by(
                user_id=post.user_id, skill_id=group.skill_id, activity_type="helped_peer", reference_id=post.id
            ).first()
            if not existing_xp:
                award_xp(db, post.user_id, group.skill_id, "helped_peer", post.id)
            award_badge(db, post.user_id, "helpful_peer")
    db.commit()
    return {"reacted": reacted, "reaction_count": db.query(LearningGroupPostReaction).filter_by(post_id=post_id).count()}


@router.post("/courses/{skill_id}/complete")
def complete_course(skill_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    skill = db.get(Skill, skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    existing = db.query(CourseXP).filter_by(user_id=current_user.id, skill_id=skill_id, activity_type="course_completed").first()
    if existing:
        raise HTTPException(status_code=409, detail="This course has already been marked complete")
    has_completed_goal = db.query(LearningGoal).filter_by(user_id=current_user.id, skill_id=skill_id, status="completed").first()
    has_assessment = db.query(LearningProgress).filter(
        LearningProgress.user_id == current_user.id,
        LearningProgress.skill_id == skill_id,
        LearningProgress.after_score >= 80,
    ).first()
    has_group_progress = db.query(LearningGroupMember).join(
        LearningGroup, LearningGroup.id == LearningGroupMember.group_id
    ).filter(
        LearningGroupMember.user_id == current_user.id,
        LearningGroup.skill_id == skill_id,
        LearningGroupMember.current_progress == 100,
    ).first()
    if not (has_completed_goal or has_assessment or has_group_progress):
        raise HTTPException(status_code=400, detail="Complete a learning goal, score at least 80 on an assessment, or finish group progress first")
    award_xp(db, current_user.id, skill_id, "course_completed")
    award_badge(db, current_user.id, "course_finisher")
    notify(db, current_user.id, f"Course completed: {skill.name}. You earned 50 XP.", "course_completed")
    db.commit()
    return {"skill_id": skill_id, "skill_name": skill.name, "xp_awarded": XP_VALUES["course_completed"], "completed": True}


@router.get("/groups/{group_id}/sessions")
def list_group_sessions(group_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    if not membership(db, group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join this group to view its sessions")
    sessions = db.query(LearningGroupSession).filter_by(group_id=group_id).order_by(
        LearningGroupSession.session_date, LearningGroupSession.start_time
    ).all()
    result = []
    for item in sessions:
        records = db.query(LearningGroupSessionAttendance).filter_by(group_session_id=item.id).all()
        current = next((row for row in records if row.user_id == current_user.id), None)
        result.append({
            "id": item.id, "title": item.title, "description": item.description,
            "date": item.session_date, "start_time": item.start_time, "end_time": item.end_time,
            "meeting_link": item.meeting_link, "status": item.status,
            "host_id": item.host_id, "host_name": db.get(User, item.host_id).name,
            "registered_count": sum(row.registered for row in records),
            "attendee_count": sum(row.attended for row in records),
            "registered": bool(current and current.registered),
            "attended": bool(current and current.attended),
            "participants": [{
                "user_id": row.user_id,
                "name": db.get(User, row.user_id).name,
                "registered": row.registered,
                "attended": row.attended,
            } for row in records],
        })
    return result


@router.post("/groups/{group_id}/sessions", status_code=status.HTTP_201_CREATED)
def create_group_session(group_id: int, payload: LearningGroupSessionCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if not membership(db, group_id, current_user.id):
        raise HTTPException(status_code=403, detail="Join the group before scheduling a session")
    if payload.session_date < date.today() or payload.end_time <= payload.start_time:
        raise HTTPException(status_code=422, detail="Choose a future date and an end time after the start time")
    group = db.get(LearningGroup, group_id)
    session = LearningGroupSession(group_id=group_id, host_id=current_user.id, title=payload.title,
        description=payload.description,
        session_date=payload.session_date, start_time=payload.start_time, end_time=payload.end_time,
        meeting_link=payload.meeting_link)
    db.add(session)
    db.flush()
    db.add(LearningGroupSessionAttendance(group_session_id=session.id, user_id=current_user.id, registered=True, attended=False))
    db.query(LearningGroupMember).filter_by(group_id=group_id).all()
    members = db.query(LearningGroupMember).filter_by(group_id=group_id).all()
    for member in members:
        if member.user_id != current_user.id:
            notify(db, member.user_id, f"New {group.name} session: {payload.title} on {payload.session_date}.", "group_session")
    db.commit()
    db.refresh(session)
    return {"id": session.id, "group_id": group_id, "title": session.title, "date": session.session_date,
            "start_time": session.start_time, "end_time": session.end_time, "status": session.status}


@router.patch("/groups/sessions/{session_id}")
def update_group_session(session_id: int, payload: LearningGroupSessionUpdate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(LearningGroupSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Group session not found")
    group = db.get(LearningGroup, session.group_id)
    if not group or current_user.id not in (group.creator_id, session.host_id):
        raise HTTPException(status_code=403, detail="Only the group owner or session host can update this session")
    if session.status == "completed":
        raise HTTPException(status_code=409, detail="Completed sessions cannot be changed")
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(session, field, value)
    if session.end_time <= session.start_time:
        raise HTTPException(status_code=422, detail="End time must be after start time")
    if session.session_date < date.today():
        raise HTTPException(status_code=422, detail="Session date must be today or later")
    db.commit()
    for member in db.query(LearningGroupMember).filter_by(group_id=session.group_id).all():
        notify(db, member.user_id, f"Updated {group.name} session: {session.title}.", "group_session")
    db.commit()
    db.refresh(session)
    return {"id": session.id, "title": session.title, "description": session.description,
            "date": session.session_date, "start_time": session.start_time,
            "end_time": session.end_time, "meeting_link": session.meeting_link, "status": session.status}


@router.post("/groups/sessions/{session_id}/attend")
def attend_group_session(session_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(LearningGroupSession, session_id)
    if not session or not membership(db, session.group_id, current_user.id):
        raise HTTPException(status_code=404, detail="Group session not found")
    if session.status == "completed":
        raise HTTPException(status_code=409, detail="Cannot register for a completed session")
    attendance = db.query(LearningGroupSessionAttendance).filter_by(group_session_id=session_id, user_id=current_user.id).first()
    if not attendance:
        attendance = LearningGroupSessionAttendance(group_session_id=session_id, user_id=current_user.id,
                                                    registered=True, attended=False)
        db.add(attendance)
    elif attendance.attended:
        raise HTTPException(status_code=409, detail="Attendance is already confirmed")
    else:
        attendance.registered = True
    db.commit()
    return {"session_id": session.id, "registered": True, "attended": attendance.attended}


@router.delete("/groups/sessions/{session_id}/attend", status_code=status.HTTP_204_NO_CONTENT)
def leave_group_session(session_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    session = db.get(LearningGroupSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Group session not found")
    attendance = db.query(LearningGroupSessionAttendance).filter_by(
        group_session_id=session_id, user_id=current_user.id
    ).first()
    if not attendance:
        raise HTTPException(status_code=404, detail="You are not attending this session")
    if attendance.attended:
        raise HTTPException(status_code=409, detail="Confirmed attendance cannot be cancelled")
    attendance.registered = False
    attendance.attended = False
    db.delete(attendance)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/groups/sessions/{session_id}/participants/{participant_id}/attendance")
def confirm_group_attendance(session_id: int, participant_id: int, payload: GroupAttendanceUpdate,
                             current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(LearningGroupSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Group session not found")
    if current_user.id != session.host_id:
        raise HTTPException(status_code=403, detail="Only the session host can confirm attendance")
    attendance = db.query(LearningGroupSessionAttendance).filter_by(
        group_session_id=session_id, user_id=participant_id
    ).first()
    if not attendance or not attendance.registered:
        raise HTTPException(status_code=404, detail="The participant is not registered for this session")
    if payload.attended and not attendance.attended:
        attendance.attended = True
        group = db.get(LearningGroup, session.group_id)
        existing_xp = db.query(CourseXP).filter_by(
            user_id=participant_id, skill_id=group.skill_id,
            activity_type="session_attended", reference_id=session.id,
        ).first()
        if not existing_xp:
            award_xp(db, participant_id, group.skill_id, "session_attended", session.id)
        award_badge(db, participant_id, "first_group_session")
        issue_badges(db, participant_id)
    elif not payload.attended:
        attendance.attended = False
    db.commit()
    return {"session_id": session.id, "user_id": participant_id,
            "registered": attendance.registered, "attended": attendance.attended}


@router.patch("/groups/sessions/{session_id}/complete")
def complete_group_session(session_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    session = db.get(LearningGroupSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Group session not found")
    group = db.get(LearningGroup, session.group_id)
    if not group or current_user.id not in (group.creator_id, session.host_id):
        raise HTTPException(status_code=403, detail="Only the group owner or session host can complete this session")
    if session.status == "completed":
        return {"id": session.id, "status": session.status}
    session.status = "completed"
    attendances = db.query(LearningGroupSessionAttendance).filter_by(group_session_id=session.id).all()
    for attendance in attendances:
        if attendance.attended:
            award_xp(db, attendance.user_id, group.skill_id, "session_attended", session.id)
            award_badge(db, attendance.user_id, "first_group_session")
            issue_badges(db, attendance.user_id)
    db.commit()
    return {"id": session.id, "status": session.status}


@router.get("/reminders")
def learning_reminders(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> list[dict]:
    now = datetime.now()
    horizon = now + timedelta(days=1)
    one_hour = now + timedelta(hours=1)
    reminders = []
    membership_rows = db.query(LearningGroupMember).filter_by(user_id=current_user.id).all()
    group_ids = [row.group_id for row in membership_rows]
    if group_ids:
        group_sessions = db.query(LearningGroupSession).filter(
            LearningGroupSession.group_id.in_(group_ids), LearningGroupSession.status == "scheduled",
            LearningGroupSession.session_date <= horizon.date(),
        ).all()
        for session in group_sessions:
            starts = datetime.combine(session.session_date, session.start_time)
            group = db.get(LearningGroup, session.group_id)
            if now <= starts <= one_hour:
                reminders.append({"type": "group_session", "message": f"Your {group.name} group session starts in 1 hour.", "session_id": session.id, "starts_at": starts})
            elif one_hour < starts <= horizon:
                reminders.append({"type": "group_session", "message": f"Your {group.name} group session is tomorrow at {session.start_time.strftime('%I:%M %p')}.", "session_id": session.id, "starts_at": starts})
    personal = db.query(ExchangeSession).filter(
        ExchangeSession.status == "scheduled",
        or_(ExchangeSession.user_id == current_user.id, ExchangeSession.partner_user_id == current_user.id),
        ExchangeSession.session_date <= horizon.date(),
    ).all()
    for session in personal:
        if not session.session_date or not session.start_time:
            continue
        starts = datetime.combine(session.session_date, session.start_time)
        if now <= starts <= one_hour:
            label = "starts in 1 hour"
        elif one_hour < starts <= horizon:
            label = "is tomorrow"
        else:
            continue
        skill_id = session.skill_offered_id or session.skill_requested_id
        skill = db.get(Skill, skill_id) if skill_id else None
        reminders.append({"type": "session", "message": f"Your {skill.name if skill else 'learning'} session {label}.", "session_id": session.id, "starts_at": starts})
    for reminder in reminders:
        existing = db.query(Notification).filter(
            Notification.user_id == current_user.id,
            Notification.message == reminder["message"],
            Notification.created_at >= datetime.now().astimezone() - timedelta(days=1),
        ).first()
        if not existing:
            notify(db, current_user.id, reminder["message"], "session_reminder")
    if reminders:
        db.commit()
    return reminders


@router.get("/leaderboard")
def overall_leaderboard(limit: int = Query(default=50, ge=1, le=100), current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    score_rows = db.query(CourseXP.user_id, func.sum(CourseXP.points).label("points")).group_by(
        CourseXP.user_id
    ).order_by(func.sum(CourseXP.points).desc()).all()
    leaderboard = []
    current_rank = None
    for rank, (user_id, points) in enumerate(score_rows, 1):
        user = db.get(User, user_id)
        if not user or not user.is_active:
            continue
        badges = db.query(UserBadge).filter_by(user_id=user_id).count()
        leaderboard.append({"rank": rank, "user_id": user_id, "name": user.name, "points": int(points or 0), "achievements": badges})
        if user_id == current_user.id:
            current_rank = leaderboard[-1]
    leaderboard = leaderboard[:limit]
    return {
        "points_formula": {
            "session_attended": 10,
            "assessment_completed": 20,
            "helped_peer": 15,
            "resource_shared": 10,
            "goal_completed": 25,
            "course_completed": 50,
        },
        "leaderboard": leaderboard,
        "current_user": current_rank,
    }


@router.get("/leaderboard/{skill_id}")
def course_leaderboard(skill_id: int, limit: int = Query(default=20, ge=1, le=100), current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    skill = db.get(Skill, skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    scores = db.query(CourseXP.user_id, func.sum(CourseXP.points).label("points")).filter_by(skill_id=skill_id).group_by(CourseXP.user_id).order_by(func.sum(CourseXP.points).desc()).limit(limit).all()
    rows = []
    for rank, (user_id, points) in enumerate(scores, 1):
        user = db.get(User, user_id)
        progress_rows = db.query(LearningProgress).filter_by(user_id=user_id, skill_id=skill_id).all()
        badges = db.query(UserBadge).filter_by(user_id=user_id).all()
        progress = round(sum(row.after_score for row in progress_rows) / len(progress_rows)) if progress_rows else 0
        rows.append({"rank": rank, "user_id": user_id, "name": user.name, "xp": int(points), "progress": progress,
                     "badges": [badge.badge_name for badge in badges]})
    return {"skill_id": skill.id, "skill_name": skill.name, "leaderboard": rows}


@router.get("/me/achievements")
def my_achievements(current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    issue_badges(db, current_user.id)
    db.commit()
    total_xp = db.query(func.coalesce(func.sum(CourseXP.points), 0)).filter_by(user_id=current_user.id).scalar()
    badges = db.query(UserBadge).filter_by(user_id=current_user.id).order_by(UserBadge.awarded_at.desc()).all()
    by_course = db.query(CourseXP.skill_id, func.sum(CourseXP.points)).filter_by(user_id=current_user.id).group_by(CourseXP.skill_id).all()
    earned_codes = {row.badge_code for row in badges}
    badge_progress = []
    completed_sessions = db.query(ExchangeSession).filter(
        ExchangeSession.status == "completed",
        or_(ExchangeSession.user_id == current_user.id, ExchangeSession.partner_user_id == current_user.id),
    ).count()
    completed_goals = db.query(LearningGoal).filter_by(user_id=current_user.id, status="completed").count()
    group_attendance = db.query(LearningGroupSessionAttendance).filter_by(user_id=current_user.id, attended=True).count()
    for code, name in BADGES.items():
        progress = 0
        target = 1
        if code in ("five_sessions", "ten_sessions"):
            target = 5 if code == "five_sessions" else 10
            progress = completed_sessions
        elif code in ("first_group_session", "helpful_peer"):
            progress = group_attendance if code == "first_group_session" else 0
        elif code == "course_finisher":
            progress = completed_goals
        badge_progress.append({"code": code, "name": name, "earned": code in earned_codes,
                               "progress": min(progress, target), "target": target})
    return {"total_xp": int(total_xp or 0), "badges": [{"code": row.badge_code, "name": row.badge_name, "awarded_at": row.awarded_at} for row in badges],
            "badge_progress": badge_progress,
            "course_xp": [{"skill_id": skill_id, "skill_name": db.get(Skill, skill_id).name, "xp": int(points)} for skill_id, points in by_course]}


@router.get("/profile/{user_id}")
def learning_profile(user_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Member not found")
    blocked = db.query(UserBlock).filter(or_(
        (UserBlock.blocker_id == current_user.id) & (UserBlock.blocked_id == user_id),
        (UserBlock.blocker_id == user_id) & (UserBlock.blocked_id == current_user.id),
    )).first()
    if blocked and current_user.id != user_id:
        raise HTTPException(status_code=404, detail="Member not found")
    teach = db.query(UserTeachSkill).filter_by(user_id=user_id).all()
    learn = db.query(UserLearnSkill).filter_by(user_id=user_id).all()
    progress = db.query(LearningProgress).filter_by(user_id=user_id).all()
    completed = db.query(ExchangeSession).filter(
        ExchangeSession.status == "completed", or_(ExchangeSession.user_id == user_id, ExchangeSession.partner_user_id == user_id)
    ).count()
    successful = sum(row.after_score > row.before_score for row in progress)
    avg_rating = db.query(func.avg(Review.rating)).filter_by(reviewed_user_id=user_id).scalar() or 0
    total = db.query(ExchangeSession).filter(or_(ExchangeSession.user_id == user_id, ExchangeSession.partner_user_id == user_id)).count()
    reliability = round((completed / max(total, 1) * .4 + successful / max(len(progress), 1) * .25 + float(avg_rating) / 5 * .35) * 100)
    badges = db.query(UserBadge).filter_by(user_id=user_id).all()
    return {"id": user.id, "name": user.name, "bio": user.bio, "location": user.location,
            "department": user.department, "year_of_study": user.year_of_study,
            "preferred_communication": user.preferred_communication,
            "completed_sessions": completed, "rating": round(float(avg_rating), 1), "reliability_score": reliability,
            "skills_to_teach": [{"name": db.get(Skill, row.skill_id).name, "proficiency": row.proficiency_level} for row in teach],
            "skills_to_learn": [{"name": db.get(Skill, row.skill_id).name, "proficiency": row.proficiency_level} for row in learn],
            "learning_progress": [{"skill_name": db.get(Skill, row.skill_id).name if row.skill_id else "Learning", "before": row.before_score, "after": row.after_score} for row in progress],
            "badges": [row.badge_name for row in badges], "successful_exchanges": completed}


@router.post("/users/{user_id}/block")
def block_user(user_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if user_id == current_user.id or not db.get(User, user_id):
        raise HTTPException(status_code=404, detail="Member not found")
    if not db.query(UserBlock).filter_by(blocker_id=current_user.id, blocked_id=user_id).first():
        db.add(UserBlock(blocker_id=current_user.id, blocked_id=user_id))
        db.commit()
    return {"blocked_user_id": user_id, "blocked": True}


@router.delete("/users/{user_id}/block", status_code=status.HTTP_204_NO_CONTENT)
def unblock_user(user_id: int, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> Response:
    block = db.query(UserBlock).filter_by(blocker_id=current_user.id, blocked_id=user_id).first()
    if not block:
        raise HTTPException(status_code=404, detail="Block not found")
    db.delete(block)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/users/{user_id}/report", status_code=status.HTTP_201_CREATED)
def report_user(user_id: int, payload: UserReportCreate, current_user: User = Depends(get_current_user), db: DbSession = Depends(get_db)) -> dict:
    if user_id == current_user.id or not db.get(User, user_id):
        raise HTTPException(status_code=404, detail="Member not found")
    report = UserReport(reporter_id=current_user.id, reported_user_id=user_id, reason=payload.reason, details=payload.details)
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "status": report.status, "created_at": report.created_at}
