# mcp-orchestration/app/main.py - WITH JWT TOKEN EXTRACTION AND FORWARDING
from fastapi import FastAPI, HTTPException, Header, WebSocket, WebSocketDisconnect, Depends, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import socketio
from typing import Optional, Dict, Any, List
import logging
from datetime import datetime
import uvicorn
import asyncio
import json

from app.config import Config
from app.services.websocket_service import WebSocketService
from app.services.database import db_service
from app.models import ChatSession, ChatMessage
from app.middleware.auth_middleware import get_current_user, require_auth

# Configure logging
logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="GMS Chat Agent - MCP Orchestration",
    description="Model Context Protocol orchestration layer for GMS Chat Agent with JWT Authentication",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
ws_service = WebSocketService()

# Mount Socket.IO
socket_app = socketio.ASGIApp(ws_service.sio, app)

# Request models
class ChatMessageRequest(BaseModel):
    message: str
    sessionId: Optional[str] = None
    timestamp: Optional[str] = None

class SessionTitleUpdate(BaseModel):
    sessionId: str
    title: str

# Helper function to extract GST number from headers
def extract_gst_number(x_gstno: Optional[str] = Header(None, alias="X-GSTNO")) -> str:
    """Extract and validate GST number from headers"""
    if not x_gstno:
        raise HTTPException(
            status_code=400, 
            detail="X-GSTNO header is required. Please provide your GST number."
        )
    
    # Basic GST format validation (15 characters)
    if len(x_gstno) != 15:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid GST number format: {x_gstno}. GST number must be 15 characters."
        )
    
    logger.info(f"🏢 Using GST number from header: {x_gstno}")
    return x_gstno

# Helper function to extract JWT token from request
def extract_jwt_token(request: Request) -> Optional[str]:
    """Extract JWT token from Authorization header"""
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    
    if auth_header:
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            logger.info(f"🔐 JWT token extracted: {token[:20]}...")
            return token
        else:
            logger.warning("⚠️ Authorization header present but doesn't start with 'Bearer '")
            return auth_header
    
    logger.warning("⚠️ No Authorization header found in request")
    return None

# Database startup/shutdown events
@app.on_event("startup")
async def startup_event():
    """Initialize database on startup"""
    try:
        await db_service.initialize()
        ws_service.set_database_service(db_service)
        logger.info("🚀 Application startup completed with JWT authentication")
    except Exception as e:
        logger.error(f"❌ Startup failed: {str(e)}")
        raise

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on shutdown"""
    try:
        await db_service.close()
        logger.info("🔄 Application shutdown completed")
    except Exception as e:
        logger.error(f"❌ Shutdown error: {str(e)}")

# Health check endpoint (no auth required)
@app.get("/health")
async def health_check():
    """Health check endpoint with database status"""
    try:
        stats = await db_service.get_chat_stats()
        
        return {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "service": "MCP Orchestration with JWT Auth",
            "version": "1.0.0",
            "authentication": "JWT Bearer Token Required",
            "database": {
                "connected": True,
                "stats": stats
            },
            "active_sessions": len(ws_service.active_sessions),
            "available_tools": list(ws_service.tools.keys()),
            "required_headers": {
                "Authorization": "Bearer <jwt_token>",
                "X-GSTNO": "<15_digit_gst_number>"
            }
        }
    except Exception as e:
        logger.error(f"❌ Health check failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")

# MAIN CHAT ENDPOINT WITH JWT AUTH AND TOKEN FORWARDING
@app.post("/chat")
async def process_chat_message_endpoint(
    message_data: ChatMessageRequest,
    request: Request,
    gst_no: str = Depends(extract_gst_number)
):
    """Process chat messages via HTTP POST - Requires JWT authentication and forwards token"""
    try:
        # Authenticate user and extract JWT token
        user = await get_current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required")
        
        # Extract the raw JWT token for forwarding to Java backend
        jwt_token = extract_jwt_token(request)
        
        message = message_data.message.strip()
        session_id = message_data.sessionId or f"http-session-{datetime.now().timestamp()}"
        
        logger.info(f"📨 Authenticated chat message from user {user.get('user_id')}: '{message}' with GST: {gst_no}, JWT: {'Yes' if jwt_token else 'No'}")
        
        # Ensure session exists in database
        await db_service.create_or_get_session(
            session_id=session_id,
            user_id=user.get('user_id'),
            title=f"Chat {datetime.now().strftime('%m/%d %H:%M')}"
        )
        
        # Save user message to database
        user_message_id = f"user-{datetime.now().timestamp()}"
        await db_service.save_message(
            session_id=session_id,
            message_id=user_message_id,
            content=message,
            sender='user',
            message_type='text'
        )
        
        # Process the message through WebSocket service with GST and JWT token
        logger.info(f"🔧 [PROCESS] Processing message with GST: {gst_no}, JWT Token: {'Present' if jwt_token else 'Missing'}")
        response = await ws_service.process_user_message(message, session_id, gst_no, jwt_token)
        
        # Enhanced debug logging
        if response.get('toolData'):
            tool_data = response.get('toolData')
            logger.info(f"🔧 [SAVE] Tool executed: {tool_data.get('tool_name')} with GST: {gst_no} and JWT forwarded")
        
        # Ensure response has required fields
        if not response.get('id'):
            response['id'] = f"msg-{datetime.now().timestamp()}"
        
        if not response.get('timestamp'):
            response['timestamp'] = datetime.now().isoformat()
        
        # Save agent response to database
        await db_service.save_message(
            session_id=session_id,
            message_id=response['id'],
            content=response.get('content', ''),
            sender='agent',
            message_type=response.get('type', 'text'),
            tool_data=response.get('toolData')
        )
        
        logger.info(f"✅ Authenticated chat response sent for user: {user.get('user_id')}")
        
        return {
            "success": True,
            "message": response,
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id,
            "user_id": user.get('user_id'),
            "gst_number": gst_no,
            "jwt_forwarded": bool(jwt_token)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Chat message processing error: {str(e)}")
        
        error_response = {
            "id": f"error-{datetime.now().timestamp()}",
            "content": f"Sorry, I encountered an error processing your message: {str(e)}",
            "sender": "agent",
            "timestamp": datetime.now().isoformat(),
            "type": "error"
        }
        
        return {
            "success": False,
            "error": str(e),
            "message": error_response,
            "timestamp": datetime.now().isoformat()
        }

# DIRECT API ENDPOINTS WITH AUTH AND JWT TOKEN FORWARDING
@app.get("/gates")
async def get_all_gates(
    request: Request,
    gst_no: str = Depends(extract_gst_number)
):
    """Direct endpoint to get all gates - requires authentication and forwards JWT token"""
    try:
        user = await require_auth(request)
        jwt_token = extract_jwt_token(request)
        
        logger.info(f"🚪 Authenticated gates request from user {user.get('user_id')} with GST: {gst_no}, JWT: {'Yes' if jwt_token else 'No'}")
        
        gates_tool = ws_service.tools.get('get_all_gates_tool')
        
        if not gates_tool:
            raise HTTPException(status_code=500, detail="Gates tool not available")
        
        result = await gates_tool.execute({
            'gst_no': gst_no,
            'jwt_token': jwt_token  # Pass JWT token to the tool
        })
        
        if result.get('status') == 'success':
            return {
                "success": True,
                "data": result.get('data'),
                "message": result.get('message'),
                "timestamp": datetime.now().isoformat(),
                "user_id": user.get('user_id'),
                "gst_number": gst_no,
                "jwt_forwarded": bool(jwt_token),
                "backend_endpoint": "http://k8s-gmsingressgroup-902a402dc4-1702122789.ap-south-1.elb.amazonaws.com/gms/api/all"
            }
        else:
            raise HTTPException(
                status_code=400, 
                detail=result.get('message', 'Failed to retrieve gates information')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Direct gates endpoint error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Gates endpoint error: {str(e)}")

@app.get("/gate-pass/{gate_pass_number}")
async def verify_gate_pass(
    gate_pass_number: str,
    request: Request,
    gst_no: str = Depends(extract_gst_number)
):
    """Direct endpoint to verify gate pass - requires authentication and forwards JWT token"""
    try:
        user = await require_auth(request)
        jwt_token = extract_jwt_token(request)
        
        logger.info(f"🎫 Authenticated gate pass verification from user {user.get('user_id')}: {gate_pass_number} with GST: {gst_no}, JWT: {'Yes' if jwt_token else 'No'}")
        
        verify_tool = ws_service.tools.get('verify_gate_pass_tool')
        
        if not verify_tool:
            raise HTTPException(status_code=500, detail="Gate pass verification tool not available")
        
        result = await verify_tool.execute({
            'gate_pass_number': gate_pass_number,
            'gst_no': gst_no,
            'jwt_token': jwt_token  # Pass JWT token to the tool
        })
        
        if result.get('status') == 'success':
            return {
                "success": True,
                "data": result.get('data'),
                "message": result.get('message'),
                "timestamp": datetime.now().isoformat(),
                "gate_pass_number": gate_pass_number,
                "gst_number": gst_no,
                "user_id": user.get('user_id'),
                "jwt_forwarded": bool(jwt_token),
                "backend_endpoint": "http://k8s-gmsingressgroup-902a402dc4-1702122789.ap-south-1.elb.amazonaws.com/gms/api/gateIn/fetch-gateIn-details"
            }
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get('message', 'Failed to verify gate pass')
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Direct gate pass verification error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Gate pass verification error: {str(e)}")

# Continue with other endpoints (session continuation, tools info, etc.)
@app.get("/chat/sessions")
async def get_chat_sessions(
    request: Request,
    limit: int = Query(20, ge=1, le=100)
):
    """Get chat sessions for authenticated user"""
    try:
        user = await require_auth(request)
        user_id = user.get('user_id')
        
        sessions = await db_service.get_chat_sessions(user_id=user_id, limit=limit)
        
        logger.info(f"📋 [SESSIONS] Retrieved {len(sessions)} sessions for user: {user_id}")
        
        return {
            "success": True,
            "sessions": [session.to_dict() for session in sessions],
            "count": len(sessions),
            "user_id": user_id,
            "timestamp": datetime.now().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error getting chat sessions: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get chat sessions: {str(e)}")

@app.post("/chat/sessions/{session_identifier}/continue")
async def continue_session(
    session_identifier: str,
    request: Request
):
    """Continue an existing chat session - authenticated"""
    try:
        user = await require_auth(request)
        
        sessions = await db_service.get_chat_sessions(user_id=user.get('user_id'))
        
        session = None
        for s in sessions:
            if s.id == session_identifier or s.session_id == session_identifier:
                session = s
                break
        
        if not session:
            raise HTTPException(status_code=404, detail=f"Session not found: {session_identifier}")
        
        messages = await db_service.get_session_messages(session_id=session.session_id, limit=1000)
        
        formatted_messages = []
        for msg in messages:
            formatted_msg = {
                'id': msg.message_id,
                'content': msg.content,
                'sender': msg.sender,
                'timestamp': msg.created_at.isoformat() if msg.created_at else None,
                'type': msg.message_type,
                'toolData': msg.tool_data
            }
            formatted_messages.append(formatted_msg)
        
        return {
            "success": True,
            "session": session.to_dict(),
            "messages": formatted_messages,
            "total_messages": len(formatted_messages),
            "user_id": user.get('user_id'),
            "timestamp": datetime.now().isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error continuing session: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to continue session: {str(e)}")

@app.get("/tools")
async def get_tools(request: Request):
    """Get available tools information - requires authentication"""
    try:
        user = await require_auth(request)
        
        tools_info = {}
        for name, tool in ws_service.tools.items():
            tools_info[name] = {
                'name': tool.name,
                'description': tool.description
            }
        
        return {
            "tools": tools_info,
            "count": len(tools_info),
            "user_id": user.get('user_id'),
            "required_headers": {
                "Authorization": "Bearer <jwt_token>",
                "X-GSTNO": "<15_digit_gst_number>"
            },
            "jwt_forwarding": "Enabled - Tokens are forwarded to Java backend",
            "backend_endpoints": {
                "verify_gate_pass_tool": "http://k8s-gmsingressgroup-902a402dc4-1702122789.ap-south-1.elb.amazonaws.com/gms/api/gateIn/fetch-gateIn-details",
                "get_all_gates_tool": "http://k8s-gmsingressgroup-902a402dc4-1702122789.ap-south-1.elb.amazonaws.com/gms/api/all"
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting tools: {str(e)}")

if __name__ == "__main__":
    logger.info("🚀 Starting GMS Chat Agent with JWT Authentication and Token Forwarding")
    logger.info(f"🔧 Configuration: Host={Config.HOST}, Port={Config.PORT}")
    logger.info(f"🔗 GMS Backend URL: {Config.GMS_API_BASE_URL}")
    logger.info("🔐 Authentication: JWT Bearer Token Required")
    logger.info("🔗 JWT Forwarding: Enabled to Java Backend")
    logger.info("🏢 GST Number: Dynamic from X-GSTNO header")
    logger.info(f"🛠️ Available Tools: {list(ws_service.tools.keys())}")
    
    uvicorn.run(
        "app.main:socket_app",
        host=Config.HOST,
        port=Config.PORT,
        reload=Config.DEBUG,
        log_level=Config.LOG_LEVEL.lower()
    )