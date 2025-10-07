from sqlalchemy import Column, Integer, String, Text, DateTime, Float, ForeignKey, UniqueConstraint, Boolean, text
from sqlalchemy.orm import relationship, Mapped, mapped_column
from datetime import datetime
from .db import Base

# ============================================================================
# ตาราง "เขียน/แก้ไข" (CRUD จริง)
# ============================================================================

class Source(Base):
    """แค็ตตาล็อกแหล่งข่าว (ชื่อ, base_url, enabled)"""
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    base_url: Mapped[str] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    articles: Mapped[list["Article"]] = relationship("Article", back_populates="source_ref")

class Technology(Base):
    """แค็ตตาล็อกเทคโนโลยีองค์กร"""
    __tablename__ = "technologies"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    aliases: Mapped[str] = mapped_column(Text, default="")  # comma-separated
    eol_date: Mapped[str] = mapped_column(String(25), default="")  # ISO date or empty
    owner_vendor: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    article_techs: Mapped[list["ArticleTech"]] = relationship("ArticleTech", back_populates="technology")

class Article(Base):
    """เก็บข่าว/บทความที่ "ผ่านการวิเคราะห์แล้ว" """
    __tablename__ = "articles"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text, unique=True, index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    topic: Mapped[str] = mapped_column(String(40), index=True)
    reason: Mapped[str] = mapped_column(Text)
    impact_score: Mapped[float] = mapped_column(Float, default=0.0)
    hash: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    source_ref: Mapped["Source"] = relationship("Source", back_populates="articles")
    article_techs: Mapped[list["ArticleTech"]] = relationship("ArticleTech", back_populates="article", cascade="all, delete-orphan")

class ArticleTech(Base):
    """ตารางเชื่อม N:M ระหว่างบทความกับเทคโนโลยี"""
    __tablename__ = "article_tech_map"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"))
    tech_id: Mapped[int] = mapped_column(ForeignKey("technologies.id", ondelete="CASCADE"))
    confidence: Mapped[float] = mapped_column(Float, default=1.0)  # ความเชื่อมั่นในการจับคู่
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    article: Mapped["Article"] = relationship("Article", back_populates="article_techs")
    technology: Mapped["Technology"] = relationship("Technology", back_populates="article_techs")
    
    __table_args__ = (UniqueConstraint("article_id", "tech_id", name="uq_article_tech"),)

# ============================================================================
# ตาราง "สเตจจิ้ง" สำหรับรับดิบจากตัวครอว์เลอร์/ตัวดึง
# ============================================================================

class WebScraping(Base):
    """รับข้อมูลดิบจากการสแครป"""
    __tablename__ = "web_scraping"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(Text, index=True)
    canonical_url: Mapped[str] = mapped_column(Text, index=True)
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime, nullable=True, index=True)
    source_name: Mapped[str] = mapped_column(String(120), index=True)
    source_url: Mapped[str] = mapped_column(String(255))
    hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, processing, processed, failed
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    analysis: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text('false'))
    
    __table_args__ = (UniqueConstraint("canonical_url", name="uq_web_scraping_canonical"),)