"""Warp API Routes"""
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, Field
from typing import Optional
import sys
sys.path.append('/app')

router = APIRouter(prefix="/warp", tags=["warp"])

class IngestRequest(BaseModel):
    url: Optional[str] = None
    raw: Optional[str] = None
    content_type: Optional[str] = None
    labels: Optional[list[str]] = None

class WarpRequest(BaseModel):
    snapshot_uri: str
    schema_hint: Optional[str] = None
    supplier: Optional[str] = None

@router.get("/health")
async def warp_health():
    return {"status": "healthy", "service": "warp", "version": "0.1.0"}

@router.post("/ingest")
async def ingest_content(body: IngestRequest, x_api_key: Optional[str] = Header(None)):
    """Ingest raw content or fetch from URL"""
    from apps.worker.pipeline import create_snapshot
    
    try:
        result = await create_snapshot(body, None)
        return {
            "status": "success",
            "intake_id": result["intake_id"],
            "snapshot_uri": result["snapshot_uri"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/transform")
async def warp_content(body: WarpRequest, x_api_key: Optional[str] = Header(None)):
    """Transform snapshot to canonical format"""
    from apps.worker.pipeline import enqueue_warp
    
    try:
        result = await enqueue_warp(body, None, None)
        return {
            "status": "success",
            "record_id": result["record_id"],
            "envelope_uri": result["envelope_uri"]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/record/{record_id}")
async def get_record(record_id: str):
    """Get WarpSpec envelope"""
    from apps.worker.pipeline import get_envelope
    
    envelope = await get_envelope(record_id)
    if not envelope:
        raise HTTPException(status_code=404, detail="Record not found")
    return envelope

@router.get("/schemas")
async def list_schemas():
    return {"schemas": [
        {"id": "schema/product@1.1.0", "name": "Product", "version": "1.1.0"}
    ]}
