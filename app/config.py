# mcp-orchestration/app/config.py - UPDATED CONFIGURATION WITH NEW TOOL
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # OpenAI API Key (optional, for future AI features)
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    
    # Java GMS Backend API Configuration
    GMS_API_BASE_URL = os.getenv("GMS_API_BASE_URL", "http://k8s-gmsingressgroup-902a402dc4-1702122789.ap-south-1.elb.amazonaws.com")
    
    # MCP Server Configuration
    HOST = os.getenv("HOST", "0.0.0.0")
    PORT = int(os.getenv("PORT", 8001))
    DEBUG = os.getenv("DEBUG", "True").lower() == "true"
    
    # Database Configuration (if needed for future features)
    DATABASE_URL = os.getenv("DATABASE_URL", "postgres:kAhlCnTp3JClWQviJWGTJEvy1yV1Z0Zi@gsc-lms-uat.cvmu4y2suf5s.ap-south-1.rds.amazonaws.com:5432/gsc_uat")
    
    # Security Configuration
    SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here-change-in-production")
    
    # Logging Configuration
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    
    # 🆕 UPDATED: MCP Tool Configuration - Added new tool
    TOOLS = [
        "verify_gate_pass_tool",
        "get_all_gates_tool", 
        "update_hsn_code_tool",
        "fetch_gate_in_details_tool"  # 🆕 NEW TOOL ADDED
    ]
    
    # Request Timeout Configuration
    REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", 30))
    
    # Rate Limiting Configuration
    RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", 60))
    
    # 🆕 NEW: Tool-specific configuration
    TOOL_CONFIGS = {
        "verify_gate_pass_tool": {
            "endpoint": "/gms/api/gatePass/verify",
            "method": "GET",
            "requires_gst_header": True,
            "default_gst": "29ABCDE1234F2Z5"
        },
        "get_all_gates_tool": {
            "endpoint": "/gms/api/gates/all", 
            "method": "GET",
            "requires_gst_header": True,
            "default_gst": "29ABCDE1234F2Z5"
        },
        "update_hsn_code_tool": {
            "endpoint": "/gms/api/hsn/update",
            "method": "POST", 
            "requires_gst_header": True,
            "default_gst": "29ABCDE1234F2Z5"
        },
        "fetch_gate_in_details_tool": {  # 🆕 NEW TOOL CONFIG
            "endpoint": "/gms/api/gateIn/fetch-gateIn-details",
            "method": "GET",
            "requires_gst_header": True,
            "default_gst": "29ABCDE1234F2Z5",
            "description": "Fetches vehicle details for gate-in process",
            "parameters": {
                "gate_pass_number": {
                    "type": "string",
                    "required": True,
                    "description": "Gate Pass Number to fetch vehicle details",
                    "example": "91553404"
                },
                "gst_no": {
                    "type": "string", 
                    "required": True,
                    "description": "Manufacturer GST number",
                    "header": "manufacturerGstNo"
                }
            }
        }
    }
    
    # 🆕 NEW: Natural language patterns for intent recognition
    INTENT_PATTERNS = {
        "fetch_gate_in_details_tool": [
            r"(?:my\s+)?gate\s*pass\s*(?:number|no|#)?\s*=?\s*([A-Z0-9]{6,})",
            r"fetch.*gate.*in.*details.*?([A-Z0-9]{6,})",
            r"get.*gate.*in.*info.*?([A-Z0-9]{6,})", 
            r"gate.*in.*details.*?([A-Z0-9]{6,})",
            r"vehicle.*details.*gate.*pass.*?([A-Z0-9]{6,})",
            r"show.*gate.*in.*([A-Z0-9]{6,})"
        ],
        "verify_gate_pass_tool": [
            r"verify.*gate.*pass.*?([A-Z0-9]+)",
            r"check.*gate.*pass.*?([A-Z0-9]+)", 
            r"validate.*gate.*pass.*?([A-Z0-9]+)",
            r"gate.*pass.*verification.*?([A-Z0-9]+)"
        ],
        "get_all_gates_tool": [
            "all gates", "show gates", "list gates", 
            "gates info", "get gates"
        ],
        "update_hsn_code_tool": [
            r"update.*hsn.*?(\d{8})",
            r"hsn.*code.*?(\d{8})",
            r"update.*code.*?(\d{8})"
        ]
    }
    
    # 🆕 NEW: Help messages for each tool
    TOOL_HELP = {
        "fetch_gate_in_details_tool": {
            "description": "Fetch detailed vehicle information for gate-in process",
            "examples": [
                "my gate pass number = 91553404",
                "get gate in details for GP123456", 
                "fetch vehicle details for gate pass 91553404",
                "show gate in info for 91553404"
            ],
            "parameters": "Requires a gate pass number (6+ characters)"
        },
        "verify_gate_pass_tool": {
            "description": "Verify gate pass validity and status",
            "examples": [
                "verify gate pass GP123456",
                "check gate pass ABC789",
                "validate gate pass XYZ999"
            ],
            "parameters": "Requires a gate pass number"
        },
        "get_all_gates_tool": {
            "description": "Get information about all available gates",
            "examples": [
                "show all gates",
                "list gates", 
                "get gates info"
            ],
            "parameters": "No parameters required"
        },
        "update_hsn_code_tool": {
            "description": "Update HSN codes in the system",
            "examples": [
                "update HSN code 12345678",
                "modify HSN 87654321"
            ],
            "parameters": "Requires an 8-digit HSN code"
        }
    }

# Optional dependencies for future features
# langchain==0.0.335
# langchain-openai==0.0.2
# psycopg2-binary==2.9.9  # For PostgreSQL connection
# redis==5.0.1  # For caching and rate limiting

# Development dependencies