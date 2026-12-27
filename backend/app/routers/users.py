from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.user import UserPublic, UserUpdate
from app.security import get_current_user, get_password_hash

router = APIRouter()


@router.get("/profile", response_model=UserPublic)
def get_user_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.put("/profile", response_model=UserPublic)
def update_user_profile(
    user_update: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    for field, value in user_update.model_dump(exclude_unset=True).items():
        if field == "password" and value is not None:
            current_user.hashed_password = get_password_hash(value)
        elif value is not None:
            setattr(current_user, field, value)

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user
