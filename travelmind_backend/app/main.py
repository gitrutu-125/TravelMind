
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, engine, get_db
from app.routers import auth, trips

# Import models so SQLAlchemy knows about them.
from app.models.user import User
from app.models.user_settings import UserSettings
from app.models.saved_trip import SavedTrip


app = FastAPI(
    title="TravelMind API",
    description="Backend API for TravelMind",
    version="1.0.0"
)

if settings.CORS_ORIGINS:
    if "*" in settings.CORS_ORIGINS:
        raise ValueError(
            "CORS_ORIGINS must list explicit origins; wildcard origins are not allowed."
        )
    from fastapi.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
    )


Base.metadata.create_all(bind=engine)

# Existing authentication router
app.include_router(auth.router)

# New trip planning router
app.include_router(trips.router)


@app.get("/")
def home():
    return {
        "status": "success",
        "message": "Welcome to TravelMind Backend!"
    }


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="TravelMind backend or database is unavailable",
        ) from None

    return {
        "status": "success",
        "message": "TravelMind backend is running"
    }
