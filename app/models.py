# mcp-orchestration/app/models.py - FIXED DATABASE MODELS
from sqlalchemy import Column, String, DateTime, Text, Integer, JSON, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func
from datetime import datetime
import uuid

Base = declarative_base()

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = {"schema": "gms_db"}
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(255), unique=True, nullable=False, index=True)
    user_id = Column(String(255), nullable=True)
    title = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_activity = Column(DateTime(timezone=True), server_default=func.now())
    message_count = Column(Integer, default=0)
    status = Column(String(50), default='active')
    session_metadata = Column(JSON, nullable=True)  # FIXED: renamed from 'metadata'
    
    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "title": self.title or "New Chat",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "message_count": self.message_count or 0,
            "status": self.status or 'active',
            "metadata": self.session_metadata  # Return as 'metadata' for frontend
        }

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = {"schema": "gms_db"}
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(255), nullable=False, index=True)
    message_id = Column(String(255), unique=True, nullable=False)
    content = Column(Text, nullable=False)
    sender = Column(String(10), nullable=False)  # 'user' or 'agent'
    message_type = Column(String(50), default='text')
    tool_data = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    status = Column(String(50), default='sent')
    
    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "message_id": self.message_id,
            "content": self.content,
            "sender": self.sender,
            "message_type": self.message_type or 'text',
            "tool_data": self.tool_data,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "timestamp": self.created_at.isoformat() if self.created_at else None,
            "status": self.status or 'sent'
        }