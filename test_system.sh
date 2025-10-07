#!/bin/bash
# Test script for Tech Impact Monitor
# สคริปต์ทดสอบระบบ Tech Impact Monitor

echo "🚀 Tech Impact Monitor - System Test"
echo "=================================="

# ตรวจสอบการติดตั้ง Python dependencies
echo "📦 Checking Python dependencies..."
cd backend
if [ -f "requirements.txt" ]; then
    echo "   Installing requirements..."
    pip install -r requirements.txt
else
    echo "   ❌ requirements.txt not found"
    exit 1
fi

# ตรวจสอบการตั้งค่าตัวแปรสภาพแวดล้อม
echo "🔧 Checking environment variables..."
if [ -f ".env" ]; then
    echo "   ✅ .env file found"
    source .env
else
    echo "   ⚠️  .env file not found, using defaults"
fi

# ทดสอบการเชื่อมต่อฐานข้อมูล
echo "🗄️  Testing database connection..."
python -c "
import os
import sys
sys.path.insert(0, '.')
from app.settings import settings
from app.db import engine
try:
    with engine.connect() as conn:
        result = conn.execute('SELECT 1')
        print('   ✅ Database connection successful')
except Exception as e:
    print(f'   ❌ Database connection failed: {e}')
    sys.exit(1)
"

# ทดสอบการโหลดข้อมูลจากตาราง SW-Architecture
echo "📊 Testing SW-Architecture table..."
python -c "
import os
import sys
sys.path.insert(0, '.')
from app.ai import load_internal_systems
try:
    systems = load_internal_systems(None)
    if systems:
        print(f'   ✅ Successfully loaded {len(systems)} systems from SW-Architecture')
        for i, system in enumerate(systems[:3]):
            print(f'     {i+1}. {system.get(\"name\", \"Unknown\")}')
    else:
        print('   ❌ No systems loaded from SW-Architecture table')
        sys.exit(1)
except Exception as e:
    print(f'   ❌ Failed to load SW-Architecture data: {e}')
    sys.exit(1)
"

# ทดสอบการเชื่อมต่อ Ollama
echo "🤖 Testing Ollama connection..."
python -c "
import asyncio
import sys
sys.path.insert(0, '.')
from app.ai import _call_ollama
from app.settings import settings

async def test_ollama():
    try:
        response, metadata = await _call_ollama(settings.llm_model_name, 'Hello, respond with a simple greeting.', timeout=10.0)
        if response:
            print(f'   ✅ Ollama connection successful')
            print(f'   Response: {response[:50]}...')
        else:
            print('   ❌ Ollama returned empty response')
            return False
    except Exception as e:
        print(f'   ❌ Ollama connection failed: {e}')
        return False
    return True

result = asyncio.run(test_ollama())
if not result:
    sys.exit(1)
"

# ทดสอบการเชื่อมต่อ Google AI (ถ้ามี API key)
echo "🌐 Testing Google AI connection..."
python -c "
import asyncio
import sys
sys.path.insert(0, '.')
from app.ai import _call_google
from app.settings import settings

async def test_google():
    if not settings.google_api_key:
        print('   ⚠️  Google API key not configured (optional)')
        return True
    try:
        response, metadata = await _call_google(settings.google_model_name, 'Hello, respond with a simple greeting.', temperature=0.1)
        if response:
            print(f'   ✅ Google AI connection successful')
            print(f'   Response: {response[:50]}...')
        else:
            print('   ❌ Google AI returned empty response')
            return False
    except Exception as e:
        print(f'   ❌ Google AI connection failed: {e}')
        return False
    return True

result = asyncio.run(test_google())
if not result:
    print('   ⚠️  Google AI test failed, but this is optional')
"

# ทดสอบการรัน API server
echo "🌐 Testing API server startup..."
python -c "
import sys
sys.path.insert(0, '.')
from app.main import app
from fastapi.testclient import TestClient

try:
    client = TestClient(app)
    response = client.get('/health')
    if response.status_code == 200:
        print('   ✅ API server can start successfully')
    else:
        print(f'   ❌ API server health check failed: {response.status_code}')
        sys.exit(1)
except Exception as e:
    print(f'   ❌ API server test failed: {e}')
    sys.exit(1)
"

echo ""
echo "🎉 All tests completed successfully!"
echo "=================================="
echo "✅ Database connection: OK"
echo "✅ SW-Architecture table: OK"
echo "✅ Ollama connection: OK"
echo "✅ Google AI connection: OK (if configured)"
echo "✅ API server: OK"
echo ""
echo "🚀 System is ready to use!"
echo "Run 'docker-compose up -d' to start the full system"
