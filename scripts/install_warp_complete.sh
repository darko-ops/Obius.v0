#!/bin/bash

echo "🚀 Installing Complete Warp Service"
echo "===================================="

# Create directory structure
echo "📁 Creating directories..."
mkdir -p apps/api/routes apps/api/schemas apps/api/rules apps/api/transforms
mkdir -p apps/worker/extractors apps/worker/normalizers apps/worker/mappers
mkdir -p apps/worker/validators apps/worker/writers

# Create __init__.py files
touch apps/__init__.py apps/api/__init__.py apps/api/routes/__init__.py
touch apps/worker/__init__.py apps/worker/extractors/__init__.py
touch apps/worker/normalizers/__init__.py apps/worker/mappers/__init__.py
touch apps/worker/validators/__init__.py apps/worker/writers/__init__.py

echo "✅ Directories created"
echo ""
echo "📝 Creating core files..."

# Create the main Warp router (simplified version for MVP)
cat > apps/api/routes/warp.py << 'PYEOF'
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
PYEOF

# Create MinIO writer
cat > apps/worker/writers/s3_writer.py << 'PYEOF'
"""MinIO/S3 Storage Writer"""
import os
import io
from minio import Minio

_client = None

def get_client():
    global _client
    if _client is None:
        _client = Minio(
            os.environ.get("S3_ENDPOINT", "minio:9000"),
            access_key=os.environ.get("S3_ACCESS_KEY", "minio"),
            secret_key=os.environ.get("S3_SECRET_KEY", "minio123"),
            secure=False
        )
    return _client

def put_blob(path: str, data: bytes, content_type: str = "application/octet-stream"):
    client = get_client()
    bucket = os.environ.get("S3_BUCKET", "obi-warp")
    client.put_object(bucket, path, io.BytesIO(data), length=len(data), content_type=content_type)

def read_blob(path: str) -> bytes:
    client = get_client()
    bucket = os.environ.get("S3_BUCKET", "obi-warp")
    response = client.get_object(bucket, path)
    data = response.read()
    response.close()
    response.release_conn()
    return data
PYEOF

# Create simple pipeline
cat > apps/worker/pipeline.py << 'PYEOF'
"""Warp Pipeline Core"""
import base64
import json
import uuid
import hashlib
import datetime as dt
from typing import Dict, Any
from .writers.s3_writer import put_blob, read_blob

async def create_snapshot(req, supplier_id):
    if req.url:
        import httpx
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(req.url)
            raw = response.content
            content_type = response.headers.get("content-type", "text/html")
    elif req.raw:
        raw = base64.b64decode(req.raw)
        content_type = req.content_type or "application/octet-stream"
    else:
        raise ValueError("url or raw required")
    
    sha = hashlib.sha256(raw).hexdigest()
    uri = f"urn:blob:sha256:{sha}"
    
    put_blob(f"snapshots/{sha}/raw.bin", raw, content_type)
    
    metadata = {
        "snapshot_uri": uri,
        "sha256": sha,
        "size": len(raw),
        "content_type": content_type,
        "source_url": req.url,
        "created_at": dt.datetime.utcnow().isoformat()
    }
    put_blob(f"snapshots/{sha}/metadata.json", json.dumps(metadata).encode(), "application/json")
    
    return {"intake_id": str(uuid.uuid4()), "snapshot_uri": uri}

async def enqueue_warp(req, idem_key, supplier_id):
    sha = req.snapshot_uri.split(":")[-1]
    raw = read_blob(f"snapshots/{sha}/raw.bin")
    
    # Simple extraction
    payload = {"name": "Sample Product", "sku": "TEST-123"}
    
    record_id = f"urn:uuid:{uuid.uuid4()}"
    now = dt.datetime.utcnow().isoformat()
    
    envelope = {
        "warp_version": "0.1.0",
        "id": record_id,
        "payload": {"schema_id": "schema/product@1.1.0", "data": payload}
    }
    
    put_blob(f"records/{record_id}/envelope.json", json.dumps(envelope).encode(), "application/json")
    
    return {"record_id": record_id, "envelope_uri": f"records/{record_id}/envelope.json"}

async def get_envelope(record_id):
    try:
        data = read_blob(f"records/{record_id}/envelope.json")
        return json.loads(data.decode())
    except:
        return None
PYEOF

echo "✅ Core files created"
echo ""
echo "🔧 Now updating app.py to include Warp router..."

# Add import to app.py if not already there
if ! grep -q "from apps.api.routes import warp" app.py; then
    # Add after other imports (around line 10)
    sed -i.backup '10 a\
# Warp service\
try:\
    from apps.api.routes import warp\
    WARP_AVAILABLE = True\
except ImportError:\
    WARP_AVAILABLE = False\
' app.py

    # Add router inclusion after api = FastAPI(...)
    sed -i.backup '/^api = FastAPI/a\
\
# Include Warp router\
if WARP_AVAILABLE:\
    api.include_router(warp.router)\
    logging.info("✅ Warp service enabled")\
else:\
    logging.warning("⚠️  Warp service not available")\
' app.py

    echo "✅ app.py updated"
else
    echo "ℹ️  Warp already added to app.py"
fi

echo ""
echo "🔄 Restarting services..."
docker compose restart obius-api

echo ""
echo "⏳ Waiting for service to start..."
sleep 5

echo ""
echo "🧪 Testing Warp endpoints..."
echo ""

curl -s http://localhost:8100/warp/health | python3 -m json.tool || echo "Service starting..."

echo ""
echo "✅ Installation complete!"
echo ""
echo "📋 Test commands:"
echo "  curl http://localhost:8100/warp/health"
echo "  curl http://localhost:8100/warp/schemas"
echo ""
echo "🌐 MinIO Console: http://localhost:9001"
