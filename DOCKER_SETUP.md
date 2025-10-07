# Docker Configuration for Tech Impact Monitor

## การตั้งค่า Docker สำหรับระบบที่ปรับแต่งแล้ว

### 1. การตั้งค่า Ollama บน Host Machine

ก่อนเริ่มต้น ให้ติดตั้งและรัน Ollama บนเครื่อง host:

```bash
# ติดตั้ง Ollama (Linux/macOS)
curl -fsSL https://ollama.ai/install.sh | sh

# หรือดาวน์โหลดจาก https://ollama.ai/download

# รัน Ollama บน port 7869 (แทน 11434)
ollama serve --host 0.0.0.0:7869

# หรือใช้ Docker สำหรับ Ollama
docker run -d -p 7869:11434 --name ollama -v ollama:/root/.ollama ollama/ollama
```

### 2. การตั้งค่าตัวแปรสภาพแวดล้อม

สร้างไฟล์ `.env` ในโฟลเดอร์หลัก:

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
# Ollama Configuration (Local AI) - Access host Ollama from Docker
OLLAMA_BASE_URL=http://host.docker.internal:7869
MODEL_NAME=llama3

# Google AI Configuration (External AI)
GOOGLE_API_KEY=your_google_api_key_here
GOOGLE_MODEL_NAME=gemini-1.5-flash
GOOGLE_API_ENDPOINT=https://generativelanguage.googleapis.com/v1beta
```

### 3. การสร้างตาราง SW-Architecture

เชื่อมต่อกับ PostgreSQL และสร้างตาราง:

```sql
-- เชื่อมต่อกับฐานข้อมูล
psql -h localhost -p 5432 -U tim -d timdb

-- สร้างตาราง SW-Architecture
CREATE TABLE "SW-Architecture" (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    aliases TEXT,
    owner_vendor VARCHAR(255),
    description TEXT,
    category VARCHAR(100),
    tags TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- เพิ่มข้อมูลตัวอย่าง
INSERT INTO "SW-Architecture" (name, aliases, owner_vendor, description, category, tags) VALUES
('Apache HTTP Server', 'Apache, httpd', 'Apache Software Foundation', 'Web server software', 'Web Server', 'web,server,apache'),
('MySQL', 'MySQL Database', 'Oracle Corporation', 'Relational database management system', 'Database', 'database,mysql,rdbms'),
('React', 'React.js, ReactJS', 'Meta (Facebook)', 'JavaScript library for building user interfaces', 'Frontend Framework', 'javascript,react,frontend,ui');
```

### 4. การรันระบบ

```bash
# รันระบบทั้งหมด
docker-compose up -d

# ตรวจสอบสถานะ
docker-compose ps

# ดู logs
docker-compose logs -f api
```

### 5. การทดสอบการเชื่อมต่อ

```bash
# ทดสอบ Ollama บน host
curl http://localhost:7869/api/tags

# ทดสอบระบบผ่าน API
curl http://localhost:6969/health

# รันการทดสอบ configuration
python test_configuration.py
```

### 6. การแก้ไขปัญหา

**ปัญหา: ไม่สามารถเชื่อมต่อ Ollama ได้**
```bash
# ตรวจสอบว่า Ollama ทำงานบน port 7869
netstat -tlnp | grep 7869

# หรือ
lsof -i :7869
```

**ปัญหา: ไม่สามารถเชื่อมต่อฐานข้อมูลได้**
```bash
# ตรวจสอบสถานะ PostgreSQL
docker-compose logs postgres

# เชื่อมต่อด้วยตนเอง
docker exec -it tim_postgres psql -U tim -d timdb
```

**ปัญหา: ตาราง SW-Architecture ไม่พบ**
```bash
# ตรวจสอบตารางในฐานข้อมูล
docker exec -it tim_postgres psql -U tim -d timdb -c "\dt"
```

### 7. การอัปเดตโมเดล Ollama

```bash
# ดาวน์โหลดโมเดลใหม่
ollama pull llama3

# หรือโมเดลอื่นๆ
ollama pull codellama
ollama pull mistral
```

### 8. การ Monitor ระบบ

```bash
# ดู logs แบบ real-time
docker-compose logs -f

# ดู logs ของ service เฉพาะ
docker-compose logs -f api
docker-compose logs -f worker
```
