import os
from fastapi import APIRouter, Depends, HTTPException
from imagekitio import ImageKit

router = APIRouter(prefix="/api/imagekit", tags=["ImageKit"])


def get_imagekit() -> ImageKit:
    private_key = os.getenv("IMAGEKIT_PRIVATE_KEY")
    if not private_key:
        raise HTTPException(status_code=503, detail="ImageKit is not configured")
    return ImageKit(private_key=private_key)


@router.get("/auth")
def imagekit_auth():
    # IMPORTANT:
    # Add your JWT authentication and admin-role
    # verification here before returning credentials.

    try:
        imagekit = get_imagekit()
        auth = imagekit.helper.get_authentication_parameters()

        return {
            "token": auth["token"],
            "expire": auth["expire"],
            "signature": auth["signature"],
            "publicKey": os.getenv("IMAGEKIT_PUBLIC_KEY")
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="ImageKit authentication failed"
        )