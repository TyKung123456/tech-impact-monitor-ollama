from pydantic import BaseModel, Field
from typing import Any, List, Optional
from datetime import datetime

# Topic is now a free-form string to allow new categories without breaking validation
Topic = str

# ============================================================================
# Schemas สำหรับตาราง "เขียน/แก้ไข" (CRUD จริง)
# ============================================================================

class SourceIn(BaseModel):
    """Schema สำหรับสร้าง/แก้ไข sources"""
    name: str = Field(..., min_length=1, max_length=120)
    base_url: str = Field(..., max_length=255)
    enabled: bool = True

class SourceOut(BaseModel):
    """Schema สำหรับแสดงข้อมูล sources"""
    id: int
    name: str
    base_url: str
    enabled: bool
    created_at: datetime
    updated_at: datetime

class TechnologyIn(BaseModel):
    """Schema สำหรับสร้าง/แก้ไข technologies"""
    name: str = Field(..., min_length=1, max_length=120)
    aliases: str = ""
    eol_date: str = ""
    owner_vendor: str = ""
    description: str = ""
    category: str = ""

class TechnologyOut(BaseModel):
    """Schema สำหรับแสดงข้อมูล technologies"""
    id: int
    name: str
    aliases: str
    eol_date: str
    owner_vendor: str
    description: str
    category: str
    created_at: datetime
    updated_at: datetime

class ArticleIn(BaseModel):
    """Schema สำหรับสร้าง/แก้ไข articles"""
    url: str
    canonical_url: str
    title: str
    text: str
    published_at: datetime | None = None
    source_id: int | None = None
    topic: str = "Other"
    reason: str = ""
    impact_score: float = 0.0
    hash: str = ""

class ArticleOut(BaseModel):
    """Schema สำหรับแสดงข้อมูล articles"""
    id: int
    url: str
    canonical_url: str
    title: str
    text: str
    published_at: datetime | None = None
    topic: Topic
    reason: str
    impact_score: float
    hash: str
    source_id: int | None = None
    created_at: datetime
    updated_at: datetime

class ArticleTechIn(BaseModel):
    """Schema สำหรับสร้าง/แก้ไข article_tech_map"""
    article_id: int
    tech_id: int
    confidence: float = 1.0

class ArticleTechOut(BaseModel):
    """Schema สำหรับแสดงข้อมูล article_tech_map"""
    id: int
    article_id: int
    tech_id: int
    confidence: float
    created_at: datetime

# ============================================================================
# Schemas สำหรับตาราง "สเตจจิ้ง" (web_scraping)
# ============================================================================

class WebScrapingIn(BaseModel):
    """Schema สำหรับสร้าง web_scraping records"""
    url: str
    canonical_url: str
    title: str
    content: str
    published_at: datetime | None = None
    source_name: str
    source_url: str
    hash: str
    analysis: bool = False
    status: str = "pending"

class WebScrapingOut(BaseModel):
    """Schema สำหรับแสดงข้อมูล web_scraping"""
    id: int
    url: str
    canonical_url: str
    title: str
    content: str
    published_at: datetime | None = None
    source_name: str
    source_url: str
    hash: str
    analysis: bool
    status: str
    error_message: str | None = None
    created_at: datetime
    processed_at: datetime | None = None


class WebScrapingListResponse(BaseModel):
    """Response สำหรับการดึง web_scraping list"""
    total: int
    items: List[WebScrapingOut]

# ============================================================================
# Schemas สำหรับ VIEW (อ่านเป็นหลัก)
# ============================================================================

class TechnologyDetail(BaseModel):
    """Schema สำหรับข้อมูลเทคโนโลยีใน v_articles_enriched"""
    id: int
    name: str
    aliases: str
    owner_vendor: str
    description: str
    category: str
    confidence: float

class ArticleEnrichedOut(BaseModel):
    """Schema สำหรับ v_articles_enriched"""
    id: int
    url: str
    canonical_url: str
    title: str
    text: str
    published_at: datetime | None = None
    topic: str
    reason: str
    impact_score: float
    hash: str
    created_at: datetime
    updated_at: datetime
    
    # ข้อมูลแหล่งข่าว
    source_name: str
    source_base_url: str
    source_enabled: bool
    
    # เทคโนโลยีเป็น array
    technologies: List[str]
    
    # เทคโนโลยีพร้อมข้อมูลเพิ่มเติม
    technologies_detail: List[TechnologyDetail]
    
    # นับจำนวนเทคโนโลยี
    tech_count: int

class ScrapeToArticleOut(BaseModel):
    """Schema สำหรับ v_scrape_to_articles"""
    scraping_id: int
    scraping_url: str
    scraping_canonical_url: str
    scraping_title: str
    scraping_source: str
    scraping_status: str
    scraping_created_at: datetime
    scraping_processed_at: datetime | None = None
    scraping_error: str | None = None
    
    # ข้อมูลจาก articles (ถ้ามี)
    article_id: int | None = None
    article_title: str | None = None
    article_topic: str | None = None
    article_impact_score: float | None = None
    article_created_at: datetime | None = None
    
    # ข้อมูลจาก sources (ถ้ามี)
    source_name: str | None = None
    source_base_url: str | None = None
    source_enabled: bool | None = None
    
    # สถานะการแม็ป
    mapping_status: str
    match_type: str

# ============================================================================
# Schemas สำหรับ API Responses
# ============================================================================

class SearchResponse(BaseModel):
    """Response สำหรับการค้นหาบทความ"""
    total: int
    items: List[ArticleEnrichedOut]

class ScrapeToArticleResponse(BaseModel):
    """Response สำหรับการตรวจสอบการแม็ป scraping"""
    total: int
    items: List[ScrapeToArticleOut]

class EnqueueRequest(BaseModel):
    """Request สำหรับการเพิ่ม URLs เข้าคิว"""
    urls: List[str] = Field(default_factory=list)

class AnalysisRequest(BaseModel):
    """Request สำหรับการวิเคราะห์บทความ"""
    article_id: int | None = None
    url: str | None = None
    title: str | None = None
    text: str | None = None
    published_at: datetime | None = None
    source_id: int | None = None

class URLAnalysisRequest(BaseModel):
    """Request สำหรับการวิเคราะห์ URL ด้วย Ollama"""
    url: str = Field(..., description="URL to analyze")

class MatchedInternal(BaseModel):
    """Schema สำหรับเทคโนโลยีที่จับคู่ได้"""
    name: str
    matched_on: str
    matched_value: str
    owner: str | None = None
    aliases: List[str] = Field(default_factory=list)
    description: str | None = None
    category: str | None = None
    tags: List[str] = Field(default_factory=list)
    confidence: float | None = None

class AnalysisResult(BaseModel):
    """Response สำหรับการวิเคราะห์บทความ"""
    topic: str = "Other"
    impact_score: float = 0.0
    matched_internal: List[MatchedInternal] = Field(default_factory=list)
    notes: str | None = None
    impact_summary: str | None = None
    recommended_actions: List[str] = Field(default_factory=list)
    confidence: float | None = None
    raw: Any | None = None

# ============================================================================
# Schemas สำหรับการทำงานกับ ETL Pipeline
# ============================================================================

class ReanalyzeArticlesRequest(BaseModel):
    article_ids: List[int] | None = None
    limit: int | None = None
    force: bool = False
    prompt: str | None = None


class ReanalyzeArticlesResponse(BaseModel):
    selected: int
    processed: int
    matched: int
    updated: int
    skipped: int
    errors: List[str] = Field(default_factory=list)
    prompt: str | None = None


class ProcessScrapingRequest(BaseModel):
    """Request สำหรับการประมวลผล web_scraping records"""
    scraping_ids: List[int] = Field(default_factory=list)
    force_reprocess: bool = False

class ProcessScrapingResponse(BaseModel):
    """Response สำหรับการประมวลผล web_scraping records"""
    processed_count: int
    success_count: int
    failed_count: int
    errors: List[str] = Field(default_factory=list)

class UpsertArticleRequest(BaseModel):
    """Request สำหรับการ upsert article"""
    url: str
    canonical_url: str
    title: str
    text: str
    published_at: datetime | None = None
    topic: str = "Other"
    reason: str = ""
    impact_score: float = 0.0
    hash: str = ""
    source_id: int | None = None
    technologies: List[str] = Field(default_factory=list)

class UpsertArticleResponse(BaseModel):
    """Response สำหรับการ upsert article"""
    article_id: int
    created: bool
    technologies_added: int
