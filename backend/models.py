
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime

from backend.database import Base


class AnalysisSession(Base):

    __tablename__ = "analysis_sessions"

    id = Column(Integer, primary_key=True, index=True)

    input_type = Column(String, nullable=False)

    status = Column(String, default="Pending")

    filename = Column(String, nullable=True)

    started_at = Column(DateTime, default=datetime.now)

    completed_at = Column(DateTime, nullable=True)

    detections = relationship(
        "Detection",
        back_populates="session",
        cascade="all, delete-orphan"
    )

    alerts = relationship(
        "Alert",
        back_populates="session",
        cascade="all, delete-orphan"
    )


class Detection(Base):

    __tablename__ = "detections"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("analysis_sessions.id")
    )

    object_name = Column(String, nullable=False)

    count = Column(Integer, default=0)

    timestamp = Column(DateTime, default=datetime.now)

    session = relationship(
        "AnalysisSession",
        back_populates="detections"
    )


class Alert(Base):

    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(
        Integer,
        ForeignKey("analysis_sessions.id")
    )

    object_name = Column(String, nullable=False)

    detected_count = Column(Integer)

    threshold = Column(Integer)

    severity = Column(String)

    event = Column(String)

    timestamp = Column(DateTime, default=datetime.now)

    session = relationship(
        "AnalysisSession",
        back_populates="alerts"
    )
