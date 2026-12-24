from datetime import datetime,timezone
from sqlalchemy import String,Boolean,DateTime,ForeignKey,Text
from sqlalchemy.orm import Mapped,mapped_column
from .db import Base
def utcnow(): return datetime.now(timezone.utc)
class Admin(Base):
    __tablename__="admins"
    id:Mapped[int]=mapped_column(primary_key=True)
    username:Mapped[str]=mapped_column(String(80),unique=True)
    password_hash:Mapped[str]=mapped_column(String(255))
class Device(Base):
    __tablename__="devices"
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    name:Mapped[str]=mapped_column(String(160))
    platform:Mapped[str]=mapped_column(String(40))
    agent_version:Mapped[str]=mapped_column(String(40),default="0.1.0")
    last_seen:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    disabled:Mapped[bool]=mapped_column(Boolean,default=False)
class Grant(Base):
    __tablename__="grants"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[str]=mapped_column(ForeignKey("devices.id"),index=True)
    permission:Mapped[str]=mapped_column(String(100))
    granted:Mapped[bool]=mapped_column(Boolean,default=False)
    source:Mapped[str]=mapped_column(String(40),default="user")
    decided_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
class Task(Base):
    __tablename__="tasks"
    id:Mapped[int]=mapped_column(primary_key=True)
    device_id:Mapped[str]=mapped_column(ForeignKey("devices.id"),index=True)
    task_type:Mapped[str]=mapped_column(String(80))
    payload:Mapped[str]=mapped_column(Text,default="{}")
    status:Mapped[str]=mapped_column(String(30),default="queued")
    result:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
class Audit(Base):
    __tablename__="audit_events"
    id:Mapped[int]=mapped_column(primary_key=True)
    actor:Mapped[str]=mapped_column(String(100))
    action:Mapped[str]=mapped_column(String(100))
    target:Mapped[str]=mapped_column(String(160),default="")
    detail:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
