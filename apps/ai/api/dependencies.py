"""FastAPI dependencies for authentication and database."""
from fastapi import Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import Optional
import jwt

from models import get_db
from utils import settings, logger

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    """Extract and validate JWT token, return user info."""
    try:
        if not settings.secret_key:
            raise HTTPException(status_code=503, detail="Authentication is not configured")
        token = credentials.credentials
        
        # Decode JWT token (same secret as Node.js API)
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"], options={"require": ["exp", "userId"]}
        )
        
        user_id = payload.get("userId")
        email = payload.get("email")
        
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        
        return {
            "user_id": user_id,
            "email": email
        }
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired"
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )


def require_organization(
    x_organization_id: Optional[str] = Header(None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> str:
    """
    Get and AUTHORIZE the organization ID from the request header.

    Mirrors the Node.js API's `requireOrganization` middleware
    (apps/api/src/middlewares/organization.ts): the header alone is not
    sufficient authorization. The authenticated user must have an active
    membership row in `user_organizations` for the claimed organization,
    otherwise any valid JWT could read/write ANY organization's documents,
    chunks, search results, and chat history simply by changing this header.

    This queries the same Postgres tables the Node.js API manages via
    Prisma (`user_organizations`), since both services share one database.
    """
    if not x_organization_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="x-organization-id header is required"
        )

    row = db.execute(
        text(
            'SELECT m."isActive" FROM user_organizations m JOIN users u ON u.id=m."userId" JOIN organizations o ON o.id=m."organizationId" '
            'WHERE m."userId" = :user_id AND m."organizationId" = :org_id AND m."deletedAt" IS NULL AND u."isActive" AND o."isActive" AND u."deletedAt" IS NULL AND o."deletedAt" IS NULL'
        ),
        {"user_id": current_user["user_id"], "org_id": x_organization_id},
    ).first()

    if row is None:
        logger.warning(
            "Organization access denied: user is not a member",
            user_id=current_user["user_id"],
            organization_id=x_organization_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this organization",
        )

    if not row[0]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your membership in this organization is inactive",
        )

    return x_organization_id


# Legacy routes use the same membership check as newer endpoints.
get_organization_id = require_organization
