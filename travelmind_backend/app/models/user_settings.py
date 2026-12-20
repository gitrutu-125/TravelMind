from sqlalchemy import Column, ForeignKey, Integer, JSON

from app.database import Base


class UserSettings(Base):
    __tablename__ = "user_settings"

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    settings = Column(JSON, nullable=False, default=dict)
