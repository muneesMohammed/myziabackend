import os
from fastapi import APIRouter, Depends, HTTPException, Query
from imagekitio import ImageKit, ImageKitError
from sqlalchemy.orm import Session

from app.auth import get_current_admin
from app.database import get_db
from app.models import ImageKitAsset, User

router = APIRouter(prefix="/api/imagekit", tags=["ImageKit"])


def get_imagekit() -> ImageKit:
    private_key = os.getenv("IMAGEKIT_PRIVATE_KEY")
    if not private_key:
        raise HTTPException(status_code=503, detail="ImageKit is not configured")
    return ImageKit(private_key=private_key)


def normalize_folder_path(folder_path: str) -> str:
    folder_path = folder_path.strip()
    if not folder_path or folder_path == "/":
        return "/"
    return f"/{folder_path.strip('/')}/"


def serialize_asset(asset: ImageKitAsset) -> dict:
    return {
        "id": asset.id,
        "file_id": asset.file_id,
        "name": asset.name,
        "file_path": asset.file_path,
        "url": asset.url,
        "thumbnail": asset.thumbnail,
        "folder_path": asset.folder_path,
        "created_at": asset.created_at,
        "updated_at": asset.updated_at,
    }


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


@router.post("/sync")
def sync_imagekit_files(
    folder_path: str = Query("/", description="ImageKit folder path, for example /products/"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    normalized_folder_path = normalize_folder_path(folder_path)
    imagekit = get_imagekit()
    skip = 0
    limit = 100
    synced = 0

    try:
        while True:
            files = imagekit.assets.list(
                path=normalized_folder_path,
                type="file",
                file_type="image",
                limit=limit,
                skip=skip,
            )
            if not files:
                break

            for file in files:
                file_id = file.file_id
                name = file.name
                if not file_id or not name:
                    raise HTTPException(
                        status_code=502,
                        detail="ImageKit returned an image without a file ID or name",
                    )

                asset = db.query(ImageKitAsset).filter(ImageKitAsset.file_id == file_id).first()
                if asset is None:
                    asset = ImageKitAsset(file_id=file_id)
                    db.add(asset)

                asset.name = name
                asset.file_path = file.file_path or ""
                asset.url = file.url or ""
                asset.thumbnail = file.thumbnail
                asset.folder_path = normalized_folder_path
                synced += 1

            db.commit()
            if len(files) < limit:
                break
            skip += limit

    except HTTPException:
        db.rollback()
        raise
    except ImageKitError as exc:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail=f"ImageKit file listing failed: {exc}",
        ) from exc

    return {
        "folder_path": normalized_folder_path,
        "synced": synced,
    }


@router.get("/files")
def list_stored_imagekit_files(
    folder_path: str | None = Query(None, description="Optional folder path filter"),
    db: Session = Depends(get_db),
):
    query = db.query(ImageKitAsset)
    if folder_path is not None:
        query = query.filter(
            ImageKitAsset.folder_path == normalize_folder_path(folder_path)
        )

    assets = query.order_by(ImageKitAsset.name.asc()).all()
    return [serialize_asset(asset) for asset in assets]