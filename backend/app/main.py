from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text, MetaData, Table, select, desc, func, or_
from sqlalchemy.sql import quoted_name
from typing import List, Optional
from datetime import datetime
import time
import logging

from .settings import settings
from .db import Base, engine, get_db
from .models import Article, Technology, ArticleTech, WebScraping
from .schemas import ArticleIn, SearchResponse, ArticleOut, AnalysisResult, AnalysisRequest, URLAnalysisRequest
from .ai import (
    load_internal_systems,
    llm_classify_and_score,
    compare_internal,
    generate_impact_summary,
    calibrate_impact_score,
    get_internal_systems_prompt,
)
from .email_utils import build_high_impact_email, send_email_notification, extract_impacted_systems
from .api_extensions import router as api_extensions_router
from .workers.tasks import analyze_url_task, process_all_news_for_analysis_task # Import the new Celery task


app = FastAPI(title="Tech Impact Monitor API (Minimal)", version="2.0.0")

# In-memory cache for internal systems (best-effort)
_INTERNAL_ITEMS: List[dict] = []

# ----- CORS -----
origins = [o.strip() for o in str(settings.allowed_origins).split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins else ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API extensions without touching core endpoints
app.include_router(api_extensions_router)


# ------------------------------
# Utilities
# ------------------------------

def _wait_for_db(max_attempts: int = 30, delay_seconds: float = 1.0) -> None:
    """Block until DB becomes reachable or raise after retries."""
    for i in range(max_attempts):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as e:
            if i == 0:
                logging.warning(f"DB not ready, waiting... ({e})")
            time.sleep(delay_seconds)
    raise RuntimeError("Database not reachable after retries")


def _refresh_internal_items() -> None:
    global _INTERNAL_ITEMS
    _INTERNAL_ITEMS = load_internal_systems()


def _get_internal_items() -> List[dict]:
    if settings.internal_system_table and not _INTERNAL_ITEMS:
        _refresh_internal_items()
    return _INTERNAL_ITEMS or []


def _normalize_topic(val) -> str:
    """Normalize topic labels into a small set of canonical values."""
    if not val:
        return "Other"
    s = str(val).strip().lower()
    # direct matches
    if s in {"eol", "eos", "end-of-life", "end of life", "end_of_life"}:
        return "EOL/EOS"
    if s in {"security", "vuln", "vulnerability", "cve", "patch tuesday", "exploit"}:
        return "Security"
    if s in {"ownership", "acquisition", "acquire", "merger", "merge", "spin-off", "spinoff"}:
        return "Ownership"
    if s in {"policy", "regulation", "compliance", "law", "governance"}:
        return "Policy"
    # already allowed values
    if s in {"eol/eos", "security", "ownership", "policy", "other"}:
        return s.title() if s != "eol/eos" else "EOL/EOS"
    return "Other"


# ------------------------------
# Lifecycle
# ------------------------------
@app.on_event("startup")
def on_startup() -> None:
    _wait_for_db()
    Base.metadata.create_all(bind=engine)
    # Preload internal systems list (best-effort)
    _refresh_internal_items()


# ------------------------------
# Root/Health
# ------------------------------
@app.get("/")
def root():
    return {
        "status": "ok",
        "message": "Tech Impact Monitor API",
        "endpoints": ["/health", "/articles", "/analyze", "/docs"],
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}
    except Exception as e:
        return {"status": "degraded", "db": str(e)}


# ------------------------------
# Create minimal article
# ------------------------------
@app.post("/articles/simple")
def create_article_simple(item: ArticleIn, db: Session = Depends(get_db)):
    a = Article(
        url=item.url,
        canonical_url=item.url,
        source=item.source or "unknown",
        title=item.title,
        text=item.text,
        published_at=item.published_at or datetime.utcnow(),
        topic="Other",
        reason="manual",
        impact_score=0.0,
        hash="",
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return {"id": a.id}


# ------------------------------
# Articles listing (from view)
# ------------------------------
@app.get("/articles", response_model=SearchResponse)
def list_articles(
    db: Session = Depends(get_db),
    query: Optional[str] = None,
    technology: Optional[str] = None,
    category: Optional[str] = None,
    topic: Optional[str] = None,
    limit: int = 24,
    offset: int = 0,
    sort: str = "-published_at",
    impact_level: Optional[str] = None,
):
    """ดึงข้อมูลบทความจาก VIEW `v_articles_enriched` พร้อม hardening ให้ hash เป็นสตริงเสมอ­"""
    # Base SELECT from the view to avoid multi-join complexity in app code
    base_query = text(
        """
        SELECT 
            id, url, canonical_url, title, text, published_at,
            topic, reason, impact_score, hash, created_at, updated_at,
            source_name, source_base_url, source_enabled,
            technologies, technologies_detail, tech_count
        FROM v_articles_enriched
        """
    )

    # --- Build WHERE conditions safely ---
    conditions: List[str] = []
    params: dict = {}

    if topic:
        conditions.append("topic = :topic")
        params["topic"] = topic

    if query:
        conditions.append("(LOWER(title) LIKE :query OR LOWER(text) LIKE :query OR LOWER(reason) LIKE :query)")
        params["query"] = f"%{query.lower()}%"

    if technology:
        conditions.append(":tech_name = ANY(technologies)")
        params["tech_name"] = technology

    if category:
        conditions.append(
            """
            EXISTS (
                SELECT 1
                FROM jsonb_array_elements(COALESCE(technologies_detail::jsonb, '[]'::jsonb)) elem
                WHERE LOWER(elem->>'category') = LOWER(:category)
            )
            """.strip()
        )
        params["category"] = category

    level = (impact_level or "").strip().lower()
    if level in {"high", "medium", "low"}:
        if level == "high":
            conditions.append("impact_score >= 80")
        elif level == "medium":
            conditions.append("impact_score >= 50 AND impact_score < 80")
        else:
            conditions.append("impact_score < 50")

    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    # --- ORDER BY ---
    sort_value = (sort or "").lower()
    if sort_value in {"impact", "impact_desc"}:
        order_clause = " ORDER BY impact_score DESC NULLS LAST"
    elif sort_value == "impact_asc":
        order_clause = " ORDER BY impact_score ASC NULLS LAST"
    elif sort_value in {"-published_at", "published_desc"}:
        order_clause = " ORDER BY published_at DESC NULLS LAST"
    elif sort_value == "published_asc":
        order_clause = " ORDER BY published_at ASC NULLS LAST"
    else:
        order_clause = " ORDER BY created_at DESC"

    # --- Count ---
    total = db.execute(text(f"SELECT COUNT(*) FROM v_articles_enriched{where_clause}"), params).scalar()

    # --- Fetch rows ---
    data_query = text(f"{base_query}{where_clause}{order_clause} LIMIT :limit OFFSET :offset")
    params.update({"limit": limit, "offset": offset})
    rows = db.execute(data_query, params).fetchall()

    # --- Map rows to response dicts ---
    items: List[dict] = []
    for row in rows:
        # Parse technologies_detail JSON if present
        tech_details: List[dict] = []
        if row.technologies_detail:
            try:
                import json
                tech_details = json.loads(row.technologies_detail) if isinstance(row.technologies_detail, str) else row.technologies_detail
            except Exception:
                tech_details = []

        normalized_details = []
        for detail in tech_details or []:
            if not isinstance(detail, dict):
                continue
            normalized_details.append(
                {
                    "id": detail.get("id"),
                    "name": detail.get("name", ""),
                    "aliases": detail.get("aliases") or "",
                    "owner_vendor": detail.get("owner_vendor") or "",
                    "description": detail.get("description") or "",
                    "category": detail.get("category") or "",
                    "confidence": float(detail.get("confidence") or 0.0),
                }
            )

        tech_details = normalized_details

        items.append({
            "id": row.id,
            "url": row.url,
            "canonical_url": row.canonical_url,
            "title": row.title,
            "text": row.text,
            "published_at": row.published_at,
            "topic": _normalize_topic(row.topic),
            "reason": row.reason,
            "impact_score": row.impact_score,
            "hash": row.hash,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
            "source_name": row.source_name,
            "source_base_url": row.source_base_url,
            "source_enabled": row.source_enabled,
            "technologies": row.technologies or [],
            "technologies_detail": tech_details,
            "tech_count": row.tech_count or 0,
        })

    # --- HARDEN: ensure every item's `hash` is a string (fallback = sha1(url|title)) ---
    from hashlib import sha1

    def _ensure_hash_string(it: dict) -> dict:
        h = it.get("hash")
        if not h:
            base = f"{it.get('url','')}|{it.get('title','')}"
            h = sha1(base.encode("utf-8")).hexdigest()
        elif not isinstance(h, str):
            h = str(h)
        it["hash"] = h
        return it

    items = [_ensure_hash_string(it) for it in items]

    return SearchResponse(total=total, items=items)


# ------------------------------
# Scrape â†’ Articles mapping view (ETL diagnostics)
# ------------------------------
@app.get("/scrape-to-articles")
def list_scrape_to_articles(
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    mapping_status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    """ดึงข้อมูลจาก v_scrape_to_articles VIEW เพื่อตรวจสอบการแม็ป ETL"""

    base_query = text(
        """
        SELECT 
            scraping_id, scraping_url, scraping_canonical_url, scraping_title,
            scraping_source, scraping_status, scraping_created_at, scraping_processed_at, scraping_error,
            article_id, article_title, article_topic, article_impact_score, article_created_at,
            source_name, source_base_url, source_enabled,
            mapping_status, match_type
        FROM v_scrape_to_articles
        """
    )

    conditions: List[str] = []
    params: dict = {}

    if status:
        conditions.append("scraping_status = :status")
        params["status"] = status

    if mapping_status:
        conditions.append("mapping_status = :mapping_status")
        params["mapping_status"] = mapping_status

    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    order_clause = " ORDER BY scraping_created_at DESC"

    total = db.execute(text(f"SELECT COUNT(*) FROM v_scrape_to_articles{where_clause}"), params).scalar()

    data_query = text(f"{base_query}{where_clause}{order_clause} LIMIT :limit OFFSET :offset")
    params.update({"limit": limit, "offset": offset})

    rows = db.execute(data_query, params).fetchall()

    items: List[dict] = []
    for row in rows:
        items.append({
            "scraping_id": row.scraping_id,
            "scraping_url": row.scraping_url,
            "scraping_canonical_url": row.scraping_canonical_url,
            "scraping_title": row.scraping_title,
            "scraping_source": row.scraping_source,
            "scraping_status": row.scraping_status,
            "scraping_created_at": row.scraping_created_at,
            "scraping_processed_at": row.scraping_processed_at,
            "scraping_error": row.scraping_error,
            "article_id": row.article_id,
            "article_title": row.article_title,
            "article_topic": row.article_topic,
            "article_impact_score": row.article_impact_score,
            "article_created_at": row.article_created_at,
            "source_name": row.source_name,
            "source_base_url": row.source_base_url,
            "source_enabled": row.source_enabled,
            "mapping_status": row.mapping_status,
            "match_type": row.match_type,
        })

    return {"total": total, "items": items}


# ------------------------------
# Web-scraping raw table I/O
# ------------------------------
@app.post("/web-scraping")
def create_web_scraping(item: dict, db: Session = Depends(get_db)):
    """เพิ่มข้อมูลดิบจากการสแครปลงตาราง web_scraping"""

    result = db.execute(
        text(
            """
            INSERT INTO web_scraping (
                url, canonical_url, title, content, published_at,
                source_name, source_url, hash, analysis, status
            ) VALUES (
                :url, :canonical_url, :title, :content, :published_at,
                :source_name, :source_url, :hash, :analysis, :status
            )
            ON CONFLICT (canonical_url) DO UPDATE SET
                title = EXCLUDED.title,
                content = EXCLUDED.content,
                published_at = EXCLUDED.published_at,
                source_name = EXCLUDED.source_name,
                source_url = EXCLUDED.source_url,
                hash = EXCLUDED.hash,
                analysis = EXCLUDED.analysis,
                status = EXCLUDED.status,
                created_at = CURRENT_TIMESTAMP
            RETURNING id
            """
        ),
        {
            "url": item.get("url"),
            "canonical_url": item.get("canonical_url") or item.get("url"),
            "title": item.get("title"),
            "content": item.get("content"),
            "published_at": item.get("published_at"),
            "source_name": item.get("source_name"),
            "source_url": item.get("source_url"),
            "hash": item.get("hash"),
            "analysis": item.get("analysis", False),
            "status": item.get("status", "pending"),
        },
    )

    scraping_id = result.scalar()
    db.commit()
    return {"id": scraping_id, "status": "created"}


@app.get("/web-scraping")
def list_web_scraping(
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    """ดึงข้อมูลจากตาราง web_scraping"""

    conditions: List[str] = []
    params: dict = {}

    if status:
        conditions.append("status = :status")
        params["status"] = status

    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    total = db.execute(text(f"SELECT COUNT(*) FROM web_scraping{where_clause}"), params).scalar()

    data_query = text(
        f"""
        SELECT id, url, canonical_url, title, content, published_at,
               source_name, source_url, hash, analysis, status, error_message,
               created_at, processed_at
        FROM web_scraping{where_clause}
        ORDER BY created_at DESC
        LIMIT :limit OFFSET :offset
        """
    )
    params.update({"limit": limit, "offset": offset})

    rows = db.execute(data_query, params).fetchall()

    items: List[dict] = []
    for row in rows:
        items.append({
            "id": row.id,
            "url": row.url,
            "canonical_url": row.canonical_url,
            "title": row.title,
            "content": row.content,
            "published_at": row.published_at,
            "source_name": row.source_name,
            "source_url": row.source_url,
            "hash": row.hash,
            "analysis": row.analysis,
            "status": row.status,
            "error_message": row.error_message,
            "created_at": row.created_at,
            "processed_at": row.processed_at,
        })

    return {"total": total, "items": items}


# ------------------------------
# Fallback reader for legacy tables (kept)
# ------------------------------

def _list_articles_from_legacy_table(
    db: Session,
    table_name: str,
    query: Optional[str],
    technology: Optional[str],
    topic: Optional[str],
    limit: int,
    offset: int,
    sort: str,
):
    md = MetaData()
    tbl = Table(quoted_name(table_name, True), md, autoload_with=engine)

    cols = {c.name.lower(): c for c in tbl.columns}

    def pick(*names: str):
        for n in names:
            c = cols.get(n.lower())
            if c is not None:
                return c
        return None

    id_c = pick("id", "_id", "scrape_id", "article_id")
    url_c = pick("url", "link", "href", "scrape_url")
    canonical_c = pick("canonical_url", "canonical", "article_url")
    title_c = pick("title", "headline", "name", "scrape_title")
    text_c = pick("text", "content", "body", "summary", "description", "scrape_summary", "article_summary", "scrape_text", "article_text")
    topic_c = pick("topic", "category", "tag", "scrape_topic", "article_topic")
    reason_c = pick("reason", "summary", "description", "scrape_reason", "article_reason")
    impact_c = pick("impact_score", "impact", "score", "rank", "scrape_impact", "article_impact_score")
    date_c = pick("published_at", "published", "date", "created_at", "timestamp", "scrape_published_at", "article_published_at")
    source_c = pick("source", "site", "domain", "publisher", "scrape_source", "scrape_source_name", "scrape_source_id", "article_source")
    techs_c = pick("technologies", "tech", "tags", "scrape_technologies", "article_technologies")

    stmt = select(tbl)

    conditions = []
    if topic and topic_c is not None:
        conditions.append(topic_c == topic)
    if query:
        like = f"%{query.lower()}%"
        or_clauses = []
        if title_c is not None:
            or_clauses.append(func.lower(title_c).like(like))
        if text_c is not None:
            or_clauses.append(func.lower(text_c).like(like))
        if reason_c is not None and reason_c is not text_c:
            or_clauses.append(func.lower(reason_c).like(like))
        if or_clauses:
            conditions.append(or_(*or_clauses))
    if technology and techs_c is not None:
        conditions.append(func.lower(techs_c).like(f"%{technology.lower()}%"))
    if conditions:
        stmt = stmt.where(*conditions)

    if sort == "impact" and impact_c is not None:
        stmt = stmt.order_by(desc(impact_c))
    elif date_c is not None:
        stmt = stmt.order_by(desc(date_c))
    elif id_c is not None:
        stmt = stmt.order_by(desc(id_c))

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    stmt = stmt.offset(offset).limit(limit)
    rows = db.execute(stmt).fetchall()

    items: List[ArticleOut] = []
    for r in rows:
        m = r._mapping

        def get(col, default=None):
            return (m[col.key] if col is not None and col.key in m else default)

        raw_techs = get(techs_c, "") or ""
        if isinstance(raw_techs, str):
            tech_list = [t.strip() for t in raw_techs.split(",") if t.strip()]
        elif isinstance(raw_techs, list):
            tech_list = [str(t) for t in raw_techs]
        else:
            tech_list = []

        id_value = get(id_c, len(items) + 1)
        try:
            id_value = int(id_value)
        except (TypeError, ValueError):
            id_value = len(items) + 1

        try:
            canonical_col = canonical_c
        except NameError:
            canonical_col = None
        url_value = str(get(url_c, "")) if url_c is not None else ""
        if not url_value:
            url_value = str(get(canonical_col, "")) if canonical_col is not None else ""
        url_value = url_value or ""

        title_value = str(get(title_c, "")) if title_c is not None else ""

        reason_raw = get(reason_c, None) if reason_c is not None else None
        if reason_raw is not None:
            reason_value = str(reason_raw)
        else:
            text_raw = get(text_c, "") if text_c is not None else ""
            reason_value = (str(text_raw)[:200] or "") if text_raw is not None else ""

        topic_value = _normalize_topic(get(topic_c, "Other") if topic_c is not None else "Other")

        impact_raw = get(impact_c, 0.0)
        try:
            impact_value = float(impact_raw or 0.0)
        except (TypeError, ValueError):
            impact_value = 0.0

        published_value = get(date_c, None)

        source_raw = get(source_c, None) if source_c is not None else None
        source_value = str(source_raw) if source_raw is not None else None
        if source_value == "":
            source_value = None

        items.append(
            ArticleOut(
                id=id_value,
                url=url_value,
                title=title_value,
                topic=topic_value,
                reason=reason_value,
                technologies=tech_list,
                impact_score=impact_value,
                published_at=published_value,
                source=source_value,
            )
        )

    return SearchResponse(total=total, items=items)


# ------------------------------
# Analyze
# ------------------------------
@app.post("/analyze", response_model=AnalysisResult)
async def analyze(item: AnalysisRequest, db: Session = Depends(get_db)):
    title = (item.title or "").strip() if item.title else ""
    text_body = (item.text or "").strip() if item.text else ""
    analysis_url = (item.url or "").strip() if item.url else None

    if item.article_id:
        # Retain compatibility with existing clients that pass Article IDs,
        # while still allowing analysis from raw web scraping rows when needed.
        article = db.query(Article).filter(Article.id == item.article_id).first()
        scraped = None if article else db.query(WebScraping).filter(WebScraping.id == item.article_id).first()

        if not article and not scraped:
            raise HTTPException(status_code=404, detail="Article not found")

        if article:
            article_url = (article.canonical_url or article.url or "").strip()
            if article_url and not analysis_url:
                analysis_url = article_url
            if not title:
                title = (article.title or "").strip()
            if not text_body:
                text_body = ((article.text or "") or (article.reason or "")).strip()
        else:
            scraped_url = (scraped.canonical_url or scraped.url or "").strip()
            if scraped_url and not analysis_url:
                analysis_url = scraped_url
            if not title:
                title = (scraped.title or "").strip()
            if not text_body:
                text_body = (scraped.content or "").strip()

    if not title or not text_body:
        raise HTTPException(status_code=400, detail="title and text are required for analysis")

    topic, score, raw_classification = await llm_classify_and_score(title, text_body)

    internal_items = _get_internal_items()
    tech_stack_prompt = get_internal_systems_prompt(internal_items) if internal_items else None
    matches = compare_internal(f"{title}\n{text_body}", internal_items)

    summary, actions, severity, confidence, raw_summary = await generate_impact_summary(
        title=title,
        text=text_body,
        matches=matches,
        topic=topic,
        impact_score=score,
        internal_items=internal_items,
        tech_stack_prompt=tech_stack_prompt,
    )

    impacted_systems = extract_impacted_systems(matches)

    effective_score = calibrate_impact_score(
        llm_score=score,
        severity=severity,
        topic=topic,
        title=title,
        text=text_body,
        matches=matches,
    )

    if effective_score > 85 and impacted_systems:
        email_subject, email_body = build_high_impact_email(
            title=title,
            url=analysis_url,
            topic=topic,
            summary=summary,
            actions=actions or [],
            score=effective_score,
            impacted_systems=impacted_systems,
        )
        await send_email_notification(email_subject, email_body)

    raw_payload = {
        "classification": raw_classification,
        "summary": raw_summary,
        "classification_score": score,
        "summary_severity": severity,
    }

    return AnalysisResult(
        topic=topic,
        impact_score=effective_score,
        matched_internal=matches[:50],
        notes=summary,
        impact_summary=summary,
        recommended_actions=actions,
        confidence=confidence,
        raw=raw_payload,
    )


@app.post("/analyze-url")
async def analyze_url(request: URLAnalysisRequest):
    """
    Submit a URL for asynchronous analysis by Ollama.
    Returns a Celery task ID.
    """
    task = analyze_url_task.delay(request.url)
    return {"task_id": task.id, "status": "processing"}


@app.post("/api/v2/process-scraping/all-news")
async def process_all_news_for_analysis():
    """
    Trigger asynchronous AI analysis for all news articles in the database.
    Returns a Celery task ID.
    """
    task = process_all_news_for_analysis_task.delay()
    return {"task_id": task.id, "status": "processing"}




