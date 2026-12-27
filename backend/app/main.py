from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401
from app.config import get_settings
from app.database import create_tables
from app.routers.auth import router as auth_router
from app.routers.learning import router as learning_router
from app.routers.platform import router as platform_router
from app.routers.users import router as users_router

app = FastAPI(
    title="SkillSwap API",
    version="0.1.0",
    description="Adaptive reciprocal skill exchange platform backend",
)

settings = get_settings()
allowed_origins = [origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/auth")
app.include_router(users_router, prefix="/api/users")
app.include_router(platform_router, prefix="/api")
app.include_router(learning_router, prefix="/api")


@app.on_event("startup")
async def startup_event() -> None:
    create_tables()


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "skillswap-api"}
