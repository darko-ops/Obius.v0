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
