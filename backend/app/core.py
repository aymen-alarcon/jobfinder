import os
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./jobfinder.db')
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
class Base(DeclarativeBase): pass
class Job(Base):
    __tablename__='jobs'
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(500))
    company: Mapped[str | None]=mapped_column(String(250),nullable=True)
    location: Mapped[str | None]=mapped_column(String(250),nullable=True)
    description: Mapped[str]=mapped_column(Text,default='')
    url: Mapped[str]=mapped_column(Text,unique=True)
    source: Mapped[str]=mapped_column(String(100))
    category: Mapped[str]=mapped_column(String(40),default='Other')
    remote: Mapped[bool]=mapped_column(Boolean,default=False)
    score: Mapped[float]=mapped_column(Float,default=0)
    saved: Mapped[bool]=mapped_column(Boolean,default=False)
    posted_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True),nullable=True)
    first_seen: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    last_seen: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Preference(Base):
    __tablename__='preferences'
    id: Mapped[int]=mapped_column(primary_key=True,default=1)
    keywords: Mapped[str]=mapped_column(Text,default='AI,Machine Learning,Python,React,ServiceNow')
    remote_only: Mapped[bool]=mapped_column(Boolean,default=True)
    min_score: Mapped[int]=mapped_column(Integer,default=0)
class Run(Base):
    __tablename__='runs'
    id: Mapped[int]=mapped_column(primary_key=True)
    started: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
    status: Mapped[str]=mapped_column(String(40),default='running')
    inserted: Mapped[int]=mapped_column(Integer,default=0)
    updated: Mapped[int]=mapped_column(Integer,default=0)
    error: Mapped[str | None]=mapped_column(Text,nullable=True)

class JobAnalysis(Base):
    __tablename__='job_analysis'
    job_id: Mapped[int]=mapped_column(ForeignKey('jobs.id',ondelete='CASCADE'),primary_key=True)
    fingerprint: Mapped[str]=mapped_column(String(64))
    data: Mapped[str]=mapped_column(Text)
    analyzed_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class Notification(Base):
    __tablename__='notifications'
    id: Mapped[int]=mapped_column(primary_key=True)
    job_id: Mapped[int]=mapped_column(ForeignKey('jobs.id',ondelete='CASCADE'))
    channel: Mapped[str]=mapped_column(String(20))
    status: Mapped[str]=mapped_column(String(20),default='pending')
    __table_args__=(UniqueConstraint('job_id','channel'),)

class ApplicationAttempt(Base):
    __tablename__='application_attempts'
    job_id: Mapped[int]=mapped_column(ForeignKey('jobs.id',ondelete='CASCADE'),primary_key=True)
    recipient: Mapped[str]=mapped_column(String(254))
    status: Mapped[str]=mapped_column(String(20),default='pending')
    created: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
