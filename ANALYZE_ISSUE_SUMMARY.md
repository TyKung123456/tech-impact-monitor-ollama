# ปัญหา Analyze Endpoint 404 - สรุปและวิธีแก้ไข

## 🔍 สาเหตุของปัญหา

### 1. **Port Mismatch** ✅ แก้ไขแล้ว
- **ปัญหา**: Frontend ชี้ไปที่ port 6968 แต่ Backend รันบน port 6969
- **แก้ไข**: เปลี่ยน `API_BASE` ใน `frontend/components/TechImpactMonitor.tsx` จาก `6968` เป็น `6969`

### 2. **ขาดข้อมูลในตาราง articles** ❌ ต้องแก้ไข
- **ปัญหา**: Endpoint `/analyze` ใช้ตาราง `articles` แต่ไม่มีข้อมูล
- **สาเหตุ**: ระบบต้องการบทความในตาราง `articles` ก่อนที่จะสามารถ analyze ได้

### 3. **ตาราง SW-Architecture** ✅ ตั้งค่าแล้ว
- **สถานะ**: ตาราง `SW-Architecture` ใช้สำหรับโหลดข้อมูลเทคโนโลยีภายใน (internal systems)
- **การทำงาน**: AI จะเปรียบเทียบบทความกับเทคโนโลยีในตารางนี้

## 📊 โครงสร้างการทำงานของระบบ

```
Frontend (port 3000)
    ↓ API calls
Backend (port 6969)
    ↓ Database queries
PostgreSQL Database
    ├── articles (บทความที่ต้อง analyze)
    ├── technologies (เทคโนโลยีที่พบในบทความ)
    ├── article_tech_map (การเชื่อมโยงบทความ-เทคโนโลยี)
    └── SW-Architecture (เทคโนโลยีภายในองค์กร)
```

## 🛠️ วิธีแก้ไขปัญหา

### ขั้นตอนที่ 1: ติดตั้ง Dependencies
```bash
# ใช้ Python environment ที่ถูกต้อง
python -m pip install -r backend/requirements.txt

# หรือใช้ virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r backend/requirements.txt
```

### ขั้นตอนที่ 2: สร้างข้อมูลตัวอย่าง
```bash
# รันสคริปต์สร้างข้อมูลตัวอย่าง
python create_sample_data.py
```

### ขั้นตอนที่ 3: ทดสอบระบบ
```bash
# รันสคริปต์ debug
python debug_analyze.py
```

### ขั้นตอนที่ 4: รันระบบ
```bash
# รัน backend
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 6969

# รัน frontend (terminal ใหม่)
cd frontend
npm run dev
```

## 🔧 การแก้ไขด้วย Docker (แนะนำ)

### 1. สร้างไฟล์ .env
```bash
# Database Configuration
DATABASE_URL=postgresql://tim:tim@postgres:5432/timdb
REDIS_URL=redis://redis:6379

# MeiliSearch Configuration
MEILI_URL=http://meilisearch:7700
MEILI_MASTER_KEY=your_meili_master_key_here

# CORS Configuration
ALLOWED_ORIGINS=http://localhost:3000

# Internal Systems Configuration
INTERNAL_SYSTEM_TABLE=SW-Architecture

# AI Configuration
OLLAMA_BASE_URL=http://host.docker.internal:7869
MODEL_NAME=llama3

# Google AI Configuration (optional)
GOOGLE_API_KEY=your_google_api_key_here
GOOGLE_MODEL_NAME=gemini-1.5-flash
GOOGLE_API_ENDPOINT=https://generativelanguage.googleapis.com/v1beta
```

### 2. รันระบบ
```bash
# รันระบบทั้งหมด
docker-compose up -d

# สร้างข้อมูลตัวอย่าง
docker exec -it tim_api python /app/create_sample_data.py
```

## 📝 สรุปการทำงานของ Analyze Endpoint

1. **Frontend ส่งคำขอ**: `POST /analyze` พร้อม `article_id`
2. **Backend ค้นหาบทความ**: จากตาราง `articles` ตาม `article_id`
3. **โหลดเทคโนโลยีภายใน**: จากตาราง `SW-Architecture`
4. **เรียกใช้ AI**: วิเคราะห์บทความด้วย Ollama หรือ Google AI
5. **เปรียบเทียบเทคโนโลยี**: หาเทคโนโลยีที่เกี่ยวข้อง
6. **ส่งผลลัพธ์**: กลับไปยัง Frontend

## ⚠️ ข้อควรระวัง

- **ต้องมีบทความในตาราง `articles`** ก่อนที่จะ analyze ได้
- **ตาราง `SW-Architecture`** ต้องมีข้อมูลเทคโนโลยีภายใน
- **Ollama ต้องรันบน port 7869** หรือตั้งค่า Google AI API key
- **Frontend ต้องชี้ไปที่ port 6969** (แก้ไขแล้ว)

## 🎯 ขั้นตอนต่อไป

1. แก้ไข Python environment
2. รันสคริปต์สร้างข้อมูลตัวอย่าง
3. ทดสอบระบบ
4. รันระบบและทดสอบ Analyze function
