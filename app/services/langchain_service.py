import re
from typing import Dict, Any, List, Tuple
import logging

logger = logging.getLogger(__name__)

class LangChainService:
    def __init__(self):
        self.tools_mapping = {
            'verify_gate_pass_tool': ['verify', 'gate pass', 'check gate', 'validate'],
            'get_all_gates_tool': ['all gates', 'list gates', 'show gates', 'gates info'],
            'update_hsn_code_tool': ['update hsn', 'hsn code', 'modify hsn', 'change hsn']
        }
    
    def analyze_intent(self, message: str) -> Tuple[str, Dict[str, Any]]:
        """Simple intent recognition without OpenAI"""
        message_lower = message.lower()
        
        # Extract gate pass number pattern
        gate_pass_match = re.search(r'(?:gate\s*pass|gp)\s*(?:number|no|#)?\s*:?\s*([a-zA-Z0-9]+)', message_lower)
        
        # Extract GST number pattern
        gst_match = re.search(r'(?:gst|gstin)\s*(?:number|no)?\s*:?\s*([0-9]{2}[a-zA-Z0-9]{13})', message_lower)
        
        # Extract HSN code pattern
        hsn_match = re.search(r'(?:hsn|hsn\s*code)\s*:?\s*([0-9]{4,8})', message_lower)
        
        # Determine tool based on keywords
        for tool_name, keywords in self.tools_mapping.items():
            if any(keyword in message_lower for keyword in keywords):
                
                if tool_name == 'verify_gate_pass_tool':
                    return tool_name, {
                        'gate_pass_number': gate_pass_match.group(1) if gate_pass_match else None,
                        'gst_no': gst_match.group(1) if gst_match else '29ABCDE1234F2Z5'  # Default GST
                    }
                
                elif tool_name == 'get_all_gates_tool':
                    return tool_name, {
                        'gst_no': gst_match.group(1) if gst_match else '29ABCDE1234F2Z5'
                    }
                
                elif tool_name == 'update_hsn_code_tool':
                    return tool_name, {
                        'gst_no': gst_match.group(1) if gst_match else '29ABCDE1234F2Z5',
                        'hsn_code': hsn_match.group(1) if hsn_match else None
                    }
        
        # If no tool matched, return general query
        return 'general_query', {'query': message}
    
    def format_response(self, tool_response: Dict[str, Any], tool_name: str) -> str:
        """Format tool response into human-readable text"""
        if tool_response['status'] == 'error':
            return f"❌ {tool_response['message']}"
        
        if tool_name == 'verify_gate_pass_tool':
            data = tool_response['data']
            if data:
                return f"✅ Gate Pass Verified!\n\n" \
                       f"📋 Details:\n" \
                       f"• Vehicle: {data.get('vehicleDetails', {}).get('vehicleNumber', 'N/A')}\n" \
                       f"• Driver: {data.get('driverDetails', {}).get('driverName', 'N/A')}\n" \
                       f"• Status: {data.get('status', 'N/A')}"
            else:
                return "❌ Gate pass not found or invalid"
        
        elif tool_name == 'get_all_gates_tool':
            data = tool_response['data']
            if isinstance(data, list) and len(data) > 0:
                gates_info = "\n".join([f"• Gate {i+1}: {gate.get('gateName', 'Unknown')}" for i, gate in enumerate(data[:5])])
                return f"✅ Found {len(data)} gates:\n\n{gates_info}"
            else:
                return "ℹ️ No gates found"
        
        elif tool_name == 'update_hsn_code_tool':
            return f"✅ HSN code updated successfully!\n\n{tool_response['message']}"
        
        return tool_response['message']