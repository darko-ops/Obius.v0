#!/bin/bash

echo "🚀 Warp Service Integration Test"
echo "================================"

API="http://localhost:8100"

# Test 1: Health
echo -e "\n1️⃣ Health Check"
curl -s $API/warp/health | python3 -m json.tool

# Test 2: Schemas
echo -e "\n2️⃣ Available Schemas"
curl -s $API/warp/schemas | python3 -m json.tool

# Test 3: Ingest
echo -e "\n3️⃣ Ingesting URL"
INGEST_RESULT=$(curl -s -X POST $API/warp/ingest \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}')

echo "$INGEST_RESULT" | python3 -m json.tool

# Extract snapshot_uri
SNAPSHOT_URI=$(echo "$INGEST_RESULT" | python3 -c "import sys, json; print(json.load(sys.stdin).get('snapshot_uri', ''))" 2>/dev/null)

if [ -n "$SNAPSHOT_URI" ]; then
  echo -e "\n4️⃣ Transforming Snapshot"
  WARP_RESULT=$(curl -s -X POST $API/warp/transform \
    -H "Content-Type: application/json" \
    -d "{\"snapshot_uri\": \"$SNAPSHOT_URI\", \"schema_hint\": \"schema/product@1.1.0\"}")
  
  echo "$WARP_RESULT" | python3 -m json.tool
  
  RECORD_ID=$(echo "$WARP_RESULT" | python3 -c "import sys, json; print(json.load(sys.stdin).get('record_id', ''))" 2>/dev/null)
  
  if [ -n "$RECORD_ID" ]; then
    echo -e "\n5️⃣ Retrieving Record"
    curl -s "$API/warp/record/$RECORD_ID" | python3 -m json.tool
  fi
fi

echo -e "\n✅ Integration test complete!"
