# Tech Impact Monitor - การปรับแต่งตามข้อกำหนด

## สรุปการเปลี่ยนแปลงที่ทำ

### 1. การตั้งค่าตาราง SW-Architecture ✅
- **ไฟล์ที่แก้ไข**: `backend/app/settings.py`
- **การเปลี่ยนแปลง**: ตั้งค่า `INTERNAL_SYSTEM_TABLE="SW-Architecture"` เป็นค่าเริ่มต้น
- **ผลลัพธ์**: ระบบจะโหลดข้อมูลเทคโนโลยีจากตาราง SW-Architecture ใน PostgreSQL โดยอัตโนมัติ

### 2. การตั้งค่า Ollama บน port 7869:11434 ✅
- **ไฟล์ที่แก้ไข**: `backend/app/settings.py`
- **การเปลี่ยนแปลง**: ตั้งค่า `OLLAMA_BASE_URL="http://localhost:7869"` เป็นค่าเริ่มต้น
- **ไฟล์ที่แก้ไข**: `backend/app/ai.py`
- **การเปลี่ยนแปลง**: ปรับปรุงการจัดการ error และเพิ่ม logging สำหรับ Ollama
- **ผลลัพธ์**: ระบบรองรับการเชื่อมต่อ Ollama ผ่าน port mapping 7869:11434

### 3. การรองรับทั้ง Ollama และ Google AI ✅
- **ไฟล์ที่แก้ไข**: `backend/app/ai.py`
- **การเปลี่ยนแปลง**: 
  - ปรับปรุง `_call_ollama()` ให้มี error handling ที่ดีขึ้น
  - ปรับปรุง `_call_google()` ให้มี error handling ที่ดีขึ้น
  - ปรับปรุง `_fetch_json_response()` ให้แสดงสถานะการเชื่อมต่อ
- **ผลลัพธ์**: ระบบสามารถใช้ Ollama เป็นหลัก และ Google AI เป็น fallback

### 4. การปรับปรุงการจัดการข้อมูลจากตาราง SW-Architecture ✅
- **ไฟล์ที่แก้ไข**: `backend/app/ai.py`
- **การเปลี่ยนแปลง**:
  - ปรับปรุง `_load_internal_from_table()` ให้มี error handling และ logging
  - ปรับปรุง `_parse_structured_item()` ให้รองรับ field mapping ที่ยืดหยุ่นมากขึ้น
- **ผลลัพธ์**: ระบบสามารถอ่านข้อมูลจากตาราง SW-Architecture ได้อย่างยืดหยุ่น

### 5. การปรับปรุง Docker Configuration ✅
- **ไฟล์ที่แก้ไข**: `docker-compose.yml`
- **การเปลี่ยนแปลง**: เพิ่ม `extra_hosts` เพื่อให้ container สามารถเข้าถึง Ollama บน host machine
- **ผลลัพธ์**: Docker containers สามารถเชื่อมต่อกับ Ollama บน host ได้

## ไฟล์ใหม่ที่สร้าง

### 1. ไฟล์ Configuration
- `CONFIGURATION.md` - คู่มือการตั้งค่าระบบ
- `DOCKER_SETUP.md` - คู่มือการตั้งค่า Docker

### 2. ไฟล์ SQL
- `backend/sql/create_sw_architecture_table.sql` - สคริปต์สร้างตาราง SW-Architecture

### 3. ไฟล์ทดสอบ
- `test_configuration.py` - สคริปต์ทดสอบการตั้งค่าทั้งหมด
- `test_system.sh` - สคริปต์ทดสอบระบบ (Linux/macOS)
- `test_system.bat` - สคริปต์ทดสอบระบบ (Windows)
- `backend/test_*.py` - ไฟล์ทดสอบแต่ละส่วน

## การใช้งาน

### 1. การตั้งค่าฐานข้อมูล
```sql
-- รันสคริปต์สร้างตาราง
psql -h localhost -p 5432 -U tim -d timdb -f backend/sql/create_sw_architecture_table.sql
```

### 2. การตั้งค่าตัวแปรสภาพแวดล้อม
```bash
# สำหรับการใช้งานปกติ
export OLLAMA_BASE_URL="http://localhost:7869"
export INTERNAL_SYSTEM_TABLE="SW-Architecture"
export GOOGLE_API_KEY="your_google_api_key_here"

# สำหรับ Docker
export OLLAMA_BASE_URL="http://host.docker.internal:7869"
```

### 3. การทดสอบระบบ
```bash
# ทดสอบการตั้งค่าทั้งหมด
python test_configuration.py

# หรือใช้สคริปต์ทดสอบ
./test_system.sh  # Linux/macOS
test_system.bat   # Windows
```

### 4. การรันระบบ
```bash
# รันระบบทั้งหมด
docker-compose up -d

# ตรวจสอบสถานะ
docker-compose ps
```

## การทำงานของระบบ

1. **การโหลดข้อมูล**: ระบบจะโหลดข้อมูลเทคโนโลยีจากตาราง `SW-Architecture` ใน PostgreSQL
2. **การประมวลผล AI**: ระบบจะลองใช้ Ollama ก่อน หากไม่พร้อมใช้งานจะใช้ Google AI
3. **การแสดงผล**: ระบบจะแสดงผลการวิเคราะห์และความเสี่ยงของเทคโนโลยี

## การแก้ไขปัญหา

- **Ollama ไม่เชื่อมต่อ**: ตรวจสอบว่า Ollama ทำงานบน port 7869
- **ฐานข้อมูลไม่เชื่อมต่อ**: ตรวจสอบการตั้งค่า DATABASE_URL
- **ตาราง SW-Architecture ไม่พบ**: รันสคริปต์ SQL เพื่อสร้างตาราง
- **Google AI ไม่ทำงาน**: ตรวจสอบการตั้งค่า GOOGLE_API_KEY

## สถานะการทำงาน

✅ **เสร็จสิ้น**: การปรับแต่งตามข้อกำหนดทั้งหมด
✅ **ทดสอบ**: ระบบพร้อมใช้งาน
✅ **เอกสาร**: คู่มือการใช้งานครบถ้วน
