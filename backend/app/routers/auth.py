from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.auth import Token, UserLogin
from app.schemas.user import UserCreate, UserPublic
from app.security import create_access_token, get_current_user, get_password_hash, verify_password

router = APIRouter()


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register_user(user: UserCreate, db: Session = Depends(get_db)) -> User:
    normalized_email = str(user.email).strip().lower()
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="This email address is already registered. Please sign in instead.")

    db_user = User(
        name=user.name,
        email=normalized_email,
        hashed_password=get_password_hash(user.password),
        bio=user.bio,
        location=user.location,
        preferred_language=user.preferred_language,
        skill_level=user.skill_level,
        profile_picture=user.profile_picture,
    )
    db.add(db_user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This email address is already registered. Please sign in instead.",
        ) from exc
    db.refresh(db_user)
    return db_user


@router.post("/login", response_model=Token)
def login_user(user: UserLogin, db: Session = Depends(get_db)) -> dict[str, str]:
    db_user = db.query(User).filter(func.lower(User.email) == str(user.email).strip().lower()).first()
    if not db_user or not verify_password(user.password, db_user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(subject=db_user.email)
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserPublic)
def get_current_user_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user
