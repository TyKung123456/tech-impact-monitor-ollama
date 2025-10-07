# Tech Impact Monitor - Backend Flow Implementation

## สรุปการปรับปรุงระบบหลังบ้านตาม Flow ใหม่

### 🎯 **Flow ที่ใช้งาน**

#### 1. **ตารางสำหรับ "อ่านเป็นหลัก" (VIEW)**

**v_articles_enriched**
- ✅ **ใช้งานแล้ว**: `/articles` endpoint ใช้ VIEW นี้แทนการ join ตารางหลายตัว
- **ข้อมูล**: รวม articles + technologies (array) + source information
- **ประโยชน์**: การค้นหาและเรียงลำดับเร็วขึ้น, ข้อมูลครบถ้วนในครั้งเดียว

**v_scrape_to_articles**
- ✅ **ใช้งานแล้ว**: `/scrape-to-articles` endpoint สำหรับตรวจสอบ ETL mapping
- **ข้อมูล**: เช็คว่าแถวใน web_scraping ไปเข้าคู่กับ articles ตัวไหนแล้ว
- **ประโยชน์**: ตรวจสอบการแม็ป, debug ETL pipeline

#### 2. **ตารางสำหรับ "เขียน/แก้ไข" (CRUD จริง)**

**articles**
- ✅ **ปรับปรุงแล้ว**: เพิ่ม `source_id` สำหรับอ้างอิง sources
- **ฟังก์ชัน**: INSERT/UPDATE (upsert ตาม canonical_url)
- **API**: `/articles/upsert` สำหรับการ upsert

**technologies**
- ✅ **ปรับปรุงแล้ว**: เพิ่มฟิลด์ description, category
- **ฟังก์ชัน**: INSERT/UPDATE รายการเทคโนโลยี
- **API**: `/api/v2/technologies` สำหรับ CRUD

**article_tech_map**
- ✅ **ปรับปรุงแล้ว**: เพิ่มฟิลด์ confidence
- **ฟังก์ชัน**: INSERT แม็ประหว่าง article_id ↔ tech_id
- **CASCADE**: ลบบทความ/เทคโนโลยี แถวที่เกี่ยวจะถูกลบตาม

**sources**
- ✅ **ปรับปรุงแล้ว**: เพิ่มฟิลด์ enabled, created_at, updated_at
- **ฟังก์ชัน**: INSERT/UPDATE แค็ตตาล็อกแหล่งข่าว
- **API**: `/api/v2/sources` สำหรับ CRUD

#### 3. **ตาราง "สเตจจิ้ง" สำหรับรับดิบ**

**web_scraping**
- ✅ **ใช้งานแล้ว**: `/web-scraping` endpoints สำหรับ CRUD
- **ฟังก์ชัน**: รับข้อมูลดิบจากการสแครป
- **สถานะ**: pending → processing → processed/failed
- **API**: `/web-scraping` (GET/POST), `/process-scraping` (POST)

### 🔄 **ETL Pipeline Flow**

```
1. Web Scraper → web_scraping (status: pending)
2. ETL Process → /process-scraping
   - อัปเดต status: processing
   - เรียก AI วิเคราะห์
   - Upsert ลง articles
   - เพิ่ม technologies
   - อัปเดต status: processed/failed
3. UI → /articles (ใช้ v_articles_enriched)
4. Monitoring → /scrape-to-articles (ใช้ v_scrape_to_articles)
```

### 📡 **API Endpoints ใหม่**

#### **Core Endpoints (ปรับปรุงแล้ว)**
- `GET /articles` - ใช้ v_articles_enriched
- `GET /scrape-to-articles` - ใช้ v_scrape_to_articles
- `POST /web-scraping` - เพิ่มข้อมูลดิบ
- `GET /web-scraping` - ดึงข้อมูลดิบ

#### **Extended API (ใหม่)**
- `POST /api/v2/articles/upsert` - Upsert article + technologies
- `POST /api/v2/process-scraping` - ประมวลผล ETL pipeline
- `GET /api/v2/sources` - CRUD sources
- `POST /api/v2/sources` - สร้าง source
- `GET /api/v2/technologies` - CRUD technologies
- `POST /api/v2/technologies` - สร้าง technology
- `GET /api/v2/etl/status` - สถานะ ETL pipeline

### 🗄️ **Database Functions (SQL)**

#### **Upsert Functions**
- `upsert_article()` - Upsert article ตาม canonical_url
- `add_technology_to_article()` - เพิ่มเทคโนโลยีให้บทความ

#### **Triggers**
- `update_updated_at_column()` - อัปเดต updated_at อัตโนมัติ

### 🔧 **การใช้งาน**

#### **1. เพิ่มข้อมูลดิบ**
```bash
POST /web-scraping
{
  "url": "https://example.com/article",
  "canonical_url": "https://example.com/article",
  "title": "Article Title",
  "content": "Article content...",
  "source_name": "Example News",
  "source_url": "https://example.com",
  "hash": "hash123"
}
```

#### **2. ประมวลผล ETL**
```bash
POST /api/v2/process-scraping
{
  "scraping_ids": [1, 2, 3],
  "force_reprocess": false
}
```

#### **3. Upsert Article**
```bash
POST /api/v2/articles/upsert
{
  "url": "https://example.com/article",
  "canonical_url": "https://example.com/article",
  "title": "Article Title",
  "text": "Article content...",
  "topic": "Security",
  "impact_score": 85.0,
  "technologies": ["Apache", "MySQL"]
}
```

#### **4. ตรวจสอบ ETL Status**
```bash
GET /api/v2/etl/status
```

### 📊 **Monitoring & Debugging**

#### **ตรวจสอบการแม็ป**
```bash
GET /scrape-to-articles?mapping_status=mapped
GET /scrape-to-articles?status=pending
```

#### **ตรวจสอบสถานะ ETL**
```bash
GET /api/v2/etl/status
```

### ✅ **สถานะการทำงาน**

- ✅ **VIEW v_articles_enriched**: ใช้งานแล้วใน `/articles`
- ✅ **VIEW v_scrape_to_articles**: ใช้งานแล้วใน `/scrape-to-articles`
- ✅ **ตาราง web_scraping**: CRUD endpoints พร้อมใช้งาน
- ✅ **ETL Pipeline**: `/process-scraping` พร้อมใช้งาน
- ✅ **Upsert Functions**: SQL functions พร้อมใช้งาน
- ✅ **Extended API**: `/api/v2/*` endpoints พร้อมใช้งาน

### 🎉 **ผลลัพธ์**

ระบบหลังบ้านได้รับการปรับปรุงให้ทำงานตาม flow ที่กำหนดแล้ว:

1. **ประสิทธิภาพดีขึ้น**: ใช้ VIEW แทนการ join ตารางหลายตัว
2. **ETL Pipeline**: มีระบบประมวลผลข้อมูลดิบเป็นบทความ
3. **Monitoring**: มีระบบตรวจสอบการแม็ปและสถานะ ETL
4. **CRUD Operations**: มี API สำหรับจัดการข้อมูลทุกตาราง
5. **Error Handling**: มีระบบจัดการ error และสถานะการประมวลผล

ระบบพร้อมใช้งานตาม flow ที่คุณกำหนดแล้วครับ!
