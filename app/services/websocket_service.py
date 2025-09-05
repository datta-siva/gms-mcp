# mcp-orchestration/app/services/websocket_service.py - COMPLETE FIX FOR METHOD SIGNATURE

import socketio
import asyncio
import json
import re
import uuid
import logging
from typing import Dict, Any, Optional
from datetime import datetime

# Import tools that exist
try:
    from app.tools.verify_gate_in_tool import VerifyGateInTool
    verify_gate_pass_available = True
except ImportError as e:
    logging.warning(f"VerifyGatePassTool not available: {e}")
    verify_gate_pass_available = False

try:
    from app.tools.get_all_gates_tool import GetAllGatesTool
    get_all_gates_available = True
except ImportError as e:
    logging.warning(f"GetAllGatesTool not available: {e}")
    get_all_gates_available = False

try:
    from app.tools.update_hsn_code_tool import UpdateHsnCodeTool
    update_hsn_available = True
except ImportError as e:
    logging.warning(f"UpdateHsnCodeTool not available: {e}")
    update_hsn_available = False

try:
    from app.tools.verify_gate_in_tool import VerifyGateInTool
    verify_gate_in_available = True
except ImportError as e:
    logging.warning(f"VerifyGateInTool not available: {e}")
    verify_gate_in_available = False

logger = logging.getLogger(__name__)


class WebSocketService:
    """WebSocket service for handling real-time communication with clients and database integration."""
    
    def __init__(self):
        """Initialize the WebSocket service with Socket.IO server and available tools."""
        # Initialize Socket.IO server
        self.sio = socketio.AsyncServer(
            cors_allowed_origins="*",
            logger=True,
            engineio_logger=True
        )
        
        # Initialize tools - only add tools that are available
        self.tools = {}
        
        if verify_gate_pass_available:
            self.tools['verify_gate_pass_tool'] = VerifyGateInTool()
        
        if get_all_gates_available:
            self.tools['get_all_gates_tool'] = GetAllGatesTool()
            
        if update_hsn_available:
            self.tools['update_hsn_code_tool'] = UpdateHsnCodeTool()
            
        if verify_gate_in_available:
            self.tools['verify_gate_in_tool'] = VerifyGateInTool()
        
        # Track active sessions
        self.active_sessions = {}
        
        # Database service (will be set by main.py)
        self.db_service = None
        
        self.setup_events()
        logger.info(
            f"🔌 WebSocket service initialized with tools: {list(self.tools.keys())}"
        )
    
    def set_database_service(self, db_service):
        """Set the database service instance"""
        self.db_service = db_service
        logger.info("✅ Database service connected to WebSocket service")
    
    def get_active_sessions(self) -> Dict[str, Any]:
        """Get active session information."""
        return {
            "active_sessions": len(self.active_sessions),
            "sessions": {
                sid: {
                    "connected_at": session["connected_at"].isoformat(), 
                    "message_count": session["message_count"]
                } 
                for sid, session in self.active_sessions.items()
            }
        }
    
    def setup_events(self):
        """Set up Socket.IO event handlers."""
        
        @self.sio.event
        async def connect(sid, environ):
            """Handle client connection."""
            logger.info(f"🔗 Client {sid} connected")
            self.active_sessions[sid] = {
                'connected_at': datetime.now(),
                'message_count': 0
            }
            await self.sio.emit(
                'connection_status', 
                {'status': 'connected'}, 
                room=sid
            )
        
        @self.sio.event
        async def disconnect(sid):
            """Handle client disconnection."""
            logger.info(f"❌ Client {sid} disconnected")
            if sid in self.active_sessions:
                del self.active_sessions[sid]
        
        @self.sio.event
        async def user_message(sid, data):
            """Handle incoming user messages with database saving."""
            try:
                message = data.get('message', '').strip()
                session_id = data.get('sessionId', 'default')
                
                logger.info(f"📩 Message from {sid}: {message}")
                
                # Update session stats
                if sid in self.active_sessions:
                    self.active_sessions[sid]['message_count'] += 1
                
                # Create/get session in database
                if self.db_service:
                    try:
                        await self.db_service.create_or_get_session(
                            session_id=session_id,
                            title=f"Chat {datetime.now().strftime('%m/%d %H:%M')}"
                        )
                        
                        # Save user message to database
                        user_message_id = f"user-{datetime.now().timestamp()}"
                        await self.db_service.save_message(
                            session_id=session_id,
                            message_id=user_message_id,
                            content=message,
                            sender='user',
                            message_type='text'
                        )
                        logger.info(f"💾 Saved user message to database: {user_message_id}")
                    except Exception as db_error:
                        logger.error(f"❌ Database save error (user message): {str(db_error)}")
                
                # Show typing indicator
                await self.sio.emit('typing_start', room=sid)
                
                # Process the message (without GST and JWT for WebSocket - these come from HTTP)
                response = await self.process_user_message(message, session_id)
                
                # Save agent response to database
                if self.db_service:
                    try:
                        await self.db_service.save_message(
                            session_id=session_id,
                            message_id=response.get('id'),
                            content=response.get('content', ''),
                            sender='agent',
                            message_type=response.get('type', 'text'),
                            tool_data=response.get('toolData')
                        )
                        logger.info(f"💾 Saved agent response to database: {response.get('id')}")
                    except Exception as db_error:
                        logger.error(f"❌ Database save error (agent response): {str(db_error)}")
                
                # Stop typing and send response
                await self.sio.emit('typing_stop', room=sid)
                await self.sio.emit('chat_response', response, room=sid)
                
            except Exception as e:
                logger.error(f"❌ Error processing message from {sid}: {str(e)}")
                await self.sio.emit('typing_stop', room=sid)
                
                error_response = {
                    'id': str(uuid.uuid4()),
                    'content': f'❌ Sorry, I encountered an error: {str(e)}',
                    'sender': 'agent',
                    'timestamp': datetime.now().isoformat(),
                    'type': 'error'
                }
                
                # Save error response to database
                if self.db_service:
                    try:
                        session_id = data.get('sessionId', 'default')
                        await self.db_service.save_message(
                            session_id=session_id,
                            message_id=error_response['id'],
                            content=error_response['content'],
                            sender='agent',
                            message_type='error'
                        )
                    except Exception as db_error:
                        logger.error(f"❌ Database save error (error response): {str(db_error)}")
                
                await self.sio.emit('chat_response', error_response, room=sid)
        
        @self.sio.event
        async def ping(sid, data):
            """Handle ping requests."""
            await self.sio.emit(
                'pong', 
                {'timestamp': datetime.now().isoformat()}, 
                room=sid
            )
    
    # ✅ FIXED METHOD SIGNATURE - Now accepts gst_no and jwt_token parameters
    async def process_user_message(
        self, 
        message: str, 
        session_id: str,
        gst_no: str = None,
        jwt_token: str = None
    ) -> Dict[str, Any]:
        """Process user message and determine appropriate response with enhanced database logging."""
        try:
            logger.info(f"🧠 Processing message: '{message}' for session: {session_id}, GST: {gst_no}, JWT: {'Present' if jwt_token else 'Missing'}")
            
            # Analyze the message intent
            intent_result = self.analyze_intent(message)
            tool_name = intent_result['tool']
            params = intent_result['params']
            confidence = intent_result['confidence']
            
            # Add GST and JWT token to params for tool execution
            if gst_no:
                params['gst_no'] = gst_no
            if jwt_token:
                params['jwt_token'] = jwt_token
            
            logger.info(
                f"🧠 Intent analysis: tool={tool_name}, confidence={confidence}, GST={gst_no}, JWT={'Yes' if jwt_token else 'No'}"
            )
            
            if tool_name == 'general_query':
                return await self.handle_general_query(message)
            elif tool_name == 'help':
                return await self.handle_help_request()
            elif tool_name in self.tools:
                return await self.execute_tool(tool_name, params)
            else:
                return await self.handle_unknown_request(message)
                
        except Exception as e:
            logger.error(f"❌ Error processing message: {str(e)}")
            return {
                'id': str(uuid.uuid4()),
                'content': f'❌ I encountered an error processing your request: {str(e)}',
                'sender': 'agent',
                'timestamp': datetime.now().isoformat(),
                'type': 'error'
            }
    
    def analyze_intent(self, message: str) -> Dict[str, Any]:
        """Analyze user message to determine intent and extract parameters."""
        message_lower = message.lower().strip()
        
        logger.info(f"🔍 Analyzing intent for: '{message_lower}'")
        
        # Gate-In Verification patterns (NEW - HIGHEST PRIORITY)
        if verify_gate_in_available:
            gate_in_patterns = [
                r'verify.*my.*gate.*pass.*?([A-Z0-9]+)?',
                r'check.*my.*gate.*pass.*?([A-Z0-9]+)?',
                r'gate.*in.*verify.*?([A-Z0-9]+)?',
                r'my.*gate.*pass.*number.*?([A-Z0-9]+)?',
            ]
            
            for pattern in gate_in_patterns:
                match = re.search(pattern, message, re.IGNORECASE)
                if (match or any(keyword in message_lower 
                               for keyword in ['verify my gate', 'check my gate', 'my gate pass'])):
                    gate_pass_number = match.group(1) if match else None
                    logger.info(f"🎯 Matched gate-in verification pattern: {gate_pass_number}")
                    return {
                        'tool': 'verify_gate_in_tool',
                        'confidence': 0.95 if gate_pass_number else 0.8,
                        'params': {'gate_pass_number': gate_pass_number or 'GP123456'}
                    }
        
        # Gate Pass Verification patterns
        if verify_gate_pass_available:
            gate_pass_patterns = [
                r'verify.*gate.*pass.*?([A-Z0-9]+)',
                r'check.*gate.*pass.*?([A-Z0-9]+)',
                r'gate.*pass.*?([A-Z0-9]+)',
            ]
            
            for pattern in gate_pass_patterns:
                match = re.search(pattern, message, re.IGNORECASE)
                if (match or any(keyword in message_lower 
                               for keyword in ['verify', 'check', 'gate pass'])):
                    if not any(my_keyword in message_lower 
                             for my_keyword in ['my gate', 'gate in']):
                        gate_pass_number = match.group(1) if match else None
                        logger.info(f"🎯 Matched gate pass verification pattern: {gate_pass_number}")
                        return {
                            'tool': 'verify_gate_pass_tool',
                            'confidence': 0.9 if gate_pass_number else 0.7,
                            'params': {'gate_pass_number': gate_pass_number or 'GP123456'}
                        }
        
        # All Gates patterns
        if (get_all_gates_available and 
            any(keyword in message_lower 
                for keyword in ['all gates', 'show gates', 'list gates', 'gates info', 'gates information', 'show me all gates'])):
            logger.info("🎯 Matched all gates pattern")
            return {
                'tool': 'get_all_gates_tool',
                'confidence': 0.9,
                'params': {}
            }
        
        # HSN Code Update patterns
        if update_hsn_available:
            hsn_patterns = [
                r'update.*hsn.*?(\d{8})',
                r'hsn.*code.*?(\d{8})',
            ]
            
            for pattern in hsn_patterns:
                match = re.search(pattern, message, re.IGNORECASE)
                if (match or any(keyword in message_lower 
                               for keyword in ['hsn', 'update code'])):
                    hsn_code = match.group(1) if match else None
                    logger.info(f"🎯 Matched HSN update pattern: {hsn_code}")
                    return {
                        'tool': 'update_hsn_code_tool',
                        'confidence': 0.9 if hsn_code else 0.7,
                        'params': {'hsn_code': hsn_code or '12345678'}
                    }
        
        # Help patterns
        if any(keyword in message_lower for keyword in ['help', 'commands', 'what can you do']):
            logger.info("🎯 Matched help pattern")
            return {
                'tool': 'help',
                'confidence': 0.9,
                'params': {}
            }
        
        # Default to general query
        logger.info("🎯 No specific pattern matched, using general query")
        return {
            'tool': 'general_query',
            'confidence': 0.5,
            'params': {'query': message}
        }
    
    async def execute_tool(
        self, 
        tool_name: str, 
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute the specified MCP tool with JWT token forwarding."""
        try:
            tool = self.tools.get(tool_name)
            if not tool:
                raise ValueError(f"Tool {tool_name} not found")
            
            jwt_token = params.get('jwt_token')
            gst_no = params.get('gst_no')
            
            logger.info(f"🛠️ Executing tool: {tool_name} with GST: {gst_no}, JWT: {'Present' if jwt_token else 'Missing'}")
            
            # Execute the tool
            result = await tool.execute(params)
            
            logger.info(f"✅ Tool execution result: status={result.get('status')}, data_length={len(str(result.get('data', '')))}")
            
            # Format the response
            if result.get('status') == 'success':
                content = self.format_tool_success_response(tool_name, result, params)
            else:
                content = self.format_tool_error_response(tool_name, result)
            
            response = {
                'id': str(uuid.uuid4()),
                'content': content,
                'sender': 'agent',
                'timestamp': datetime.now().isoformat(),
                'type': 'tool_response',
                'toolData': {
                    'tool_name': tool_name,
                    'toolName': tool_name,  # Add alias for frontend compatibility
                    'params': params,
                    'result': result,
                    # Add direct access properties for template compatibility
                    'status': result.get('status'),
                    'data': result.get('data'),
                    'message': result.get('message'),
                    'jwt_forwarded': bool(jwt_token),
                    'gst_number': gst_no
                }
            }
            
            logger.info(f"📤 Formatted response: type={response['type']}, JWT forwarded: {bool(jwt_token)}")
            return response
            
        except Exception as e:
            logger.error(f"❌ Tool execution failed: {str(e)}")
            return {
                'id': str(uuid.uuid4()),
                'content': f'❌ Failed to execute {tool_name}: {str(e)}',
                'sender': 'agent',
                'timestamp': datetime.now().isoformat(),
                'type': 'error'
            }
    
    def format_tool_success_response(
        self, 
        tool_name: str, 
        result: Dict[str, Any], 
        params: Dict[str, Any]
    ) -> str:
        """Format detailed success messages with data"""
        
        if tool_name in ['verify_gate_pass_tool', 'verify_gate_in_tool']:
            return self.format_gate_pass_verification_response(result, params)
        
        return "Operation completed successfully"
    
    def format_gate_pass_verification_response(self, result: Dict[str, Any], params: Dict[str, Any]) -> str:
        """Format gate pass verification response with detailed information"""
        try:
            # Get the gate pass data
            data = result.get('data', {})
            if isinstance(data, dict) and 'data' in data:
                gate_pass = data['data']
            else:
                gate_pass = data
            
            # Build detailed response
            gate_pass_number = gate_pass.get('gatePassNumber', params.get('gate_pass_number', 'Unknown'))
            formatted = f"✅ **Gate Pass Verification: {gate_pass_number}**\n\n"
            
            # Basic Information
            formatted += f"📋 **Basic Information:**\n"
            formatted += f"• **Status:** {gate_pass.get('status', 'N/A')}\n"
            formatted += f"• **Type:** {gate_pass.get('momentType', 'N/A')}\n"
            
            if gate_pass.get('scheduleDatetime'):
                try:
                    from datetime import datetime
                    schedule_date = datetime.fromisoformat(gate_pass['scheduleDatetime'].replace('Z', '+00:00'))
                    formatted += f"• **Scheduled:** {schedule_date.strftime('%Y-%m-%d %H:%M')}\n"
                except:
                    formatted += f"• **Scheduled:** {gate_pass['scheduleDatetime']}\n"
            
            # Vehicle Details
            if gate_pass.get('truckSpecifications'):
                truck = gate_pass['truckSpecifications']
                formatted += f"\n🚛 **Vehicle Details:**\n"
                formatted += f"• **Truck Number:** {truck.get('truckNumber', 'N/A')}\n"
                
                if truck.get('vehicleType'):
                    formatted += f"• **Vehicle Type:** {truck['vehicleType']}\n"
                if truck.get('cargoType'):
                    formatted += f"• **Cargo Type:** {truck['cargoType']}\n"
                if truck.get('fleetType'):
                    formatted += f"• **Fleet Type:** {truck['fleetType']}\n"
                if truck.get('insuranceValidTill'):
                    formatted += f"• **Insurance Valid Till:** {truck['insuranceValidTill']}\n"
            
            # Driver Details
            if gate_pass.get('driverDetails'):
                driver = gate_pass['driverDetails']
                formatted += f"\n👨‍✈️ **Driver Details:**\n"
                formatted += f"• **Name:** {driver.get('name', 'N/A')}\n"
                formatted += f"• **Mobile:** {driver.get('mobileNumber', 'N/A')}\n"
                formatted += f"• **License:** {driver.get('license', 'N/A')}\n"
                
                if driver.get('aadhaarNumber'):
                    masked = f"****{str(driver['aadhaarNumber'])[-4:]}"
                    formatted += f"• **Aadhaar:** {masked}\n"
                
                verified_status = "✅ Verified" if driver.get('verified') else "❌ Not Verified"
                formatted += f"• **Verification Status:** {verified_status}\n"
            
            # Additional message from result
            if result.get('message') and result['message'] != gate_pass_number:
                formatted += f"\n💡 **Note:** {result['message']}\n"
            
            return formatted
            
        except Exception as e:
            logger.error(f"❌ Error formatting gate pass response: {str(e)}")
            return f"Gate pass {params.get('gate_pass_number', '')} verified successfully (formatting error)"
    
    def format_tool_error_response(
        self, 
        tool_name: str, 
        result: Dict[str, Any]
    ) -> str:
        """Format error response for display."""
        return (
            f"❌ **Operation Failed**\n\n"
            f"Tool: {tool_name}\n"
            f"Error: {result.get('message', 'Unknown error occurred')}"
        )
    
    async def handle_general_query(self, message: str) -> Dict[str, Any]:
        """Handle general queries about GMS."""
        available_tools = []
        
        if 'verify_gate_pass_tool' in self.tools:
            available_tools.append("• 🔍 **Verify Gate Pass** - Check gate pass validity")
        
        if 'verify_gate_in_tool' in self.tools:
            available_tools.append("• 🎫 **Verify My Gate Pass** - Check your gate-in details")
        
        if 'get_all_gates_tool' in self.tools:
            available_tools.append("• 🚪 **View All Gates** - Get gates information")
        
        if 'update_hsn_code_tool' in self.tools:
            available_tools.append("• ✏️ **Update HSN Codes** - Modify HSN code data")
        
        tools_text = (
            "\n".join(available_tools) 
            if available_tools 
            else "No tools currently available"
        )
        
        content = (
            f"🤖 I understand you're asking: *{message}*\n\n"
            f"I'm specialized in helping with:\n"
            f"{tools_text}\n\n"
            f"Could you please specify which operation you'd like to perform?"
        )
        
        return {
            'id': str(uuid.uuid4()),
            'content': content,
            'sender': 'agent',
            'timestamp': datetime.now().isoformat(),
            'type': 'text'
        }
    
    async def handle_help_request(self) -> Dict[str, Any]:
        """Handle help requests."""
        help_sections = ["🆘 **GMS Chat Agent Help**\n\n**Available Commands:**\n"]
        
        if 'verify_gate_pass_tool' in self.tools:
            help_sections.append(
                "🔍 **Gate Pass Verification:**\n"
                "• \"verify gate pass GP123456\"\n"
                "• \"check gate pass ABC123\"\n"
            )
            
        if 'verify_gate_in_tool' in self.tools:
            help_sections.append(
                "🎫 **Gate-In Verification:**\n"
                "• \"verify my gate pass GP123456\"\n"
                "• \"check my gate pass\"\n"
            )
            
        if 'get_all_gates_tool' in self.tools:
            help_sections.append(
                "🚪 **Gates Information:**\n"
                "• \"show all gates\"\n"
                "• \"list gates\"\n"
                "• \"show me all gates information\"\n"
            )
            
        if 'update_hsn_code_tool' in self.tools:
            help_sections.append(
                "✏️ **HSN Code Updates:**\n"
                "• \"update hsn code 12345678\"\n"
            )
        
        help_sections.append(
            "💡 **Tips:**\n"
            "• Be specific with gate pass numbers\n"
            "• Type commands clearly\n"
            "• Use help for more information"
        )
        
        content = "\n".join(help_sections)
        
        return {
            'id': str(uuid.uuid4()),
            'content': content,
            'sender': 'agent',
            'timestamp': datetime.now().isoformat(),
            'type': 'text'
        }
    
    async def handle_unknown_request(self, message: str) -> Dict[str, Any]:
        """Handle unknown requests."""
        content = (
            f"🤔 I'm not sure how to help with: *{message}*\n\n"
            f"Try typing \"help\" for available commands."
        )
        
        return {
            'id': str(uuid.uuid4()),
            'content': content,
            'sender': 'agent',
            'timestamp': datetime.now().isoformat(),
            'type': 'text'
        }