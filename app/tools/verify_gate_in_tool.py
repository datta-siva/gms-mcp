# mcp-orchestration/app/tools/verify_gate_in_tool.py - FIXED WITH JWT TOKEN FORWARDING

from typing import Dict, Any

import logging

from app.tools.base_tool import BaseTool

from app.services.gms_api_service import GMSApiService
 
logger = logging.getLogger(__name__)
 
class VerifyGateInTool(BaseTool):

    """Tool for verifying gate-in vehicle details using the new GMS API endpoint"""

    def __init__(self):

        super().__init__(

            name="verify_gate_in_tool",

            description="Verify gate-in vehicle details using gate pass number from GMS backend"

        )

        logger.info(f"🔧 {self.name} initialized with JWT token support")

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:

        """Execute gate-in verification with JWT token forwarding"""

        try:

            # Extract parameters

            gate_pass_number = params.get('gate_pass_number')

            gst_no = params.get('gst_no')  # ✅ Remove hardcoded default - use dynamic GST

            jwt_token = params.get('jwt_token')  # ✅ Extract JWT token

            # Validate required parameters

            if not gate_pass_number:

                return {

                    "status": "error",

                    "data": None,

                    "message": "Gate pass number is required for verification"

                }

            if not gst_no:

                return {

                    "status": "error",

                    "data": None,

                    "message": "GST number is required. Please provide X-GSTNO header."

                }

            logger.info(f"🔍 Verifying gate-in details for: {gate_pass_number} with GST: {gst_no}, JWT: {'Present' if jwt_token else 'Missing'}")

            # Call GMS API with JWT token forwarding

            async with GMSApiService() as gms_api:

                # ✅ FIXED - Pass gate_pass_number, gst_no, AND jwt_token

                result = await gms_api.verify_gate_in_details(gate_pass_number, gst_no, jwt_token)

                logger.info(f"📊 Gate-in verification result: {result.get('status')} - {result.get('message')}")

                # Enhance the result message

                if result.get('status') == 'success':

                    result['message'] = f"✅ Gate-in details verified successfully for {gate_pass_number}"

                else:

                    # Handle authentication errors specifically

                    if "authorization token" in result.get('message', '').lower():

                        result['message'] = f"❌ Authentication failed for gate-in verification: {result.get('message', 'Invalid or expired JWT token')}"

                    else:

                        result['message'] = f"❌ Failed to verify gate-in details for {gate_pass_number}: {result.get('message', 'Unknown error')}"

                return result

        except Exception as e:

            error_msg = f"Unexpected error during gate-in verification: {str(e)}"

            logger.error(f"❌ {error_msg}")

            return {

                "status": "error",

                "data": None,

                "message": error_msg

            }

    def validate_params(self, params: Dict[str, Any]) -> bool:

        """Validate that required parameters are provided"""

        gate_pass_number = params.get('gate_pass_number')

        gst_no = params.get('gst_no')

        jwt_token = params.get('jwt_token')

        if not gate_pass_number:

            logger.error("❌ Gate pass number is required")

            return False

        if not gst_no:

            logger.error("❌ GST number is required")

            return False

        if not jwt_token:

            logger.warning("⚠️ JWT token missing - Java backend may reject request")

        return True
 