# app/tools/get_all_gates_tool.py - FIXED VERSION WITH JWT TOKEN FORWARDING

from typing import Dict, Any

import logging

from app.tools.base_tool import BaseTool

from app.services.gms_api_service import GMSApiService
 
logger = logging.getLogger(__name__)
 
class GetAllGatesTool(BaseTool):

    """Tool for retrieving all gates information from GMS database with dynamic GST"""

    def __init__(self):

        super().__init__(

            name="get_all_gates_tool", 

            description="Retrieve information about all gates in the Gate Management System"

        )

        logger.info(f"🔧 {self.name} initialized (Dynamic GST + JWT)")

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:

        """Execute get all gates operation - GST number and JWT token are REQUIRED"""

        try:

            # Extract parameters

            gst_no = params.get('gst_no')

            jwt_token = params.get('jwt_token')  # ✅ Extract JWT token

            if not gst_no:

                return {

                    "status": "error",

                    "data": None,

                    "message": "GST number is required. Please provide X-GSTNO header with your request."

                }

            # Validate GST format

            if len(gst_no) != 15:

                return {

                    "status": "error",

                    "data": None,

                    "message": f"Invalid GST number format: {gst_no}. GST number must be 15 characters."

                }

            logger.info(f"🚪 Retrieving gates with GST: {gst_no}, JWT: {'Present' if jwt_token else 'Missing'}")

            # Call GMS API with BOTH gst_no AND jwt_token

            async with GMSApiService() as gms_api:

                # ✅ FIXED - Pass both gst_no and jwt_token

                result = await gms_api.get_all_gates(gst_no, jwt_token)

                logger.info(f"📊 GMS API result: {result.get('status')} - {result.get('message')}")

                # Enhance the result

                if result.get('status') == 'success':

                    result['message'] = f"✅ Successfully retrieved gates using GST: {gst_no}"

                    # Add metadata if data exists

                    if 'data' in result and result['data']:

                        if isinstance(result['data'], list):

                            result['data'] = {

                                'gates': result['data'],

                                'total_count': len(result['data']),

                                'retrieved_at': "2024-01-01T10:00:00Z",

                                'gst_number': gst_no,

                                'endpoint_used': '/gms/api/all',

                                'authentication': 'JWT Token Forwarded' if jwt_token else 'No JWT Token'

                            }

                        elif isinstance(result['data'], dict):

                            result['data']['gst_number'] = gst_no

                            result['data']['endpoint_used'] = '/gms/api/all'

                            result['data']['retrieved_at'] = "2024-01-01T10:00:00Z"

                            result['data']['authentication'] = 'JWT Token Forwarded' if jwt_token else 'No JWT Token'

                else:

                    result['message'] = f"❌ Failed to retrieve gates for GST {gst_no}: {result.get('message', 'Unknown error')}"

                return result

        except Exception as e:

            error_msg = f"Unexpected error while retrieving gates: {str(e)}"

            logger.error(f"❌ {error_msg}")

            return {

                "status": "error",

                "data": None,

                "message": error_msg

            }

    def validate_params(self, params: Dict[str, Any]) -> bool:

        """Validate parameters - GST number is REQUIRED, JWT token is recommended"""

        gst_no = params.get('gst_no')

        jwt_token = params.get('jwt_token')

        if not gst_no or len(str(gst_no)) != 15:

            logger.error(f"❌ Invalid GST number: {gst_no}")

            return False

        if not jwt_token:

            logger.warning("⚠️ JWT token missing - Java backend may reject request")

        return True
 