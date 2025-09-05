# mcp-orchestration/app/services/database.py - IMPROVED DATABASE SERVICE
import asyncio
import logging
import os
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload
from sqlalchemy import select, func, desc, update, text
from contextlib import asynccontextmanager

from app.models import Base, ChatSession, ChatMessage

logger = logging.getLogger(__name__)

class DatabaseService:
    def __init__(self, database_url: str = None):
        """Initialize DatabaseService with configurable connection string"""
        
        # Priority: 1. Parameter, 2. Environment variable, 3. Default
        if database_url:
            self.database_url = database_url
        else:
            # Try environment variable first for security
            self.database_url = os.getenv(
                "DATABASE_URL", 
                # Default AWS RDS connection (should be moved to .env file)
                "postgres:kAhlCnTp3JClWQviJWGTJEvy1yV1Z0Zi@gsc-lms-uat.cvmu4y2suf5s.ap-south-1.rds.amazonaws.com:5432/gsc_uat"
            )
        
        self.engine = None
        self.session_factory = None
        self._initialized = False
        
        # Log connection info (hide password for security)
        safe_url = self.database_url
        if '@' in safe_url:
            # Hide password in logs: user:password@host -> user:***@host
            parts = safe_url.split('@')
            if ':' in parts[0]:
                user_pass = parts[0].split(':')
                if len(user_pass) >= 2:
                    safe_url = f"{user_pass[0]}:***@{parts[1]}"
        
        logger.info(f"🔗 Database URL configured: {safe_url}")

    async def test_connection(self) -> Dict[str, Any]:
        """Test database connection before initialization"""
        try:
            logger.info("🧪 Testing database connection...")
            
            # Create a temporary engine just for testing
            temp_engine = create_async_engine(
                self.database_url,
                echo=False,
                pool_size=10,
                max_overflow=20,
                pool_pre_ping=True
            )
            
            async with temp_engine.begin() as conn:
                # Test with a simple query
                result = await conn.execute(text("SELECT 1 as test"))
                test_result = result.fetchone()
                
                if test_result and test_result[0] == 1:
                    logger.info("✅ Database connection test successful")
                    await temp_engine.dispose()
                    return {
                        "status": "success",
                        "message": "Database connection successful",
                        "test_query_result": test_result[0]
                    }
                    
            await temp_engine.dispose()
            return {
                "status": "error", 
                "message": "Test query failed"
            }
            
        except Exception as e:
            logger.error(f"❌ Database connection test failed: {str(e)}")
            
            # Provide specific error guidance
            error_msg = str(e)
            if "connection refused" in error_msg.lower():
                guidance = "Database server is not accessible. Check host, port, and network connectivity."
            elif "authentication failed" in error_msg.lower():
                guidance = "Invalid username or password. Check your credentials."
            elif "database" in error_msg.lower() and "does not exist" in error_msg.lower():
                guidance = "Target database does not exist. Create the database or check the database name."
            elif "timeout" in error_msg.lower():
                guidance = "Connection timeout. Check network connectivity and server status."
            else:
                guidance = "Check your database configuration and network connectivity."
                
            return {
                "status": "error",
                "message": f"Database connection failed: {error_msg}",
                "guidance": guidance
            }

    async def initialize(self):
        """Initialize database connection and create tables if needed"""
        try:
            logger.info("🚀 Initializing database connection...")
            
            # Test connection first
            test_result = await self.test_connection()
            if test_result["status"] != "success":
                raise Exception(f"Connection test failed: {test_result['message']}")
            
            # Create the main engine
            self.engine = create_async_engine(
                self.database_url,
                echo=False,  # Set to True for SQL debugging
                pool_size=10,
                max_overflow=20,
                pool_recycle=3600,  # 1 hour
                pool_pre_ping=True,
                # AWS RDS specific settings
                connect_args={
                    "server_settings": {
                        "application_name": "gms_chatbot",
                    }
                }
            )
            
            self.session_factory = async_sessionmaker(
                bind=self.engine,
                class_=AsyncSession,
                expire_on_commit=False
            )
            
            # Create tables if they don't exist
            logger.info("📋 Creating database tables if needed...")
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                
            # Verify table creation
            async with self.engine.begin() as conn:
                result = await conn.execute(
                    text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
                )
                tables = [row[0] for row in result.fetchall()]
                logger.info(f"📋 Available tables: {tables}")
                
            logger.info("✅ Database connection established and tables verified")
            self._initialized = True
            
        except Exception as e:
            logger.error(f"❌ Database initialization failed: {str(e)}")
            
            # Provide helpful error messages
            error_msg = str(e)
            if "connection refused" in error_msg.lower():
                logger.error("💡 Possible fixes:")
                logger.error("   1. Check if database server is running")
                logger.error("   2. Verify host and port are correct") 
                logger.error("   3. Check network connectivity/firewall rules")
            elif "authentication failed" in error_msg.lower():
                logger.error("💡 Authentication issue - verify username and password")
            elif "database" in error_msg.lower() and "does not exist" in error_msg.lower():
                logger.error("💡 Target database doesn't exist - create it first")
            
            raise

    @asynccontextmanager
    async def get_session(self):
        """Get database session with automatic cleanup and error handling"""
        if not self._initialized:
            await self.initialize()
            
        session = None
        try:
            session = self.session_factory()
            yield session
            
        except Exception as e:
            if session:
                await session.rollback()
            logger.error(f"❌ Database session error: {str(e)}")
            raise
            
        finally:
            if session:
                await session.close()

    async def create_or_get_session(self, session_id: str, user_id: str = None, title: str = None) -> ChatSession:
        """Create a new chat session or get existing one"""
        async with self.get_session() as db:
            try:
                # Check if session exists
                result = await db.execute(select(ChatSession).where(ChatSession.session_id == session_id))
                existing_session = result.scalar_one_or_none()
                
                if existing_session:
                    # Update last activity
                    await db.execute(
                        update(ChatSession)
                        .where(ChatSession.session_id == session_id)
                        .values(last_activity=datetime.now())
                    )
                    await db.commit()
                    logger.info(f"📝 Updated existing session: {session_id}")
                    return existing_session
                
                # Create new session
                new_session = ChatSession(
                    session_id=session_id,
                    user_id=user_id,
                    title=title or f"Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                    created_at=datetime.now(),
                    last_activity=datetime.now(),
                    message_count=0,
                    status='active'
                )
                
                db.add(new_session)
                await db.commit()
                await db.refresh(new_session)
                
                logger.info(f"✅ Created new chat session: {session_id}")
                return new_session
                
            except Exception as e:
                logger.error(f"❌ Error creating/getting session {session_id}: {str(e)}")
                await db.rollback()
                raise

    async def save_message(self, session_id: str, message_id: str, content: str, sender: str, 
                          message_type: str = 'text', tool_data: dict = None) -> ChatMessage:
        """Save a chat message to database"""
        async with self.get_session() as db:
            try:
                # Create the message
                new_message = ChatMessage(
                    session_id=session_id,
                    message_id=message_id,
                    content=content,
                    sender=sender,
                    message_type=message_type,
                    tool_data=tool_data,
                    created_at=datetime.now(),
                    status='sent'
                )
                
                db.add(new_message)
                
                # Update session message count and last activity
                await db.execute(
                    update(ChatSession)
                    .where(ChatSession.session_id == session_id)
                    .values(
                        message_count=ChatSession.message_count + 1,
                        last_activity=datetime.now(),
                        updated_at=datetime.now()
                    )
                )
                
                await db.commit()
                await db.refresh(new_message)
                
                logger.info(f"💾 Saved message {message_id} to session {session_id} ({sender})")
                return new_message
                
            except Exception as e:
                logger.error(f"❌ Error saving message: {str(e)}")
                await db.rollback()
                raise

    async def get_session_messages(self, session_id: str, limit: int = 1000, offset: int = 0) -> List[ChatMessage]:
        """Get messages for a specific session in chronological order"""
        async with self.get_session() as db:
            try:
                logger.info(f"📨 Getting messages for session: {session_id} (limit: {limit})")
                
                result = await db.execute(
                    select(ChatMessage)
                    .where(ChatMessage.session_id == session_id)
                    .order_by(ChatMessage.created_at.asc())  # Chronological order
                    .limit(limit)
                    .offset(offset)
                )
                
                messages = result.scalars().all()
                logger.info(f"📨 Retrieved {len(messages)} messages for session {session_id}")
                
                # Debug logging for message range
                if messages:
                    first_msg = messages[0]
                    last_msg = messages[-1]
                    logger.info(f"📨 Message range: {first_msg.created_at} to {last_msg.created_at}")
                
                return list(messages)
                    
            except Exception as e:
                logger.error(f"❌ Error getting messages for session {session_id}: {str(e)}")
                return []

    async def get_chat_sessions(self, user_id: str = None, limit: int = 20, offset: int = 0) -> List[ChatSession]:
        """Get chat sessions, optionally filtered by user"""
        async with self.get_session() as db:
            try:
                query = select(ChatSession).where(ChatSession.status == 'active').order_by(desc(ChatSession.last_activity))
                
                if user_id:
                    query = query.where(ChatSession.user_id == user_id)
                    
                result = await db.execute(query.limit(limit).offset(offset))
                sessions = result.scalars().all()
                
                logger.info(f"📚 Retrieved {len(sessions)} chat sessions" + (f" for user {user_id}" if user_id else ""))
                return list(sessions)
                
            except Exception as e:
                logger.error(f"❌ Error getting chat sessions: {str(e)}")
                return []

    async def update_session_title(self, session_id: str, title: str) -> bool:
        """Update session title"""
        async with self.get_session() as db:
            try:
                result = await db.execute(
                    update(ChatSession)
                    .where(ChatSession.session_id == session_id)
                    .values(title=title, updated_at=datetime.now())
                )
                
                if result.rowcount > 0:
                    await db.commit()
                    logger.info(f"✏️ Updated title for session {session_id}: '{title}'")
                    return True
                else:
                    logger.warning(f"⚠️ No session found with id {session_id}")
                    return False
                    
            except Exception as e:
                logger.error(f"❌ Error updating session title: {str(e)}")
                return False

    async def archive_session(self, session_id: str) -> bool:
        """Archive/delete a session"""
        async with self.get_session() as db:
            try:
                result = await db.execute(
                    update(ChatSession)
                    .where(ChatSession.session_id == session_id)
                    .values(status='archived', updated_at=datetime.now())
                )
                
                if result.rowcount > 0:
                    await db.commit()
                    logger.info(f"🗃️ Archived session {session_id}")
                    return True
                else:
                    logger.warning(f"⚠️ No session found with id {session_id}")
                    return False
                    
            except Exception as e:
                logger.error(f"❌ Error archiving session: {str(e)}")
                return False

    async def get_chat_stats(self) -> Dict[str, Any]:
        """Get comprehensive chat statistics"""
        async with self.get_session() as db:
            try:
                # Total active sessions
                total_sessions_result = await db.execute(
                    select(func.count(ChatSession.id))
                    .where(ChatSession.status == 'active')
                )
                total_sessions = total_sessions_result.scalar()
                
                # Total messages
                total_messages_result = await db.execute(select(func.count(ChatMessage.id)))
                total_messages = total_messages_result.scalar()
                
                # Active sessions today
                today = datetime.now().date()
                active_today_result = await db.execute(
                    select(func.count(ChatSession.id))
                    .where(
                        func.date(ChatSession.last_activity) == today,
                        ChatSession.status == 'active'
                    )
                )
                active_today = active_today_result.scalar()
                
                # Messages today
                messages_today_result = await db.execute(
                    select(func.count(ChatMessage.id))
                    .where(func.date(ChatMessage.created_at) == today)
                )
                messages_today = messages_today_result.scalar()
                
                stats = {
                    "total_sessions": total_sessions or 0,
                    "total_messages": total_messages or 0,
                    "active_sessions_today": active_today or 0,
                    "messages_today": messages_today or 0,
                    "average_messages_per_session": round((total_messages or 0) / max(total_sessions or 1, 1), 2),
                    "database_status": "connected",
                    "last_updated": datetime.now().isoformat()
                }
                
                logger.info(f"📊 Retrieved chat stats: {stats}")
                return stats
                
            except Exception as e:
                logger.error(f"❌ Error getting chat stats: {str(e)}")
                return {
                    "total_sessions": 0,
                    "total_messages": 0,
                    "active_sessions_today": 0,
                    "messages_today": 0,
                    "average_messages_per_session": 0,
                    "database_status": "error",
                    "error": str(e)
                }

    async def health_check(self) -> Dict[str, Any]:
        """Perform a comprehensive health check"""
        try:
            start_time = datetime.now()
            
            # Test basic connectivity
            async with self.get_session() as db:
                result = await db.execute(text("SELECT 1 as health_check"))
                health_result = result.fetchone()
                
                if health_result and health_result[0] == 1:
                    end_time = datetime.now()
                    response_time = (end_time - start_time).total_seconds() * 1000  # ms
                    
                    return {
                        "status": "healthy",
                        "response_time_ms": round(response_time, 2),
                        "timestamp": datetime.now().isoformat(),
                        "database_type": "PostgreSQL",
                        "connection_pool_size": self.engine.pool.size() if self.engine else 0,
                        "initialized": self._initialized
                    }
                else:
                    return {
                        "status": "unhealthy",
                        "message": "Health check query failed",
                        "timestamp": datetime.now().isoformat()
                    }
                    
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def close(self):
        """Close database connection gracefully"""
        try:
            if self.engine:
                await self.engine.dispose()
                logger.info("✅ Database connection closed gracefully")
            self._initialized = False
        except Exception as e:
            logger.error(f"❌ Error closing database connection: {str(e)}")

# Global database service instance
db_service = DatabaseService()