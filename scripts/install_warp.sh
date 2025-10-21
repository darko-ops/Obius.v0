#!/bin/bash

echo "🚀 Installing Warp Service"
echo "=========================="

# Create directory structure
echo "📁 Creating directories..."
mkdir -p apps/api/routes
mkdir -p apps/api/schemas
mkdir -p apps/api/rules
mkdir -p apps/api/transforms
mkdir -p apps/worker/extractors
mkdir -p apps/worker/normalizers
mkdir -p apps/worker/mappers
mkdir -p apps/worker/validators
mkdir -p apps/worker/writers

# Create __init__.py files
touch apps/__init__.py
touch apps/api/__init__.py
touch apps/api/routes/__init__.py
touch apps/worker/__init__.py
touch apps/worker/extractors/__init__.py
touch apps/worker/normalizers/__init__.py
touch apps/worker/mappers/__init__.py
touch apps/worker/validators/__init__.py
touch apps/worker/writers/__init__.py

echo "✅ Directory structure created"
echo ""
echo "📝 Next steps:"
echo ""
echo "I'll create placeholder files for you to fill in with the artifacts."
echo "Would you like me to:"
echo "  1. Create all the Python files now (you'll need to copy artifact content)"
echo "  2. Guide you through creating them one by one"
echo ""
read -p "Enter choice (1 or 2): " choice

if [ "$choice" = "1" ]; then
    echo ""
    echo "Creating placeholder files..."
    
    # Create placeholder files
    cat > apps/api/routes/warp.py << 'EOF'
# TODO: Copy content from warp_routes artifact
"""
Warp API Routes - Transform raw content to canonical WarpSpec packages
"""
from fastapi import APIRouter

router = APIRouter(prefix="/warp", tags=["warp"])

@router.get("/health")
async def warp_health():
    return {"status": "healthy", "service": "warp", "version": "0.1.0"}
EOF

    cat > apps/worker/pipeline.py << 'EOF'
# TODO: Copy content from warp_pipeline artifact
"""
Warp Pipeline - Core transformation engine
"""
pass
EOF

    cat > apps/worker/extractors/html_rules.py << 'EOF'
# TODO: Copy content from warp_workers artifact (html_rules section)
"""
HTML extraction using CSS selectors
"""
pass
EOF

    cat > apps/worker/writers/s3_writer.py << 'EOF'
# TODO: Copy content from warp_workers artifact (s3_writer section)
"""
MinIO/S3 storage writer
"""
pass
EOF

    echo "✅ Placeholder files created!"
    echo ""
    echo "📋 Files to update with artifact content:"
    echo "  - apps/api/routes/warp.py (warp_routes artifact)"
    echo "  - apps/worker/pipeline.py (warp_pipeline artifact)"
    echo "  - apps/worker/extractors/html_rules.py (warp_workers artifact)"
    echo "  - apps/worker/writers/s3_writer.py (warp_workers artifact)"
    echo "  - And more from the warp_workers and warp_validators artifacts"
fi

echo ""
echo "✅ Setup complete!"
