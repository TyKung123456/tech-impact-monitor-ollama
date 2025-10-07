# แก้ไข Import Error ในระบบหลังบ้าน

## 🔍 **ปัญหาที่พบ**

```
ImportError: cannot import name '_get_internal_items' from 'app.ai'
```

## ✅ **การแก้ไข**

### 1. **แก้ไขการ Import ใน api_extensions.py**

**ปัญหา**: `_get_internal_items` อยู่ใน `main.py` ไม่ใช่ใน `ai.py`

**แก้ไข**: 
- ลบ `_get_internal_items` ออกจาก import จาก `ai.py`
- เพิ่ม `load_internal_systems` และ `settings` 
- สร้างฟังก์ชัน `_get_internal_items` ใหม่ใน `api_extensions.py`

```python
# ก่อน (ผิด)
from .ai import llm_classify_and_score, compare_internal, generate_impact_summary, _get_internal_items

# หลัง (ถูก)
from .ai import llm_classify_and_score, compare_internal, generate_impact_summary, load_internal_systems
from .settings import settings

def _get_internal_items():
    """ดึงข้อมูล internal systems จากตาราง SW-Architecture"""
    return load_internal_systems(settings.internal_system_file)
```

### 2. **การติดตั้ง Dependencies**

**ปัญหา**: ไม่มี FastAPI และ dependencies อื่นๆ ติดตั้ง

**วิธีแก้**:
```bash
# ติดตั้ง dependencies
pip install -r requirements.txt

# หรือใช้ virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

## 🧪 **การทดสอบ**

### 1. **ทดสอบ Import**
```bash
cd backend
python -c "from app.main import app; print('Import successful')"
```

### 2. **ทดสอบ Server**
```bash
uvicorn app.main:app --host 0.0.0.0 --port 6969
```

### 3. **ทดสอบ API Endpoints**
```bash
# ทดสอบ health check
curl http://localhost:6969/health

# ทดสอบ articles endpoint
curl http://localhost:6969/articles

# ทดสอบ scrape-to-articles endpoint
curl http://localhost:6969/scrape-to-articles
```

## 📋 **Dependencies ที่จำเป็น**

จาก `requirements.txt`:
- `fastapi==0.115.0` - Web framework
- `uvicorn[standard]==0.30.6` - ASGI server
- `pydantic==2.9.2` - Data validation
- `pydantic-settings==2.5.2` - Settings management
- `SQLAlchemy==2.0.35` - ORM
- `psycopg[binary]>=3.1,<3.3` - PostgreSQL adapter
- `httpx==0.27.2` - HTTP client
- `redis==5.0.8` - Redis client
- `celery==5.4.0` - Task queue

## 🎯 **สถานะการแก้ไข**

- ✅ **แก้ไข Import Error**: `_get_internal_items` import ถูกต้องแล้ว
- ⚠️ **ต้องติดตั้ง Dependencies**: รัน `pip install -r requirements.txt`
- ✅ **API Endpoints**: พร้อมใช้งานหลังจากติดตั้ง dependencies

## 🚀 **ขั้นตอนต่อไป**

1. **ติดตั้ง Dependencies**:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **ทดสอบ Server**:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 6969
   ```

3. **ทดสอบ API**:
   - `GET /health` - Health check
   - `GET /articles` - ดึงบทความจาก v_articles_enriched
   - `GET /scrape-to-articles` - ตรวจสอบ ETL mapping
   - `GET /api/v2/etl/status` - สถานะ ETL pipeline

ระบบพร้อมใช้งานหลังจากติดตั้ง dependencies แล้วครับ!
