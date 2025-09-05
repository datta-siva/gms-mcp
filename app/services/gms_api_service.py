# mcp-orchestration/app/services/gms_api_service.py - WITH JWT TOKEN FORWARDING
import aiohttp
import asyncio
import json
import logging
from typing import Dict, Any, Optional
from app.config import Config

logger = logging.getLogger(__name__)

class GMSApiService:
    """Service for communicating with Java GMS Backend API with JWT token forwarding"""
    
    def __init__(self):
        self.base_url = Config.GMS_API_BASE_URL
        self.session: Optional[aiohttp.ClientSession] = None
        self.timeout = aiohttp.ClientTimeout(total=30)
        self.headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'GMS-Chat-Agent/1.0'
        }
        logger.info(f"🔧 GMSApiService initialized with base URL: {self.base_url} (JWT Forwarding)")
    
    async def __aenter__(self):
        """Async context manager entry"""
        if not self.session:
            self.session = aiohttp.ClientSession(timeout=self.timeout)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.session:
            await self.session.close()
            self.session = None
    
    def _build_headers(self, gst_no: str, jwt_token: Optional[str] = None) -> Dict[str, str]:
        """Build headers with GST number and optional JWT token"""
        headers = {**self.headers, "X-GSTNO": gst_no}
        
        if jwt_token:
            # Add Authorization header with Bearer token
            if jwt_token.startswith('Bearer '):
                headers['Authorization'] = jwt_token
            else:
                headers['Authorization'] = f'Bearer {jwt_token}'
            logger.info(f"🔐 Added Authorization header: Bearer {jwt_token[:20]}...")
        else:
            logger.warning("⚠️ No JWT token provided - Java backend may reject request")
        
        return headers
    
    async def test_connection(self) -> Dict[str, Any]:
        """Test connection to GMS backend"""
        try:
            url = f"{self.base_url}/health"
            logger.info(f"🏥 Testing GMS backend connection: {url}")
            
            if not self.session:
                self.session = aiohttp.ClientSession(timeout=self.timeout)
            
            async with self.session.get(url, headers=self.headers) as response:
                if response.status == 200:
                    data = await response.json()
                    return {
                        "status": "success",
                        "message": "Connection to GMS backend successful",
                        "backend_status": data
                    }
                else:
                    return {
                        "status": "warning",
                        "message": f"GMS backend responded with status {response.status}",
                        "response_status": response.status
                    }
                    
        except aiohttp.ClientConnectorError:
            return {
                "status": "error",
                "message": f"Cannot connect to GMS backend at {self.base_url}",
                "suggestion": "Ensure your Java GMS backend is running on port 8081"
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Connection test failed: {str(e)}"
            }
    
    async def verify_gate_pass(self, gate_pass_number: str, gst_no: str, jwt_token: Optional[str] = None) -> Dict[str, Any]:
        """Call Java GMS API to verify gate pass - with JWT token forwarding"""
        try:
            # Validate required parameters
            if not gate_pass_number:
                return {
                    "status": "error",
                    "data": None,
                    "message": "Gate pass number is required"
                }
            
            if not gst_no:
                return {
                    "status": "error",
                    "data": None,
                    "message": "GST number is required. Please provide X-GSTNO header."
                }
            
            url = f"{self.base_url}/gms/api/vehicle/details/{gate_pass_number}"
            headers = self._build_headers(gst_no, jwt_token)
            
            logger.info(f"🔍 Calling GMS API: {url} with GST: {gst_no} and JWT: {'Yes' if jwt_token else 'No'}")
            
            if not self.session:
                self.session = aiohttp.ClientSession(timeout=self.timeout)
            
            async with self.session.get(url, headers=headers) as response:
                response_text = await response.text()
                logger.info(f"📊 GMS API Response Status: {response.status}")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        logger.info(f"✅ Gate pass verification successful: {gate_pass_number}")
                        return {
                            "status": "success",
                            "data": data,
                            "message": f"Gate pass {gate_pass_number} verified successfully",
                            "gst_used": gst_no
                        }
                    except json.JSONDecodeError:
                        return {
                            "status": "success",
                            "data": {"raw_response": response_text},
                            "message": f"Gate pass {gate_pass_number} verified",
                            "gst_used": gst_no
                        }
                        
                elif response.status == 400:
                    # Handle authentication errors specifically
                    try:
                        error_data = json.loads(response_text)
                        if "authorization token" in error_data.get("message", "").lower():
                            return {
                                "status": "error",
                                "data": None,
                                "message": f"❌ Authentication failed for GST {gst_no}: {error_data.get('message', 'Invalid or expired token')}"
                            }
                    except json.JSONDecodeError:
                        pass
                    
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"❌ Failed to verify gate pass for GST {gst_no}: {response_text}"
                    }
                elif response.status == 404:
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"Gate pass {gate_pass_number} not found"
                    }
                else:
                    return {
                        "status": "error", 
                        "data": None,
                        "message": f"Failed to verify gate pass: HTTP {response.status} - {response_text}"
                    }
                    
        except aiohttp.ClientConnectorError:
            logger.error(f"❌ Cannot connect to GMS backend: {self.base_url}")
            return {
                "status": "error",
                "data": None,
                "message": "Cannot connect to GMS backend. Please ensure the Java service is running."
            }
        except asyncio.TimeoutError:
            logger.error(f"⏰ Timeout calling GMS API")
            return {
                "status": "error",
                "data": None,
                "message": "Request timed out. GMS backend may be slow or unresponsive."
            }
        except Exception as e:
            logger.error(f"❌ Error in verify_gate_pass: {str(e)}")
            return {
                "status": "error",
                "data": None, 
                "message": f"Failed to verify gate pass: {str(e)}"
            }
    
    async def get_all_gates(self, gst_no: str, jwt_token: Optional[str] = None) -> Dict[str, Any]:
        """Get all gates information from Java GMS API - with JWT token forwarding"""
        try:
            # Validate required parameters
            if not gst_no:
                return {
                    "status": "error",
                    "data": None,
                    "message": "GST number is required. Please provide X-GSTNO header."
                }
            
            url = f"{self.base_url}/gms/api/all"
            headers = self._build_headers(gst_no, jwt_token)
            
            logger.info(f"🚪 Calling GMS API: {url} with GST: {gst_no} and JWT: {'Yes' if jwt_token else 'No'}")
            
            if not self.session:
                self.session = aiohttp.ClientSession(timeout=self.timeout)
            
            async with self.session.get(url, headers=headers) as response:
                response_text = await response.text()
                logger.info(f"📊 GMS API Response Status: {response.status}")
                logger.info(f"📊 GMS API Response: {response_text[:200]}...")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        logger.info(f"✅ Retrieved gates information successfully")
                        return {
                            "status": "success",
                            "data": data,
                            "message": "Successfully retrieved all gates information from GMS backend",
                            "source": "real_backend",
                            "endpoint": url,
                            "gst_used": gst_no
                        }
                    except json.JSONDecodeError:
                        return {
                            "status": "success",
                            "data": {"raw_response": response_text},
                            "message": "Gates information retrieved from GMS backend",
                            "source": "real_backend",
                            "gst_used": gst_no
                        }
                elif response.status == 400:
                    # Handle authentication errors specifically
                    try:
                        error_data = json.loads(response_text)
                        if "authorization token" in error_data.get("message", "").lower():
                            return {
                                "status": "error",
                                "data": None,
                                "message": f"❌ Failed to retrieve gates information for GST {gst_no}: {error_data.get('message', 'Authentication failed')}"
                            }
                    except json.JSONDecodeError:
                        pass
                    
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"❌ Failed to retrieve gates information for GST {gst_no}: {response_text}"
                    }
                else:
                    logger.error(f"❌ GMS API Error: {response.status} - {response_text}")
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"Failed to retrieve gates from GMS backend: HTTP {response.status} - {response_text}"
                    }
                    
        except aiohttp.ClientConnectorError:
            logger.error(f"❌ Cannot connect to GMS backend: {self.base_url}")
            return {
                "status": "error",
                "data": None,
                "message": f"Cannot connect to GMS backend at {self.base_url}. Please ensure the Java service is running on port 8081."
            }
        except asyncio.TimeoutError:
            logger.error(f"⏰ Timeout calling GMS API")
            return {
                "status": "error",
                "data": None,
                "message": "Request timed out. GMS backend may be slow or unresponsive."
            }
        except Exception as e:
            logger.error(f"❌ Error in get_all_gates: {str(e)}")
            return {
                "status": "error",
                "data": None,
                "message": f"Failed to retrieve gates: {str(e)}"
            }
    
    async def update_hsn_code(self, hsn_data: Dict[str, Any], gst_no: str, jwt_token: Optional[str] = None) -> Dict[str, Any]:
        """Update HSN code information - with JWT token forwarding"""
        try:
            # Validate required parameters
            if not gst_no:
                return {
                    "status": "error",
                    "data": None,
                    "message": "GST number is required. Please provide X-GSTNO header."
                }
            
            if not hsn_data:
                return {
                    "status": "error",
                    "data": None,
                    "message": "HSN data is required"
                }
            
            url = f"{self.base_url}/gms/api/manufacturer/hsn"
            headers = self._build_headers(gst_no, jwt_token)
            
            logger.info(f"✏️ Calling GMS API: {url} with GST: {gst_no} and JWT: {'Yes' if jwt_token else 'No'}")
            
            if not self.session:
                self.session = aiohttp.ClientSession(timeout=self.timeout)
            
            async with self.session.put(url, headers=headers, json=hsn_data) as response:
                response_text = await response.text()
                logger.info(f"📊 GMS API Response Status: {response.status}")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        return {
                            "status": "success",
                            "data": data,
                            "message": "HSN code updated successfully",
                            "gst_used": gst_no
                        }
                    except json.JSONDecodeError:
                        return {
                            "status": "success", 
                            "data": {"raw_response": response_text},
                            "message": "HSN code update completed",
                            "gst_used": gst_no
                        }
                elif response.status == 400:
                    # Handle authentication errors specifically
                    try:
                        error_data = json.loads(response_text)
                        if "authorization token" in error_data.get("message", "").lower():
                            return {
                                "status": "error",
                                "data": None,
                                "message": f"❌ Authentication failed for HSN update with GST {gst_no}: {error_data.get('message', 'Invalid or expired token')}"
                            }
                    except json.JSONDecodeError:
                        pass
                    
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"❌ Failed to update HSN code for GST {gst_no}: {response_text}"
                    }
                else:
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"Failed to update HSN code: HTTP {response.status} - {response_text}"
                    }
                    
        except aiohttp.ClientConnectorError:
            logger.error(f"❌ Cannot connect to GMS backend: {self.base_url}")
            return {
                "status": "error",
                "data": None,
                "message": "Cannot connect to GMS backend. Please ensure the Java service is running."
            }
        except Exception as e:
            logger.error(f"❌ Error in update_hsn_code: {str(e)}")
            return {
                "status": "error",
                "data": None,
                "message": f"Failed to update HSN code: {str(e)}"
            }
            
    async def verify_gate_in_details(self, gate_pass_number: str, gst_no: str, jwt_token: Optional[str] = None) -> Dict[str, Any]:
        """Call Java GMS API to verify gate-in vehicle details - with JWT token forwarding"""
        try:
            # Validate required parameters
            if not gate_pass_number:
                return {
                    "status": "error",
                    "data": None,
                    "message": "Gate pass number is required"
                }
            
            if not gst_no:
                return {
                    "status": "error",
                    "data": None,
                    "message": "GST number is required. Please provide X-GSTNO header."
                }
            
            url = f"{self.base_url}/gms/api/gateIn/fetch-gateIn-details"
            headers = self._build_headers(gst_no, jwt_token)
            params = {"gatePassNumber": gate_pass_number}
            
            logger.info(f"🔍 Calling Gate-In GMS API: {url} with params: {params}, GST: {gst_no} and JWT: {'Yes' if jwt_token else 'No'}")
            
            if not self.session:
                self.session = aiohttp.ClientSession(timeout=self.timeout)
            
            async with self.session.get(url, headers=headers, params=params) as response:
                response_text = await response.text()
                logger.info(f"📊 Gate-In GMS API Response Status: {response.status}")
                
                if response.status == 200:
                    try:
                        data = json.loads(response_text)
                        logger.info(f"✅ Gate-in verification successful: {gate_pass_number}")
                        return {
                            "status": "success",
                            "data": data,
                            "message": f"Gate-in details for {gate_pass_number} fetched successfully",
                            "gst_used": gst_no
                        }
                    except json.JSONDecodeError:
                        return {
                            "status": "success",
                            "data": {"raw_response": response_text},
                            "message": f"Gate-in details for {gate_pass_number} retrieved",
                            "gst_used": gst_no
                        }
                        
                elif response.status == 400:
                    # Handle authentication errors specifically
                    try:
                        error_data = json.loads(response_text)
                        if "authorization token" in error_data.get("message", "").lower():
                            return {
                                "status": "error",
                                "data": None,
                                "message": f"❌ Authentication failed for gate-in verification with GST {gst_no}: {error_data.get('message', 'Invalid or expired token')}"
                            }
                    except json.JSONDecodeError:
                        pass
                    
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"❌ Failed to verify gate-in details for GST {gst_no}: {response_text}"
                    }
                elif response.status == 404:
                    return {
                        "status": "error",
                        "data": None,
                        "message": f"Gate pass {gate_pass_number} not found in gate-in records"
                    }
                else:
                    return {
                        "status": "error", 
                        "data": None,
                        "message": f"Failed to verify gate-in details: HTTP {response.status} - {response_text}"
                    }
                    
        except aiohttp.ClientConnectorError:
            logger.error(f"❌ Cannot connect to GMS backend: {self.base_url}")
            return {
                "status": "error",
                "data": None,
                "message": "Cannot connect to GMS backend. Please ensure the Java service is running."
            }
        except asyncio.TimeoutError:
            logger.error(f"⏰ Timeout calling Gate-In GMS API")
            return {
                "status": "error",
                "data": None,
                "message": "Request timed out. GMS backend may be slow or unresponsive."
            }
        except Exception as e:
            logger.error(f"❌ Error in verify_gate_in_details: {str(e)}")
            return {
                "status": "error",
                "data": None, 
                "message": f"Failed to verify gate-in details: {str(e)}"
            }
    
    # Helper method to validate GST format
    def validate_gst_format(self, gst_no: str) -> bool:
        """Validate GST number format (basic validation)"""
        if not gst_no or len(gst_no) != 15:
            return False
        return True