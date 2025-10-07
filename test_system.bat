@echo off
REM Test script for Tech Impact Monitor
REM สคริปต์ทดสอบระบบ Tech Impact Monitor

echo 🚀 Tech Impact Monitor - System Test
echo ==================================

REM ตรวจสอบการติดตั้ง Python dependencies
echo 📦 Checking Python dependencies...
cd backend
if exist requirements.txt (
    echo    Installing requirements...
    pip install -r requirements.txt
) else (
    echo    ❌ requirements.txt not found
    exit /b 1
)

REM ตรวจสอบการตั้งค่าตัวแปรสภาพแวดล้อม
echo 🔧 Checking environment variables...
if exist .env (
    echo    ✅ .env file found
) else (
    echo    ⚠️  .env file not found, using defaults
)

REM ทดสอบการเชื่อมต่อฐานข้อมูล
echo 🗄️  Testing database connection...
python -c "import os; import sys; sys.path.insert(0, '.'); from app.settings import settings; from app.db import engine; exec(open('test_db.py').read())" 2>nul
if errorlevel 1 (
    echo    ❌ Database connection failed
    exit /b 1
) else (
    echo    ✅ Database connection successful
)

REM ทดสอบการโหลดข้อมูลจากตาราง SW-Architecture
echo 📊 Testing SW-Architecture table...
python -c "import os; import sys; sys.path.insert(0, '.'); from app.ai import load_internal_systems; exec(open('test_sw_arch.py').read())" 2>nul
if errorlevel 1 (
    echo    ❌ Failed to load SW-Architecture data
    exit /b 1
) else (
    echo    ✅ SW-Architecture table loaded successfully
)

REM ทดสอบการเชื่อมต่อ Ollama
echo 🤖 Testing Ollama connection...
python -c "import asyncio; import sys; sys.path.insert(0, '.'); from app.ai import _call_ollama; from app.settings import settings; exec(open('test_ollama.py').read())" 2>nul
if errorlevel 1 (
    echo    ❌ Ollama connection failed
    exit /b 1
) else (
    echo    ✅ Ollama connection successful
)

REM ทดสอบการเชื่อมต่อ Google AI
echo 🌐 Testing Google AI connection...
python -c "import asyncio; import sys; sys.path.insert(0, '.'); from app.ai import _call_google; from app.settings import settings; exec(open('test_google.py').read())" 2>nul
if errorlevel 1 (
    echo    ⚠️  Google AI test failed, but this is optional
) else (
    echo    ✅ Google AI connection successful
)

REM ทดสอบการรัน API server
echo 🌐 Testing API server startup...
python -c "import sys; sys.path.insert(0, '.'); from app.main import app; from fastapi.testclient import TestClient; exec(open('test_api.py').read())" 2>nul
if errorlevel 1 (
    echo    ❌ API server test failed
    exit /b 1
) else (
    echo    ✅ API server can start successfully
)

echo.
echo 🎉 All tests completed successfully!
echo ==================================
echo ✅ Database connection: OK
echo ✅ SW-Architecture table: OK
echo ✅ Ollama connection: OK
echo ✅ Google AI connection: OK (if configured)
echo ✅ API server: OK
echo.
echo 🚀 System is ready to use!
echo Run 'docker-compose up -d' to start the full system

pause
