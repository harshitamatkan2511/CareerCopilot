from sqlalchemy import (
    Column, String, Integer, Float, Text, DateTime, ForeignKey, Boolean
)
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    profiles = relationship("Profile", back_populates="user", uselist=False)
    matches = relationship("Match", back_populates="user")
    applications = relationship("Application", back_populates="user")
    generated_docs = relationship("GeneratedDoc", back_populates="user")


class Profile(Base):
    __tablename__ = "profiles"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    raw_text = Column(Text, nullable=False)
    parsed_json = Column(Text, nullable=False)  # JSON string
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="profiles")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    company = Column(String, nullable=False)
    location = Column(String)
    salary_min = Column(Float, nullable=True)
    salary_max = Column(Float, nullable=True)
    description = Column(Text, nullable=False)
    source = Column(String, default="adzuna")
    url = Column(String)
    hash = Column(String, unique=True, nullable=False, index=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    matches = relationship("Match", back_populates="job")
    applications = relationship("Application", back_populates="job")
    generated_docs = relationship("GeneratedDoc", back_populates="job")


class Match(Base):
    __tablename__ = "matches"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False, index=True)
    match_score = Column(Float, nullable=False)
    growth_score = Column(Float, nullable=False)
    final_score = Column(Float, nullable=False)
    risk_label = Column(String)  # Low Risk Apply | Medium Risk Apply | High Risk Apply | Skip
    score_breakdown_json = Column(Text)  # JSON string
    explainability_json = Column(Text)   # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="matches")
    job = relationship("Job", back_populates="matches")


class Application(Base):
    __tablename__ = "applications"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False, index=True)
    status = Column(String, default="saved")  # saved | applied | ignored
    applied_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="applications")
    job = relationship("Job", back_populates="applications")


class GeneratedDoc(Base):
    __tablename__ = "generated_docs"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    job_id = Column(String, ForeignKey("jobs.id"), nullable=False, index=True)
    type = Column(String, nullable=False)  # resume | cover_letter | interview_prep
    content = Column(Text, nullable=False)
    validation_flags_json = Column(Text, nullable=True)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="generated_docs")
    job = relationship("Job", back_populates="generated_docs")


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(String, primary_key=True)
    agent_name = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=True, index=True)
    job_id = Column(String, nullable=True)
    input_summary = Column(Text)
    output_summary = Column(Text)
    duration_ms = Column(Integer)
    token_count = Column(Integer)
    status = Column(String, default="success")  # success | error
    created_at = Column(DateTime, default=datetime.utcnow)
