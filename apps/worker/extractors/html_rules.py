"""
Warp Worker Components - Extractors, Normalizers, and Mappers
"""

# ============================================================================
# apps/worker/extractors/html_rules.py
# ============================================================================

from bs4 import BeautifulSoup
from typing import Dict, Any, Optional
import re

def extract_with_rules(raw: bytes) -> Dict[str, Any]:
    """
    Extract structured data from HTML using CSS selectors and patterns.
    
    This is a rule-based approach that works well for known site structures.
    """
    try:
        soup = BeautifulSoup(raw, 'lxml')
    except Exception:
        try:
            soup = BeautifulSoup(raw, 'html.parser')
        except Exception as e:
            print(f"Failed to parse HTML: {e}")
            return {}
    
    extracted = {}
    
    # Extract title (try multiple strategies)
    title = None
    if soup.select_one('h1'):
        title = soup.select_one('h1').get_text(strip=True)
    elif soup.select_one('[itemprop="name"]'):
        title = soup.select_one('[itemprop="name"]').get_text(strip=True)
    elif soup.title:
        title = soup.title.get_text(strip=True)
    
    if title:
        extracted['title'] = title
    
    # Extract price
    price_elem = (
        soup.select_one('[itemprop="price"]') or
        soup.select_one('.price') or
        soup.select_one('[class*="price"]')
    )
    
    if price_elem:
        price_text = price_elem.get_text(strip=True)
        # Try to extract number
        price_match = re.search(r'[\d,]+\.?\d*', price_text)
        if price_match:
            extracted['price_text'] = price_text
            extracted['price_amount'] = float(price_match.group().replace(',', ''))
            
            # Try to extract currency
            currency_match = re.search(r'[A-Z]{3}|[$€£¥]', price_text)
            if currency_match:
                currency = currency_match.group()
                # Map symbols to codes
                currency_map = {'$': 'USD', '€': 'EUR', '£': 'GBP', '¥': 'JPY'}
                extracted['price_currency'] = currency_map.get(currency, currency)
    
    # Extract SKU
    sku_elem = (
        soup.select_one('[itemprop="sku"]') or
        soup.select_one('[class*="sku"]') or
        soup.select_one('[data-sku]')
    )
    
    if sku_elem:
        extracted['sku'] = sku_elem.get('data-sku') or sku_elem.get_text(strip=True)
    
    # Extract brand
    brand_elem = soup.select_one('[itemprop="brand"]')
    if brand_elem:
        brand_name = brand_elem.get_text(strip=True)
        if brand_name:
            extracted['brand'] = brand_name
    
    # Extract availability
    avail_elem = soup.select_one('[itemprop="availability"]')
    if avail_elem:
        avail = avail_elem.get('content') or avail_elem.get_text(strip=True)
        extracted['availability'] = avail.lower()
    
    # Extract images
    images = []
    for img in soup.select('img[src]')[:10]:  # Limit to first 10
        src = img.get('src')
        if src and not src.startswith('data:'):
            # Make absolute URLs if needed
            if src.startswith('//'):
                src = 'https:' + src
            elif src.startswith('/'):
                # Would need base URL to make absolute
                pass
            images.append(src)
    
    if images:
        extracted['images'] = images
    
    # Extract meta description
    meta_desc = soup.select_one('meta[name="description"]')
    if meta_desc:
        extracted['meta_description'] = meta_desc.get('content', '')
    
    return extracted


# ============================================================================
# apps/worker/extractors/llm_hybrid.py
# ============================================================================

from typing import Dict, Any
import json
import os

def extract_hybrid(raw: bytes) -> Dict[str, Any]:
    """
    Hybrid extraction using LLM when available, fallback to rules.
    
    For MVP, this is a placeholder. In production, integrate with:
    - OpenAI GPT-4
    - Anthropic Claude
    - Local models via Ollama
    """
    
    # For MVP, fall back to basic HTML extraction
    from .html_rules import extract_with_rules
    
    # Check if LLM is configured
    llm_api_key = os.getenv("OPENAI_API_KEY")
    
    if not llm_api_key:
        # No LLM available, use rules
        return extract_with_rules(raw)
    
    # TODO: Implement LLM extraction
    # Example prompt:
    """
    Extract structured product information from this HTML:
    
    {html_content}
    
    Return JSON with these fields:
    - title: Product name
    - price_amount: Numeric price
    - price_currency: Currency code (USD, EUR, etc)
    - sku: Product SKU/ID
    - brand: Brand name
    - availability: in_stock, out_of_stock, etc
    - images: Array of image URLs
    - description: Product description
    """
    
    # For now, fallback to rules
    return extract_with_rules(raw)


# ============================================================================
# apps/worker/normalizers/core.py
# ============================================================================

from typing import Dict, Any
import re
from decimal import Decimal

def normalize_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize extracted data:
    - Clean strings
    - Standardize formats
    - Parse structured data
    """
    normalized = {}
    
    for key, value in data.items():
        if isinstance(value, str):
            # Strip whitespace
            value = value.strip()
            
            # Normalize whitespace
            value = re.sub(r'\s+', ' ', value)
            
            # Remove zero-width characters
            value = re.sub(r'[\u200b-\u200f\ufeff]', '', value)
            
            normalized[key] = value
            
        elif isinstance(value, (int, float)):
            normalized[key] = value
            
        elif isinstance(value, list):
            # Recursively normalize list items
            normalized[key] = [
                normalize_dict(item) if isinstance(item, dict) else item
                for item in value
            ]
            
        elif isinstance(value, dict):
            # Recursively normalize nested dicts
            normalized[key] = normalize_dict(value)
            
        else:
            normalized[key] = value
    
    # Parse money if price_text exists
    if 'price_text' in normalized and 'price_amount' not in normalized:
        parsed = parse_money(normalized['price_text'])
        if parsed:
            normalized.update(parsed)
    
    # Normalize availability
    if 'availability' in normalized:
        normalized['availability'] = norm_availability(normalized['availability'])
    
    return normalized


def parse_money(text: str) -> Dict[str, Any]:
    """
    Parse money string to amount and currency.
    
    Examples:
    - "$99.99" -> {amount: 99.99, currency: "USD"}
    - "€1,234.56" -> {amount: 1234.56, currency: "EUR"}
    """
    if not text:
        return {}
    
    result = {}
    
    # Extract number
    number_match = re.search(r'[\d,]+\.?\d*', text)
    if number_match:
        amount_str = number_match.group().replace(',', '')
        try:
            result['price_amount'] = float(amount_str)
        except ValueError:
            pass
    
    # Extract currency
    currency_symbols = {
        '$': 'USD',
        '€': 'EUR',
        '£': 'GBP',
        '¥': 'JPY',
        '₹': 'INR',
        'A$': 'AUD',
        'C$': 'CAD'
    }
    
    # Check for symbol
    for symbol, code in currency_symbols.items():
        if symbol in text:
            result['price_currency'] = code
            break
    
    # Check for 3-letter code
    if 'price_currency' not in result:
        code_match = re.search(r'\b([A-Z]{3})\b', text)
        if code_match:
            result['price_currency'] = code_match.group(1)
    
    return result


def norm_availability(text: str) -> str:
    """
    Normalize availability status to standard values.
    """
    if not text:
        return "unknown"
    
    text = text.lower().strip()
    
    # In stock variations
    if any(x in text for x in ['in stock', 'available', 'in-stock', 'instock']):
        return "in_stock"
    
    # Out of stock
    if any(x in text for x in ['out of stock', 'unavailable', 'sold out', 'out-of-stock']):
        return "out_of_stock"
    
    # Preorder
    if any(x in text for x in ['preorder', 'pre-order', 'coming soon']):
        return "preorder"
    
    # Discontinued
    if any(x in text for x in ['discontinued', 'no longer available']):
        return "discontinued"
    
    return "unknown"


# ============================================================================
# apps/worker/mappers/product.py
# ============================================================================

from typing import Dict, Any, Tuple

def map_product(norm: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """
    Map normalized data to Product schema.
    
    Returns: (payload, transform_id)
    """
    
    payload = {
        "name": (
            norm.get("title") or 
            norm.get("h1") or 
            norm.get("meta_title") or
            "Unknown Product"
        ),
        "sku": norm.get("sku") or norm.get("product_id"),
        "brand": norm.get("brand"),
        "price": {
            "amount": float(norm.get("price_amount", 0.0)),
            "currency": norm.get("price_currency", "USD")
        },
        "availability": norm.get("availability", "unknown"),
        "images": norm.get("images", []),
        "specs": norm.get("specs", {}),
    }
    
    # Add description if available
    if norm.get("description") or norm.get("meta_description"):
        payload["description"] = (
            norm.get("description") or 
            norm.get("meta_description")
        )
    
    transform_id = "tf/product.default@0.5.2"
    
    return payload, transform_id


# ============================================================================
# apps/worker/mappers/job.py
# ============================================================================

from typing import Dict, Any, Tuple

def map_job(norm: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """
    Map normalized data to Job schema.
    
    Returns: (payload, transform_id)
    """
    
    payload = {
        "title": (
            norm.get("job_title") or 
            norm.get("title") or
            "Unknown Position"
        ),
        "company": norm.get("company"),
        "location": norm.get("location"),
        "description": norm.get("description") or norm.get("job_description"),
        "employment_type": norm.get("employment_type", "full_time"),
        "posted_at": norm.get("posted_at") or norm.get("date_posted"),
        "salary": {
            "min": norm.get("salary_min"),
            "max": norm.get("salary_max"),
            "currency": norm.get("salary_currency", "USD"),
            "period": norm.get("salary_period", "year")
        } if norm.get("salary_min") or norm.get("salary_max") else None,
        "requirements": norm.get("requirements", []),
        "benefits": norm.get("benefits", []),
    }
    
    transform_id = "tf/job.default@1.0.0"
    
    return payload, transform_id


# ============================================================================
# apps/worker/writers/s3_writer.py
# ============================================================================

import os
import io
from minio import Minio
from typing import Optional

# Initialize MinIO client
_client = None

def get_client():
    """Get or create MinIO client singleton"""
    global _client
    if _client is None:
        _client = Minio(
            os.environ.get("S3_ENDPOINT", "minio:9000"),
            access_key=os.environ.get("S3_ACCESS_KEY", "minio"),
            secret_key=os.environ.get("S3_SECRET_KEY", "minio123"),
            secure=False
        )
        
        # Ensure bucket exists
        bucket = os.environ.get("S3_BUCKET", "obi-warp")
        if not _client.bucket_exists(bucket):
            _client.make_bucket(bucket)
    
    return _client


def put_blob(path: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    """
    Store blob in MinIO/S3.
    
    Args:
        path: Object path within bucket
        data: Bytes to store
        content_type: MIME type
    """
    client = get_client()
    bucket = os.environ.get("S3_BUCKET", "obi-warp")
    
    client.put_object(
        bucket,
        path,
        io.BytesIO(data),
        length=len(data),
        content_type=content_type
    )


def read_blob(path: str) -> bytes:
    """
    Read blob from MinIO/S3.
    
    Args:
        path: Object path within bucket
        
    Returns:
        Blob data as bytes
    """
    client = get_client()
    bucket = os.environ.get("S3_BUCKET", "obi-warp")
    
    response = client.get_object(bucket, path)
    data = response.read()
    response.close()
    response.release_conn()
    
    return data


def list_blobs(prefix: str) -> list:
    """
    List blobs with given prefix.
    
    Args:
        prefix: Path prefix to filter by
        
    Returns:
        List of object names
    """
    client = get_client()
    bucket = os.environ.get("S3_BUCKET", "obi-warp")
    
    objects = client.list_objects(bucket, prefix=prefix, recursive=True)
    return [obj.object_name for obj in objects]


# ============================================================================
# apps/worker/writers/parquet_writer.py
# ============================================================================

import os
from datetime import datetime, timezone
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from typing import Dict, Any

def write_payload_parquet(schema_id: str, record_id: str, payload: Dict[str, Any]) -> str:
    """
    Write payload to Parquet format for analytics.
    
    Partitioned by schema_id and date for efficient querying.
    
    Args:
        schema_id: Schema identifier
        record_id: Record UUID
        payload: Payload data
        
    Returns:
        Path where parquet was written
    """
    # Flatten payload for tabular format
    flattened = {
        "record_id": record_id,
        "schema_id": schema_id,
        **pd.json_normalize(payload).to_dict('records')[0]
    }
    
    # Create DataFrame
    df = pd.DataFrame([flattened])
    
    # Convert to Arrow Table
    table = pa.Table.from_pandas(df)
    
    # Create partition path
    dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_dir = f"/data/analytics/{schema_id}/dt={dt}"
    os.makedirs(output_dir, exist_ok=True)
    
    # Write parquet file
    output_path = f"{output_dir}/part-{record_id}.parquet"
    pq.write_table(table, output_path)
    
    return output_path


def read_parquet_records(schema_id: str, start_date: str = None, end_date: str = None):
    """
    Read parquet records for a schema within date range.
    
    Args:
        schema_id: Schema to query
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        
    Returns:
        Combined DataFrame of all records
    """
    import glob
    
    base_path = f"/data/analytics/{schema_id}"
    
    if start_date and end_date:
        # Read specific date range
        pattern = f"{base_path}/dt=*/part-*.parquet"
    else:
        # Read all
        pattern = f"{base_path}/dt=*/part-*.parquet"
    
    files = glob.glob(pattern)
    
    if not files:
        return pd.DataFrame()
    
    # Read and combine all parquet files
    dfs = [pd.read_parquet(f) for f in files]
    return pd.concat(dfs, ignore_index=True)