# mcp-orchestration/app/tools/fetch_gate_in_details_tool.py
from typing import Dict, Any
import logging
from app.tools.base_tool import BaseTool
from app.services.gms_api_service import GMSApiService

logger = logging.getLogger(__name__)

class FetchGateInDetailsTool(BaseTool):
    """Tool for fetching gate-in vehicle details through Java GMS API"""
    
    def __init__(self):
        super().__init__(
            name="fetch_gate_in_details_tool", 
            description="Fetch detailed vehicle information for gate-in process using gate pass number"
        )
        logger.info(f"🔧 {self.name} initialized")
    
    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute gate-in details fetching"""
        try:
            # Extract parameters
            gate_pass_number = params.get('gate_pass_number', '').strip()
            gst_no = params.get('gst_no', '29ABCDE1234F2Z5')  # Default GST number
            
            logger.info(f"🚛 Fetching gate-in details for gate pass: {gate_pass_number}")
            
            # Validate parameters
            if not gate_pass_number:
                return {
                    "status": "error",
                    "data": None,
                    "message": "Gate pass number is required. Please provide a valid gate pass number to fetch gate-in details."
                }
            
            # Validate gate pass format
            if len(gate_pass_number) < 3:
                return {
                    "status": "error",
                    "data": None,
                    "message": f"Invalid gate pass format: {gate_pass_number}. Gate pass should be at least 3 characters."
                }
            
            # Call GMS API for gate-in details
            async with GMSApiService() as gms_api:
                result = await gms_api.fetch_gate_in_details(gate_pass_number, gst_no)
                
                # Log the result for debugging
                logger.info(f"📊 GMS API gate-in result: {result.get('status')} - {result.get('message')}")
                
                # Enhance the result with additional context
                if result.get('status') == 'success':
                    result['message'] = f"✅ Gate-in details for gate pass {gate_pass_number} fetched successfully"
                    
                    # Add metadata
                    if 'data' in result and result['data']:
                        result['data']['gate_pass_number'] = gate_pass_number
                        result['data']['gst_number'] = gst_no
                        result['data']['fetch_timestamp'] = "2024-01-01T10:00:00Z"
                        
                        # Format the response for better readability
                        vehicle_data = result['data']
                        formatted_message = f"""
🚛 **Gate-In Vehicle Details for Gate Pass: {gate_pass_number}**

📋 **Vehicle Information:**
- Vehicle Number: {vehicle_data.get('vehicleNumber', 'N/A')}
- Driver Name: {vehicle_data.get('driverName', 'N/A')}
- Driver Phone: {vehicle_data.get('driverPhone', 'N/A')}
- Company: {vehicle_data.get('companyName', 'N/A')}

🚪 **Gate Information:**
- Gate Pass Status: {vehicle_data.get('status', 'N/A')}
- Entry Gate: {vehicle_data.get('entryGate', 'N/A')}
- Entry Time: {vehicle_data.get('entryTime', 'N/A')}

📝 **Additional Details:**
- Purpose: {vehicle_data.get('purpose', 'N/A')}
- Material Type: {vehicle_data.get('materialType', 'N/A')}
- Weight: {vehicle_data.get('weight', 'N/A')} kg

✅ Details fetched successfully at {result['data']['fetch_timestamp']}
                        """
                        result['formatted_message'] = formatted_message
                else:
                    result['message'] = f"❌ Failed to fetch gate-in details for gate pass {gate_pass_number}: {result.get('message', 'Unknown error')}"
                
                return result
                
        except Exception as e:
            error_msg = f"Unexpected error during gate-in details fetching: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return {
                "status": "error",
                "data": None,
                "message": error_msg
            }
    
    def validate_params(self, params: Dict[str, Any]) -> bool:
        """Validate required parameters"""
        gate_pass_number = params.get('gate_pass_number', '').strip()
        return bool(gate_pass_number)