# mcp-orchestration/app/middleware/auth_middleware.py - JWT Authentication Middleware
import jwt
import json
from typing import Optional, Dict, Any
from fastapi import HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Request
import aiohttp
import logging
from datetime import datetime
import asyncio
from functools import wraps

logger = logging.getLogger(__name__)

class CognitoJWTAuth:
    def __init__(self):
        self.security = HTTPBearer(auto_error=False)
        self.cognito_region = "ap-south-1"
        self.user_pool_id = "ap-south-1_vZlUkpuMI"
        self.cognito_issuer = f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.user_pool_id}"
        self.jwks_url = f"{self.cognito_issuer}/.well-known/jwks.json"
        self.jwks_cache = {}
        self.cache_expiry = 3600  # 1 hour

    async def get_jwks(self) -> Dict[str, Any]:
        """Fetch JWT Web Key Set from Cognito"""
        try:
            current_time = datetime.now().timestamp()
            
            # Check cache
            if (self.jwks_cache.get('data') and 
                self.jwks_cache.get('timestamp', 0) + self.cache_expiry > current_time):
                return self.jwks_cache['data']

            # Fetch new JWKS
            async with aiohttp.ClientSession() as session:
                async with session.get(self.jwks_url, timeout=10) as response:
                    if response.status == 200:
                        jwks_data = await response.json()
                        self.jwks_cache = {
                            'data': jwks_data,
                            'timestamp': current_time
                        }
                        logger.info("✅ JWKS fetched successfully")
                        return jwks_data
                    else:
                        logger.error(f"❌ Failed to fetch JWKS: {response.status}")
                        raise HTTPException(
                            status_code=503,
                            detail="Unable to fetch JWT verification keys"
                        )
        except Exception as e:
            logger.error(f"❌ Error fetching JWKS: {str(e)}")
            raise HTTPException(
                status_code=503,
                detail="Authentication service unavailable"
            )

    def extract_token_from_request(self, request: Request) -> Optional[str]:
        """Extract JWT token from request headers or query params"""
        try:
            # Method 1: Authorization header
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
                logger.info("🔐 Token found in Authorization header")
                return token

            # Method 2: X-Auth-Token header (custom)
            x_auth_token = request.headers.get("X-Auth-Token")
            if x_auth_token:
                logger.info("🔐 Token found in X-Auth-Token header")
                return x_auth_token

            # Method 3: Query parameter (for WebSocket connections)
            token_param = request.query_params.get("token")
            if token_param:
                logger.info("🔐 Token found in query parameter")
                return token_param

            return None

        except Exception as e:
            logger.error(f"❌ Error extracting token: {str(e)}")
            return None

    async def validate_token(self, token: str) -> Dict[str, Any]:
        """Validate JWT token against Cognito"""
        try:
            # Decode header to get kid (key ID)
            unverified_header = jwt.get_unverified_header(token)
            kid = unverified_header.get('kid')
            
            if not kid:
                raise HTTPException(
                    status_code=401,
                    detail="Token missing key ID"
                )

            # Get JWKS
            jwks = await self.get_jwks()
            
            # Find the correct key
            key = None
            for jwk in jwks.get('keys', []):
                if jwk.get('kid') == kid:
                    key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk))
                    break

            if not key:
                raise HTTPException(
                    status_code=401,
                    detail="Unable to find valid key for token"
                )

            # Verify and decode token
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self.cognito_issuer,
                options={"verify_aud": False}  # Skip audience verification for access tokens
            )

            # Extract user information
            user_info = {
                "user_id": payload.get("sub"),
                "username": payload.get("username"),
                "groups": payload.get("cognito:groups", []),
                "client_id": payload.get("client_id"),
                "token_use": payload.get("token_use"),
                "exp": payload.get("exp"),
                "iat": payload.get("iat"),
                "scope": payload.get("scope", "").split(),
                "raw_payload": payload
            }

            logger.info(f"✅ Token validated for user: {user_info['user_id']}, groups: {user_info['groups']}")
            return user_info

        except jwt.ExpiredSignatureError:
            logger.warning("⚠️ Token has expired")
            raise HTTPException(
                status_code=401,
                detail="Token has expired"
            )
        except jwt.InvalidTokenError as e:
            logger.warning(f"⚠️ Invalid token: {str(e)}")
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        except Exception as e:
            logger.error(f"❌ Token validation error: {str(e)}")
            raise HTTPException(
                status_code=401,
                detail="Token validation failed"
            )

# Global auth instance
cognito_auth = CognitoJWTAuth()

async def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    """Get current authenticated user from request"""
    try:
        token = cognito_auth.extract_token_from_request(request)
        if not token:
            return None

        user_info = await cognito_auth.validate_token(token)
        return user_info

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"❌ Error getting current user: {str(e)}")
        return None

async def require_auth(request: Request) -> Dict[str, Any]:
    """Require authentication for protected endpoints"""
    user = await get_current_user(request)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )
    return user

def require_groups(*required_groups: str):
    """Decorator to require specific Cognito groups"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Find request object in args/kwargs
            request = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            
            if not request:
                raise HTTPException(
                    status_code=500,
                    detail="Internal error: Request object not found"
                )

            user = await require_auth(request)
            user_groups = user.get("groups", [])
            
            # Check if user has any of the required groups
            if not any(group in user_groups for group in required_groups):
                logger.warning(f"⚠️ Access denied for user {user.get('user_id')}: required groups {required_groups}, has {user_groups}")
                raise HTTPException(
                    status_code=403,
                    detail=f"Access denied. Required groups: {list(required_groups)}"
                )

            return await func(*args, **kwargs)
        return wrapper
    return decorator

# Utility functions for WebSocket authentication
async def authenticate_websocket_token(token: str) -> Optional[Dict[str, Any]]:
    """Authenticate WebSocket connection with JWT token"""
    try:
        user_info = await cognito_auth.validate_token(token)
        logger.info(f"✅ WebSocket authenticated for user: {user_info['user_id']}")
        return user_info
    except Exception as e:
        logger.error(f"❌ WebSocket authentication failed: {str(e)}")
        return None