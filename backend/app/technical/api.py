"""Read-only API of the product database (technical documentation, fictional demo data)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import READ_ROLES, User, require_roles
from ..database import get_db
from . import models as t
from . import service

router = APIRouter(prefix="/api", tags=["product-database"])
reader = require_roles(*READ_ROLES)
_REPO_ROOT = Path(__file__).resolve().parents[3]


@router.get("/products")
def products(db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return service.list_products(db)


@router.get("/products/{product_id}/technical")
def product_technical(product_id: str, lot: str | None = None, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(reader)) -> dict:
    """product_id: device_id, UDI-DI, model, trade name or product code (e.g. DVL)."""
    data = service.product_technical(db, product_id, lot)
    if data is None:
        raise HTTPException(404, "no technical documentation for this product")
    return data


@router.get("/lots/{lot}/qa")
def lot_qa(lot: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> dict:
    data = service.lot_qa(db, lot)
    if data is None:
        raise HTTPException(404, "no lot release record for this lot")
    return data


@router.get("/technical-docs/search")
def search(q: str = Query(..., min_length=2), product: str | None = None, top: int = Query(8, ge=1, le=50),
           db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)) -> list[dict]:
    return service.search_technical_docs(db, q, product, top)


@router.get("/technical-docs/{doc_no}/file")
def document_file(doc_no: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(reader)):
    doc = db.scalar(select(t.TechnicalDocument).where(t.TechnicalDocument.doc_no == doc_no))
    if doc is None:
        raise HTTPException(404, "unknown document")
    path = (_REPO_ROOT / doc.path).resolve()
    if _REPO_ROOT not in path.parents or not path.is_file():  # PDFs are not shipped in the container image
        raise HTTPException(404, "document file not available in this deployment")
    return FileResponse(path, media_type="application/pdf", filename=path.name,
                        content_disposition_type="inline")
