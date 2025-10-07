# Tech Impact Monitor - Configuration Guide

## การตั้งค่าระบบตามข้อกำหนด

### 1. การตั้งค่าฐานข้อมูล PostgreSQL
ระบบจะโหลดข้อมูลเทคโนโลยีจากตาราง `SW-Architecture` ใน PostgreSQL โดยอัตโนมัติ

```bash
# ตั้งค่าตัวแปรสภาพแวดล้อม
export DATABASE_URL="postgresql://username:password@localhost:5432/tech_impact_monitor"
export INTERNAL_SYSTEM_TABLE="SW-Architecture"
```

### 2. การตั้งค่า Ollama (Local AI)
ระบบรองรับการเชื่อมต่อ Ollama ผ่าน port mapping 7869:11434

```bash
# ตั้งค่าตัวแปรสภาพแวดล้อม
export OLLAMA_BASE_URL="http://localhost:7869"
export MODEL_NAME="llama3"
```

### 3. การตั้งค่า Google AI (External AI)
ระบบรองรับการเรียกใช้ Google AI เป็น fallback

```bash
# ตั้งค่าตัวแปรสภาพแวดล้อม
export GOOGLE_API_KEY="your_google_api_key_here"
export GOOGLE_MODEL_NAME="gemini-1.5-flash"
export GOOGLE_API_ENDPOINT="https://generativelanguage.googleapis.com/v1beta"
```

### 4. การตั้งค่าตาราง SW-Architecture
ตารางควรมีโครงสร้างที่ยืดหยุ่น โดยระบบจะค้นหา field ต่อไปนี้:

**Name Fields:**
- `name`, `technology`, `system`, `application`, `tech`
- `software_name`, `product_name`, `tool_name`

**Aliases Fields:**
- `aliases`, `alias`, `aka`
- `alternative_names`, `other_names`

**Owner Fields:**
- `owner_vendor`, `owner`, `vendor`, `team`, `product_owner`
- `maintainer`, `company`, `organization`, `department`

**Description Fields:**
- `description`, `summary`, `notes`
- `details`, `overview`, `purpose`

**Category Fields:**
- `category`, `technology_type`, `tier`, `group`
- `classification`, `type`, `domain`, `area`

**Tags Fields:**
- `tags`, `keywords`, `labels`
- `technologies`, `frameworks`

### 5. การทำงานของระบบ AI
1. ระบบจะลองใช้ Ollama ก่อน (Local AI)
2. หาก Ollama ไม่พร้อมใช้งาน จะใช้ Google AI เป็น fallback
3. ระบบจะแสดง log การเชื่อมต่อและสถานะการทำงาน

### 6. การทดสอบการเชื่อมต่อ
```bash
# ทดสอบ Ollama
curl http://localhost:7869/api/tags

# ทดสอบ Google AI (ต้องมี API key)
# ทดสอบผ่านระบบโดยการส่งบทความใหม่
```

### 7. การแก้ไขปัญหา
- ตรวจสอบ log ของระบบเพื่อดูสถานะการเชื่อมต่อ
- ตรวจสอบว่า Ollama ทำงานบน port 7869
- ตรวจสอบการตั้งค่า API key ของ Google AI
- ตรวจสอบการเชื่อมต่อฐานข้อมูล PostgreSQL

### 8. การตั้งค่าอีเมลแจ้งเตือน
กำหนดค่าตัวแปรสภาพแวดล้อมต่อไปนี้เพื่อให้อีเมลแจ้งเตือนทำงานได้

```bash
export EMAIL_ENABLED=true
export EMAIL_HOST="smtp.gmail.com"
export EMAIL_PORT=587
export EMAIL_USE_TLS=true
export EMAIL_USERNAME="your_account@gmail.com"
export EMAIL_PASSWORD="your_app_password"
export EMAIL_SENDER="alerts@your-domain.com"
export EMAIL_RECIPIENTS="user1@example.com,user2@example.com"
# สำหรับระบบเก่า (ไม่บังคับ): export EMAIL_RECIPIENT="user1@example.com"
```

ตัวแปร `EMAIL_RECIPIENTS` รองรับการระบุหลายอีเมลพร้อมกันด้วย comma-separated list และระบบจะตัดช่องว่างให้โดยอัตโนมัติ ตัวแปร `EMAIL_RECIPIENT` ถูกเก็บไว้เพื่อรองรับการตั้งค่าแบบเดิม เมื่อกำหนดทั้งสองตัว ระบบจะรวมรายชื่อและตัดค่าที่ซ้ำกันให้อัตโนมัติ
