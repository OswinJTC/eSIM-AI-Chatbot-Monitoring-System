"""Admin controllers for metrics and knowledge-base document management."""

from fastapi import APIRouter, Depends, File, UploadFile, status

from ..auth import require_admin
from ..clients.domain_service import DomainServiceClient
from ..config import settings
from ..services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["admin"])
domain = DomainServiceClient(settings.domain_service_url)


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    admin: dict = Depends(require_admin),
) -> dict:
    return await domain.upload_file(
        "/documents",
        file=file,
        data={"uploaded_by": admin["sub"]},
    )


@router.get("/documents")
async def list_documents(admin: dict = Depends(require_admin)) -> dict:
    return await domain.get("/documents")


@router.delete("/documents/{doc_id:path}")
async def delete_document(doc_id: str, admin: dict = Depends(require_admin)) -> dict:
    return await domain.delete(f"/documents/{doc_id}")


@router.get("/metrics")
async def metrics(admin: dict = Depends(require_admin)) -> dict:
    return await AdminService().metrics()
