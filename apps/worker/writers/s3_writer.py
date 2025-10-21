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
