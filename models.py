# models.py
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    # ----- নতুন ফিল্ড -----
    first_name = Column(String(80), nullable=False)
    last_name  = Column(String(80), nullable=False)
    phone      = Column(String(20), unique=True, nullable=False, index=True)
    email      = Column(String(255), unique=True, nullable=False, index=True)

    # ----- Auth -----
    hashed_password = Column(String, nullable=False)
    role            = Column(String(20), default="user", nullable=False)

    # ----- Status -----
    is_active   = Column(Boolean, default=True,  nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())