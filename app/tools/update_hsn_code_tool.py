from typing import Dict, Any
from app.tools.base_tool import BaseTool
from app.services.gms_api_service import GMSApiService

class UpdateHsnCodeTool(BaseTool):
    def __init__(self):
        super().__init__(
            name="update_hsn_code_tool",
            description="Update manufacturer HSN code"
        )
    
    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        gst_no = params.get('gst_no')
        hsn_code = params.get('hsn_code')
        
        if not gst_no:
            return {
                "status": "error",
                "data": None,
                "message": "GST number is required"
            }
        
        if not hsn_code:
            return {
                "status": "error", 
                "data": None,
                "message": "HSN code is required. Please provide the HSN code to update."
            }
        
        hsn_data = {
            "hsnCode": hsn_code,
            "updatedBy": "chat_agent"
        }
        
        async with GMSApiService() as gms_api:
            result = await gms_api.update_manufacturer_hsn_code(gst_no, hsn_data)
            return result