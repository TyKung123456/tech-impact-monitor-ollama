"""
API Extensions for Tech Impact Monitor
API ?????????????????????????????? flow ????
"""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text, or_
from typing import Optional, List, Any
from pydantic import BaseModel
import asyncio
import logging
import hashlib
from datetime import datetime, timedelta, date

from .models import Article, Technology, ArticleTech
from .db import get_db, SessionLocal
from .ai import (
    llm_classify_and_score,
    compare_internal,
    generate_impact_summary,
    load_internal_systems,
    analyze_url_with_gemini,
    calibrate_impact_score,
    get_internal_systems_prompt,
)
from .email_utils import build_high_impact_email, send_email_notification, extract_impacted_systems
from .workers.logic.dedupe import canonicalize_url
from .settings import settings
from .schemas import (
    ProcessScrapingRequest,
    ProcessScrapingResponse,
    ReanalyzeArticlesRequest,
    ReanalyzeArticlesResponse,
    URLAnalysisRequest,
    WebScrapingListResponse,
    WebScrapingOut,
)

# ????? router ?????? API extensions
router = APIRouter(prefix="/api/v2", tags=["Extended API"])

logger = logging.getLogger(__name__)



def _get_internal_items():
    """Load internal technology inventory for comparison."""
    return load_internal_systems()



class EmailTestRequest(BaseModel):
    subject: str | None = None
    body: str | None = None
    title: str | None = None
    topic: str | None = None
    summary: str | None = None
    actions: List[str] | None = None
    url: str | None = None
    score: float | None = None
    impacted_systems: List[str] | None = None


@router.post("/email/test")
async def send_test_email(request: EmailTestRequest) -> dict[str, Any]:
    if not settings.email_enabled:
        return {"status": "disabled", "detail": "Email notifications are disabled in settings."}

    recipients = settings.email_recipient_list()

    missing_fields: list[str] = []
    if not settings.email_host:
        missing_fields.append("EMAIL_HOST")
    if not settings.email_username:
        missing_fields.append("EMAIL_USERNAME")
    if not settings.email_password:
        missing_fields.append("EMAIL_PASSWORD")
    if not recipients:
        missing_fields.append("EMAIL_RECIPIENTS")

    if missing_fields:
        return {"status": "invalid_configuration", "detail": f"Missing email settings: {', '.join(missing_fields)}"}

    actions = request.actions or ["This is a test email from Tech Impact Monitor."]
    subject = request.subject
    body = request.body
    score = request.score if request.score is not None else 90.0
    impacted = request.impacted_systems or ["Sample Internal Technology"]

    if not subject or not body:
        subject, body = build_high_impact_email(
            title=request.title or "Test High Impact Alert",
            url=request.url,
            topic=request.topic or "Test Topic",
            summary=request.summary or "This is a test notification from Tech Impact Monitor.",
            actions=actions,
            score=score,
            impacted_systems=impacted,
        )

    was_sent = await send_email_notification(subject, body)
    status = "sent" if was_sent else "failed"
    detail = "Test email sent successfully." if was_sent else "Attempted to send test email, but delivery could not be confirmed. Check logs and SMTP settings."

    return {
        "status": status,
        "detail": detail,
        "subject": subject,
        "body_preview": body[:200],
    }






ARTICLE_COLUMNS_CACHE: set[str] | None = None


def _get_article_columns(db: Session) -> set[str]:
    global ARTICLE_COLUMNS_CACHE
    if ARTICLE_COLUMNS_CACHE is not None:
        return ARTICLE_COLUMNS_CACHE

    try:
        schema = db.execute(text("SELECT current_schema()")).scalar()
    except Exception:
        schema = None

    params: dict[str, object] = {"table": "articles"}
    where_clause = "table_name = :table"
    if schema:
        params["schema"] = schema
        where_clause += " AND table_schema = :schema"

    rows = db.execute(
        text(f"SELECT column_name FROM information_schema.columns WHERE {where_clause}"),
        params,
    ).fetchall()

    columns: set[str] = set()
    for row in rows:
        if isinstance(row, tuple):
            columns.add(str(row[0]))
        else:
            columns.add(str(getattr(row, "column_name", "")))

    if not columns:
        columns = {col.name for col in Article.__table__.columns}

    ARTICLE_COLUMNS_CACHE = columns
    return ARTICLE_COLUMNS_CACHE



ARTICLE_TECH_COLUMNS_CACHE: set[str] | None = None


def _get_article_tech_columns(db: Session) -> set[str]:
    global ARTICLE_TECH_COLUMNS_CACHE
    if ARTICLE_TECH_COLUMNS_CACHE is not None:
        return ARTICLE_TECH_COLUMNS_CACHE

    try:
        schema = db.execute(text("SELECT current_schema()")).scalar()
    except Exception:
        schema = None

    params: dict[str, object] = {"table": "article_tech_map"}
    where_clause = "table_name = :table"
    if schema:
        params["schema"] = schema
        where_clause += " AND table_schema = :schema"

    rows = db.execute(
        text(f"SELECT column_name FROM information_schema.columns WHERE {where_clause}"),
        params,
    ).fetchall()

    columns: set[str] = set()
    for row in rows:
        if isinstance(row, tuple):
            columns.add(str(row[0]))
        else:
            columns.add(str(getattr(row, "column_name", "")))

    if not columns:
        columns = {col.name for col in ArticleTech.__table__.columns}

    ARTICLE_TECH_COLUMNS_CACHE = columns
    return ARTICLE_TECH_COLUMNS_CACHE


def _compose_reason(summary: str | None, actions: List[str] | None, matches: List[str] | None) -> str:
    parts: List[str] = []
    summary_text = str(summary).strip() if summary else ""
    if summary_text:
        parts.append(summary_text)
    match_items = [str(name).strip() for name in (matches or []) if str(name).strip()]
    if match_items:
        parts.append("Matched technologies: " + ", ".join(match_items))
    action_items = [str(action).strip() for action in (actions or []) if str(action).strip()]
    if action_items:
        parts.append("Recommended actions: " + "; ".join(action_items))
    if not parts:
        return "AI analysis completed."
    return " ".join(parts)


def _normalize_names(values: List[str] | None) -> List[str]:
    seen: set[str] = set()
    result: List[str] = []
    for value in values or []:
        name = str(value).strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(name)
    return result






def _persist_single_analysis(
    db: Session,
    *,
    url: str,
    title: str,
    raw_article: dict[str, Any] | None,
    analysis: dict[str, Any] | None,
) -> tuple[int | None, str | None]:
    if not raw_article or not analysis:
        return None, None

    text_body = str(raw_article.get("text") or "").strip()
    if not text_body:
        return None, None

    canonical_url = raw_article.get("canonical_url") or canonicalize_url(url)
    canonical_url = (canonical_url or url).strip() or url
    source_text = (raw_article.get("source") or canonical_url or "unknown").strip() or "unknown"

    try:
        impact_score = float(analysis.get("impact_score", 0.0))
    except (TypeError, ValueError):
        impact_score = 0.0
    impact_score = max(0.0, min(100.0, impact_score))

    topic = str(analysis.get("topic") or "Other").strip() or "Other"
    reason_text = _compose_reason(
        analysis.get("summary"),
        analysis.get("actions"),
        analysis.get("matched_technologies"),
    )

    hash_input = f"{canonical_url}|{title}".encode("utf-8", "ignore")
    hash_value = hashlib.sha256(hash_input).hexdigest()

    article_columns = _get_article_columns(db)

    row = db.execute(
        text("SELECT id FROM articles WHERE canonical_url = :canonical LIMIT 1"),
        {"canonical": canonical_url},
    ).fetchone()
    article_id: int | None = None
    if row is not None:
        if isinstance(row, tuple):
            article_id = row[0]
        else:
            article_id = getattr(row, "id", None)

    created = article_id is None

    published_at = raw_article.get("published_at")
    if isinstance(published_at, str) or not isinstance(published_at, datetime):
        published_at = datetime.utcnow()

    now = datetime.utcnow()

    payload: dict[str, Any] = {
        "url": url,
        "canonical_url": canonical_url,
        "title": title,
        "text": text_body,
        "published_at": published_at,
        "topic": topic,
        "reason": reason_text,
        "impact_score": impact_score,
        "hash": hash_value,
    }

    if "source" in article_columns:
        payload["source"] = source_text

    if article_id is not None:
        update_payload = {
            key: value
            for key, value in payload.items()
            if key in article_columns and key != "canonical_url"
        }
        if "updated_at" in article_columns:
            update_payload["updated_at"] = now
        update_payload["id"] = article_id
        set_clause = ", ".join(
            f"{column} = :{column}" for column in update_payload if column != "id"
        )
        if set_clause:
            db.execute(
                text(f"UPDATE articles SET {set_clause} WHERE id = :id"),
                update_payload,
            )
    else:
        insert_payload = {
            key: value for key, value in payload.items() if key in article_columns
        }
        if "created_at" in article_columns:
            insert_payload["created_at"] = now
        if "updated_at" in article_columns:
            insert_payload["updated_at"] = now
        if insert_payload:
            columns_sql = ", ".join(insert_payload.keys())
            values_sql = ", ".join(f":{column}" for column in insert_payload)
            returning_sql = " RETURNING id" if "id" in article_columns else ""
            result = db.execute(
                text(
                    f"INSERT INTO articles ({columns_sql}) VALUES ({values_sql}){returning_sql}"
                ),
                insert_payload,
            )
            if returning_sql:
                article_id = result.scalar()
        if article_id is None:
            row = db.execute(
                text("SELECT id FROM articles WHERE canonical_url = :canonical LIMIT 1"),
                {"canonical": canonical_url},
            ).fetchone()
            if row is not None:
                if isinstance(row, tuple):
                    article_id = row[0]
                else:
                    article_id = getattr(row, "id", None)
        if article_id is not None:
            created = True

    matched_names = _normalize_names(analysis.get("matched_technologies"))
    if article_id:
        mapping_columns = _get_article_tech_columns(db)
        if matched_names:
            existing_rows = db.execute(
                text(
                    """
                    SELECT atm.id, atm.tech_id, LOWER(t.name) AS tech_name_lower
                    FROM article_tech_map atm
                    JOIN technologies t ON atm.tech_id = t.id
                    WHERE atm.article_id = :article_id
                    """
                ),
                {"article_id": article_id},
            ).fetchall()
            existing_by_name: dict[str, object] = {}
            for existing in existing_rows:
                lower_name = getattr(existing, "tech_name_lower", None)
                if lower_name is None and isinstance(existing, tuple) and len(existing) > 2:
                    lower_name = str(existing[2]).lower()
                if not lower_name:
                    continue
                existing_by_name[lower_name] = existing

            target_lower: set[str] = set()
            confidence_raw = analysis.get("confidence")
            try:
                confidence_val = (
                    float(confidence_raw) if confidence_raw is not None else 0.75
                )
            except (TypeError, ValueError):
                confidence_val = 0.75

            for name in matched_names:
                lower_name = name.lower()
                target_lower.add(lower_name)
                tech_row = db.execute(
                    text("SELECT id FROM technologies WHERE LOWER(name) = :name"),
                    {"name": lower_name},
                ).fetchone()
                if not tech_row:
                    tech_row = db.execute(
                        text(
                            "INSERT INTO technologies (name, aliases) VALUES (:name, '') RETURNING id"
                        ),
                        {"name": name},
                    ).fetchone()
                tech_id = None
                if tech_row is not None:
                    if isinstance(tech_row, tuple):
                        tech_id = tech_row[0]
                    else:
                        tech_id = getattr(tech_row, "id", None)
                if not tech_id:
                    continue

                mapping = existing_by_name.get(lower_name)
                mapping_id = None
                if mapping is not None:
                    mapping_id = getattr(mapping, "id", None)
                    if mapping_id is None and isinstance(mapping, tuple):
                        mapping_id = mapping[0]

                if mapping_id and "confidence" in mapping_columns:
                    db.execute(
                        text(
                            "UPDATE article_tech_map SET confidence = :confidence WHERE id = :id"
                        ),
                        {"confidence": confidence_val, "id": mapping_id},
                    )
                elif mapping_id is None:
                    columns = ["article_id", "tech_id"]
                    values = [":article_id", ":tech_id"]
                    params = {"article_id": article_id, "tech_id": tech_id}
                    if "confidence" in mapping_columns:
                        columns.append("confidence")
                        values.append(":confidence")
                        params["confidence"] = confidence_val
                    insert_sql = f"INSERT INTO article_tech_map ({', '.join(columns)}) VALUES ({', '.join(values)})"
                    db.execute(text(insert_sql), params)

            for existing in existing_rows:
                mapping_id = getattr(existing, "id", None)
                if mapping_id is None and isinstance(existing, tuple):
                    mapping_id = existing[0]
                lower_name = getattr(existing, "tech_name_lower", None)
                if lower_name is None and isinstance(existing, tuple) and len(existing) > 2:
                    lower_name = str(existing[2]).lower()
                if mapping_id and lower_name and lower_name not in target_lower:
                    db.execute(
                        text("DELETE FROM article_tech_map WHERE id = :id"),
                        {"id": mapping_id},
                    )
        else:
            db.execute(
                text("DELETE FROM article_tech_map WHERE article_id = :article_id"),
                {"article_id": article_id},
            )

    db.commit()

    if not article_id:
        return None, "skipped"

    return article_id, ("created" if created else "updated")


@router.post("/articles/reanalyze", response_model=ReanalyzeArticlesResponse)
async def reanalyze_articles(
    request: ReanalyzeArticlesRequest,
    db: Session = Depends(get_db),
):
    """Run AI analysis across existing articles and persist impact reasons."""
    prompt_text = (request.prompt or "Analyze visible tech news for key impact and recommended actions.").strip()
    article_ids = request.article_ids or []

    internal_items = _get_internal_items()
    tech_stack_prompt = get_internal_systems_prompt(internal_items) if internal_items else None
    if not internal_items:
        return ReanalyzeArticlesResponse(
            selected=0,
            processed=0,
            matched=0,
            updated=0,
            skipped=0,
            errors=["No internal technologies available for comparison."],
            prompt=prompt_text,
        )

    query = db.query(Article).order_by(Article.published_at.desc())
    if article_ids:
        query = query.filter(Article.id.in_(article_ids))

    if not request.force:
        query = query.filter(or_(Article.reason == "", Article.reason.is_(None)))

    if request.limit and request.limit > 0 and not article_ids:
        query = query.limit(request.limit)

    articles = query.all()
    selected = len(articles)
    processed = 0
    matched_articles = 0
    updated = 0
    skipped = 0
    errors: List[str] = []

    for article in articles:
        processed += 1
        title = (article.title or "").strip()
        text_body = (article.text or "").strip()
        if not title or not text_body:
            skipped += 1
            continue

        try:
            topic, score, _ = await llm_classify_and_score(title, text_body)
            matches = compare_internal(f"{prompt_text}\n\n{title}\n{text_body}", internal_items)

            if not matches:
                if request.force and (article.reason or "").strip():
                    article.reason = ""
                    article.topic = topic
                    article.impact_score = score
                    db.add(article)
                    db.commit()
                else:
                    skipped += 1
                continue

            matched_articles += 1
            summary, actions, severity, _, _ = await generate_impact_summary(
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
                    url=(article.url or article.canonical_url or None),
                    topic=topic,
                    summary=summary,
                    actions=actions or [],
                    score=effective_score,
                    impacted_systems=impacted_systems,
                )
                await send_email_notification(email_subject, email_body)

            matched_names = [m.get("name") for m in matches if m.get("name")]
            reason_parts: List[str] = []
            if summary:
                reason_parts.append(summary)
            if matched_names:
                reason_parts.append("Matched technologies: " + ", ".join(matched_names))
            if actions:
                reason_parts.append("Recommended actions: " + "; ".join(actions))

            article.topic = topic
            article.impact_score = effective_score
            reason_text = " ".join(reason_parts).strip()
            if not reason_text and matched_names:
                reason_text = "Matched technologies: " + ", ".join(matched_names)
            article.reason = reason_text
            db.add(article)

            if matched_names:
                tech_rows = db.query(Technology).filter(Technology.name.in_(matched_names)).all()
                tech_map = {t.name.lower(): t.id for t in tech_rows}
                existing_map = {mapping.tech_id: mapping for mapping in article.article_techs}
                target_ids: set[int] = set()
                for match in matches:
                    name = match.get("name")
                    if not name:
                        continue
                    tech_id = tech_map.get(name.lower())
                    if not tech_id:
                        continue
                    target_ids.add(tech_id)
                    confidence_val = match.get("confidence") or 0.7
                    mapping = existing_map.get(tech_id)
                    if mapping:
                        mapping.confidence = confidence_val
                    else:
                        db.add(ArticleTech(article_id=article.id, tech_id=tech_id, confidence=confidence_val))
                if request.force:
                    for tech_id, mapping in list(existing_map.items()):
                        if tech_id not in target_ids:
                            db.delete(mapping)

            db.commit()
            updated += 1
            await asyncio.sleep(0)

        except Exception as exc:
            db.rollback()
            errors.append(f"article {article.id}: {exc}")

    return ReanalyzeArticlesResponse(
        selected=selected,
        processed=processed,
        matched=matched_articles,
        updated=updated,
        skipped=skipped,
        errors=errors,
        prompt=prompt_text,
    )



@router.post("/articles/analyze_url")
async def analyze_single_url(request: URLAnalysisRequest, db: Session = Depends(get_db)):
    """Analyze a single URL using the Gemini provider and persist the results."""
    url = (request.url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    result = await analyze_url_with_gemini(url)
    raw_article = result.pop("raw_article", None)

    if result.get("status") == "success":
        try:
            article_id, status = _persist_single_analysis(
                db,
                url=url,
                title=result.get("title") or url,
                raw_article=raw_article,
                analysis=result.get("analysis"),
            )
        except Exception as exc:
            db.rollback()
            logger.exception("Failed to persist single URL analysis for %s", url)
            result["persistence_error"] = str(exc)
        else:
            if article_id:
                result["article_id"] = article_id
            if status:
                result["persistence_status"] = status
            elif not article_id:
                result.setdefault("persistence_status", "skipped")

    return result

@router.get("/web-scraping", response_model=WebScrapingListResponse)
def list_web_scraping(
    db: Session = Depends(get_db),
    status: Optional[str] = None,
    analysis: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
):

    conditions: list[str] = []
    params: dict[str, object] = {}

    if status:
        conditions.append("status = :status")
        params["status"] = status
    if analysis is not None:
        conditions.append("analysis = :analysis")
        params["analysis"] = analysis
    if search:
        params["search"] = f"%{search.lower()}%"
        conditions.append("(LOWER(title) LIKE :search OR LOWER(content) LIKE :search)")

    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

    count_query = text(f"SELECT COUNT(*) FROM web_scraping{where_clause}")
    total = db.execute(count_query, params).scalar() or 0

    data_query = text(
        f"""
        SELECT id, url, canonical_url, title, content, published_at,
               source_name, source_url, hash, analysis, status,
               error_message, created_at, processed_at
        FROM web_scraping{where_clause}
        ORDER BY created_at DESC
        LIMIT :limit OFFSET :offset
        """
    )
    data_params = dict(params)
    data_params.update({"limit": limit, "offset": offset})

    rows = db.execute(data_query, data_params).fetchall()

    items: list[WebScrapingOut] = []
    for row in rows:
        items.append(
            WebScrapingOut(
                id=row.id,
                url=row.url,
                canonical_url=row.canonical_url,
                title=row.title,
                content=row.content,
                published_at=row.published_at,
                source_name=row.source_name,
                source_url=row.source_url,
                hash=row.hash,
                analysis=bool(row.analysis),
                status=row.status,
                error_message=row.error_message,
                created_at=row.created_at,
                processed_at=row.processed_at,
            )
        )

    return WebScrapingListResponse(total=total, items=items)


IMPACT_REASON_THRESHOLD = 60.0


async def process_scraping_ids(scraping_ids: list[int], force_reprocess: bool = False) -> dict:
    """Helper ?????????????? scraping IDs ??????? DB session ???.
    ????????????????????????? (???? ??????????????? web_scraping ????)"""
    db: Session = SessionLocal()
    try:
        return await _process_scraping_impl(db, scraping_ids=scraping_ids, force_reprocess=force_reprocess)
    finally:
        db.close()


    """????????????????????? ??????????????????? endpoint."""
    if not scraping_ids:
        # ???????????????????????????????????
        where_clause = " WHERE analysis = false" if not force_reprocess else ""
    else:
        # ????????????? IDs ???????
        ids_str = ",".join(map(str, scraping_ids))
        where_clause = f" WHERE id IN ({ids_str})"
        if not force_reprocess:
            where_clause += " AND analysis = false"

    scraping_query = text(f"""
        SELECT id, url, canonical_url, title, content, published_at,
               source_name, source_url, hash
        FROM web_scraping{where_clause}
        ORDER BY created_at ASC
    """)

    rows = db.execute(scraping_query).fetchall()
    internal_items = _get_internal_items()
    tech_stack_prompt = get_internal_systems_prompt(internal_items) if internal_items else None


    processed_count = 0
    success_count = 0
    failed_count = 0
    errors: list[str] = []

    for row in rows:
        processed_count += 1
        try:
            # mark processing
            db.execute(text("""
                UPDATE web_scraping 
                SET status = 'processing', processed_at = CURRENT_TIMESTAMP, analysis = false
                WHERE id = :id
            """), {"id": row.id})

            raw_title = (row.title or "").strip()
            safe_title = raw_title if raw_title else (row.url or f"Scraped news #{row.id}")
            raw_content = row.content or ""
            safe_text = raw_content.strip() or safe_title

            # AI classify
            topic, score, raw_classification = await llm_classify_and_score(safe_title, safe_text)

            # Internal matches
            matches = compare_internal(f"{safe_title}\n{safe_text}", internal_items)

            # Impact summary
            summary, actions, severity, _, _ = await generate_impact_summary(
                title=safe_title,
                text=safe_text,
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
                title=safe_title,
                text=safe_text,
                matches=matches,
            )

            if effective_score > 85 and impacted_systems:
                email_subject, email_body = build_high_impact_email(
                    title=safe_title,
                    url=(row.url or row.canonical_url or None),
                    topic=topic,
                    summary=summary,
                    actions=actions or [],
                    score=effective_score,
                    impacted_systems=impacted_systems,
                )
                await send_email_notification(email_subject, email_body)

            matched_names = [m.get("name") for m in matches if m.get("name")]
            reason_parts: List[str] = []
            if summary:
                reason_parts.append(summary)
            if matched_names:
                reason_parts.append("Matched technologies: " + ", ".join(matched_names))
            if actions:
                reason_parts.append("Recommended actions: " + "; ".join(actions))
            reason_text = " ".join(reason_parts).strip()
            if not reason_text and summary:
                reason_text = summary
            if not reason_text and matched_names:
                reason_text = "Matched technologies: " + ", ".join(matched_names)
            if not reason_text:
                reason_text = "AI analysis completed without additional notes."

            # source_id
            source_name = (row.source_name or "").strip()
            if source_name:
                source_id = db.execute(text("SELECT id FROM sources WHERE name = :name"), {"name": source_name}).scalar()
                if not source_id:
                    base_url = (row.source_url or row.url or "").strip() or source_name
                    source_id = db.execute(text("""
                        INSERT INTO sources (name, base_url, enabled)
                        VALUES (:name, :base_url, true)
                        ON CONFLICT (name) DO UPDATE
                            SET base_url = EXCLUDED.base_url,
                                updated_at = CURRENT_TIMESTAMP,
                                enabled = true
                        RETURNING id
                    """), {"name": source_name, "base_url": base_url}).scalar()

            canonical_raw = (row.canonical_url or "").strip()
            canonical_url = canonical_raw or (row.url or "").strip()
            if not canonical_url:
                canonical_url = f"web-scraping://{row.hash or row.id}"

            source_text = source_name or (row.source_url or row.url or "unknown")

            db.execute(text("""
                INSERT INTO articles (
                    url, canonical_url, source, title, text, published_at,
                    topic, reason, impact_score, hash, source_id
                ) VALUES (
                    :url, :canonical_url, :source, :title, :text, :published_at,
                    :topic, :reason, :impact_score, :hash, :source_id
                )
                ON CONFLICT (canonical_url) DO UPDATE SET
                    url = EXCLUDED.url,
                    source = EXCLUDED.source,
                    title = EXCLUDED.title,
                    text = EXCLUDED.text,
                    published_at = EXCLUDED.published_at,
                    topic = EXCLUDED.topic,
                    reason = EXCLUDED.reason,
                    impact_score = EXCLUDED.impact_score,
                    hash = EXCLUDED.hash,
                    source_id = EXCLUDED.source_id
            """), {
                "url": row.url or canonical_url,
                "canonical_url": canonical_url,
                "source": source_text,
                "title": safe_title,
                "text": safe_text,
                "published_at": row.published_at,
                "topic": topic,
                "reason": reason_text,
                "impact_score": effective_score,
                "hash": row.hash,
                "source_id": source_id,
            })

            db.execute(text("""
                UPDATE web_scraping 
                SET status = 'processed', processed_at = CURRENT_TIMESTAMP, analysis = true, error_message = NULL
                WHERE id = :id
            """), {"id": row.id})

            db.commit()
            success_count += 1
        except Exception as e:
            db.rollback()
            error_text = str(e)[:1000]
            db.execute(text("""
                UPDATE web_scraping 
                SET status = 'failed', error_message = :error, processed_at = CURRENT_TIMESTAMP, analysis = false
                WHERE id = :id
            """), {"id": row.id, "error": error_text})
            db.commit()
            failed_count += 1
            errors.append(f"ID {row.id}: {error_text}")
    return {
        "processed_count": processed_count,
        "success_count": success_count,
        "failed_count": failed_count,
        "errors": errors,
    }


@router.post("/articles/upsert")
def upsert_article(
    item: dict,
    db: Session = Depends(get_db)
):
    """Upsert article ??????????????????????????????"""
    
    # ??????????? SQL upsert_article
    result = db.execute(text("""
        SELECT upsert_article(
            :url, :canonical_url, :title, :text, :published_at,
            :topic, :reason, :impact_score, :hash, :source_id
        )
    """), {
        "url": item.get("url"),
        "canonical_url": item.get("canonical_url"),
        "title": item.get("title"),
        "text": item.get("text"),
        "published_at": item.get("published_at"),
        "topic": item.get("topic", "Other"),
        "reason": item.get("reason", ""),
        "impact_score": item.get("impact_score", 0.0),
        "hash": item.get("hash", ""),
        "source_id": item.get("source_id")
    })
    
    article_id = result.scalar()
    
    # ???????????????????????????
    technologies_added = 0
    technologies = item.get("technologies", [])
    
    for tech_name in technologies:
        if tech_name.strip():
            try:
                db.execute(text("""
                    SELECT add_technology_to_article(:article_id, :tech_name, :confidence)
                """), {
                    "article_id": article_id,
                    "tech_name": tech_name.strip(),
                    "confidence": 1.0
                })
                technologies_added += 1
            except Exception as e:
                print(f"Error adding technology {tech_name}: {e}")
    
    db.commit()
    
    return {
        "article_id": article_id,
        "created": True,
        "technologies_added": technologies_added
    }


@router.post("/process-scraping", response_model=ProcessScrapingResponse)
async def process_scraping(
    db: Session = Depends(get_db)
):
    """Trigger AI analysis for provided web_scraping rows or pending ones."""
    payload = request or ProcessScrapingRequest()
    return await _process_scraping_impl(
        db,
        scraping_ids=scraping_ids,
        force_reprocess=payload.force_reprocess,
    )


@router.post("/process-scraping/all", response_model=ProcessScrapingResponse)
async def process_all_scraping(
    db: Session = Depends(get_db)
):
    """Process every entry in web_scraping and persist AI analysis."""
    payload = request or ProcessScrapingRequest()
    force_reprocess = payload.force_reprocess if request else True
    return await _process_scraping_impl(
        db,
        scraping_ids=None,
        force_reprocess=force_reprocess,
    )



@router.get("/dashboard/trends")
def get_dashboard_trends(
    db: Session = Depends(get_db),
    days: int = 14,
    top_limit: int = 5,
    high_threshold: float = 70.0,
):
    """Return aggregated daily trends and top internal software comparisons."""
    days = max(1, min(days, 90))
    top_limit = max(1, min(top_limit, 15))

    today = datetime.utcnow().date()
    end_date = today
    start_date = today - timedelta(days=days - 1)

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "high_threshold": high_threshold,
    }

    daily_rows = db.execute(
        text(
            """
            SELECT
                DATE_TRUNC('day', published_at)::date AS day,
                COUNT(*) AS total_articles,
                COUNT(*) FILTER (WHERE impact_score >= :high_threshold) AS high_impact_articles,
                AVG(impact_score) AS avg_impact_score
            FROM articles
            WHERE published_at IS NOT NULL
              AND published_at::date BETWEEN :start_date AND :end_date
            GROUP BY day
            ORDER BY day
            """
        ),
        params,
    ).fetchall()

    daily_metrics: list[dict[str, object]] = []
    overall_total = 0
    overall_high = 0
    weighted_sum = 0.0

    for row in daily_rows:
        day = getattr(row, "day", None) or (row[0] if row else None)
        total_articles = int(getattr(row, "total_articles", 0))
        high_articles = int(getattr(row, "high_impact_articles", 0))
        avg_score_raw = getattr(row, "avg_impact_score", 0.0)
        avg_score = float(avg_score_raw or 0.0)

        daily_metrics.append(
            {
                "date": (day.isoformat() if isinstance(day, date) else str(day)),
                "total_articles": total_articles,
                "high_impact_articles": high_articles,
                "avg_impact_score": round(avg_score, 2),
            }
        )

        overall_total += total_articles
        overall_high += high_articles
        weighted_sum += avg_score * total_articles

    overall_average = round(weighted_sum / overall_total, 2) if overall_total else 0.0

    top_rows = db.execute(
        text(
            """
            SELECT
                t.name AS tech_name,
                COUNT(*) AS total_mentions,
                COUNT(*) FILTER (WHERE a.impact_score >= :high_threshold) AS high_impact_mentions
            FROM article_tech_map atm
            JOIN articles a ON atm.article_id = a.id
            JOIN technologies t ON atm.tech_id = t.id
            WHERE a.published_at IS NOT NULL
              AND a.published_at::date BETWEEN :start_date AND :end_date
            GROUP BY t.name
            ORDER BY total_mentions DESC
            LIMIT :limit
            """
        ),
        {**params, "limit": top_limit},
    ).fetchall()

    technology_trends: list[dict[str, object]] = []

    for row in top_rows:
        tech_name = getattr(row, "tech_name", None) or (row[0] if row else None)
        if not tech_name:
            continue

        total_mentions = int(getattr(row, "total_mentions", 0))
        high_mentions = int(getattr(row, "high_impact_mentions", 0))

        breakdown_rows = db.execute(
            text(
                """
                SELECT
                    DATE_TRUNC('day', a.published_at)::date AS day,
                    COUNT(*) AS mentions
                FROM article_tech_map atm
                JOIN articles a ON atm.article_id = a.id
                JOIN technologies t ON atm.tech_id = t.id
                WHERE a.published_at IS NOT NULL
                  AND a.published_at::date BETWEEN :start_date AND :end_date
                  AND t.name = :tech_name
                GROUP BY day
                ORDER BY day
                """
            ),
            {"start_date": start_date, "end_date": end_date, "tech_name": tech_name},
        ).fetchall()

        daily_counts: list[dict[str, object]] = []
        for breakdown in breakdown_rows:
            bday = getattr(breakdown, "day", None) or (breakdown[0] if breakdown else None)
            mentions = int(getattr(breakdown, "mentions", 0))
            daily_counts.append(
                {
                    "date": (bday.isoformat() if isinstance(bday, date) else str(bday)),
                    "count": mentions,
                }
            )

        technology_trends.append(
            {
                "name": tech_name,
                "total_mentions": total_mentions,
                "high_impact_mentions": high_mentions,
                "daily_counts": daily_counts,
            }
        )

    return {
        "range_start": start_date.isoformat(),
        "range_end": end_date.isoformat(),
        "days": days,
        "high_threshold": high_threshold,
        "totals": {
            "articles": overall_total,
            "high_impact": overall_high,
            "average_impact": overall_average,
        },
        "daily_metrics": daily_metrics,
        "top_technologies": technology_trends,
    }


@router.get("/internal-systems")
def list_internal_systems(
    search: str | None = None,
    category: str | None = None,
    limit: int = 500,
) -> dict[str, object]:
    """Return the internal technology catalog for dashboard views."""
    items = _get_internal_items() or []
    normalized_limit = max(1, min(limit, 1000))

    search_lower = search.lower().strip() if isinstance(search, str) else None
    category_lower = category.lower().strip() if isinstance(category, str) else None

    filtered: list[dict[str, object]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue

        name = str(raw.get("name", "")).strip()
        if not name:
            continue

        owner_value = raw.get("owner")
        owner = str(owner_value).strip() if isinstance(owner_value, str) else owner_value

        description_value = raw.get("description")
        description = (
            str(description_value).strip() if isinstance(description_value, str) else description_value
        )

        category_value = raw.get("category")
        category_text = (
            str(category_value).strip() if isinstance(category_value, str) else category_value
        )

        aliases_raw = raw.get("aliases") or []
        aliases = [str(alias).strip() for alias in aliases_raw if str(alias).strip()]

        tags_raw = raw.get("tags") or []
        tags = [str(tag).strip() for tag in tags_raw if str(tag).strip()]

        if category_lower and str(category_text or "").lower() != category_lower:
            continue

        if search_lower:
            haystacks = [
                name.lower(),
                str(category_text or "").lower(),
                str(owner or "").lower(),
                str(description or "").lower() if isinstance(description, str) else "",
                " ".join(aliases).lower(),
                " ".join(tags).lower(),
            ]
            if not any(search_lower in value for value in haystacks if value):
                continue

        filtered.append(
            {
                "name": name,
                "owner": owner,
                "description": description,
                "category": category_text,
                "tags": tags,
                "aliases": aliases,
            }
        )

    filtered.sort(key=lambda item: item["name"].lower())
    visible = filtered[:normalized_limit]

    return {
        "total": len(filtered),
        "items": visible,
    }


@router.get("/sources")
def list_sources(
    db: Session = Depends(get_db),
    enabled_only: bool = True,
    limit: int = 100,
    offset: int = 0,
):
    """????????? sources"""
    

    where_clause = " WHERE enabled = true" if enabled_only else ""
    
    # ???????????????
    count_query = text(f"SELECT COUNT(*) FROM sources{where_clause}")
    total = db.execute(count_query).scalar()
    
    # ?????????
    data_query = text(f"""
        SELECT id, name, base_url, enabled, created_at, updated_at
        FROM sources{where_clause}
        ORDER BY name ASC
        LIMIT :limit OFFSET :offset
    """)
    
    rows = db.execute(data_query, {"limit": limit, "offset": offset}).fetchall()
    
    items = []
    for row in rows:
        items.append({
            "id": row.id,
            "name": row.name,
            "base_url": row.base_url,
            "enabled": row.enabled,
            "created_at": row.created_at,
            "updated_at": row.updated_at
        })
    
    return {
        "total": total,
        "items": items
    }


@router.post("/sources")
def create_source(
    item: dict,
    db: Session = Depends(get_db)
):
    """????? source ????"""
    
    result = db.execute(text("""
        INSERT INTO sources (name, base_url, enabled)
        VALUES (:name, :base_url, :enabled)
        ON CONFLICT (name) DO UPDATE SET
            base_url = EXCLUDED.base_url,
            enabled = EXCLUDED.enabled,
            updated_at = CURRENT_TIMESTAMP
        RETURNING id
    """), {
        "name": item.get("name"),
        "base_url": item.get("base_url"),
        "enabled": item.get("enabled", True)
    })
    
    source_id = result.scalar()
    db.commit()
    
    return {"id": source_id, "status": "created"}


@router.get("/technologies")
def list_technologies(
    db: Session = Depends(get_db),
    limit: int = 100,
    offset: int = 0,
):
    """????????? technologies"""
    
    conditions = []
    params = {}
    
    if category:
        conditions.append("category = :category")
        params["category"] = category
    
    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    
    # ???????????????
    count_query = text(f"SELECT COUNT(*) FROM technologies{where_clause}")
    total = db.execute(count_query, params).scalar()
    
    # ?????????
    data_query = text(f"""
        SELECT id, name, aliases, eol_date, owner_vendor, description, category, created_at, updated_at
        FROM technologies{where_clause}
        ORDER BY name ASC
        LIMIT :limit OFFSET :offset
    """)
    params.update({"limit": limit, "offset": offset})
    
    rows = db.execute(data_query, params).fetchall()
    
    items = []
    for row in rows:
        items.append({
            "id": row.id,
            "name": row.name,
            "aliases": row.aliases,
            "eol_date": row.eol_date,
            "owner_vendor": row.owner_vendor,
            "description": row.description,
            "category": row.category,
            "created_at": row.created_at,
            "updated_at": row.updated_at
        })
    
    return {
        "total": total,
        "items": items
    }


@router.post("/technologies")
def create_technology(
    item: dict,
    db: Session = Depends(get_db)
):
    """????? technology ????"""
    
    result = db.execute(text("""
        INSERT INTO technologies (name, aliases, eol_date, owner_vendor, description, category)
        VALUES (:name, :aliases, :eol_date, :owner_vendor, :description, :category)
        ON CONFLICT (name) DO UPDATE SET
            aliases = EXCLUDED.aliases,
            eol_date = EXCLUDED.eol_date,
            owner_vendor = EXCLUDED.owner_vendor,
            description = EXCLUDED.description,
            category = EXCLUDED.category,
            updated_at = CURRENT_TIMESTAMP
        RETURNING id
    """), {
        "name": item.get("name"),
        "aliases": item.get("aliases", ""),
        "eol_date": item.get("eol_date", ""),
        "owner_vendor": item.get("owner_vendor", ""),
        "description": item.get("description", ""),
        "category": item.get("category", "")
    })
    
    tech_id = result.scalar()
    db.commit()
    
    return {"id": tech_id, "status": "created"}


@router.get("/etl/status")
def get_etl_status(
    db: Session = Depends(get_db)
):
    """???????? ETL pipeline"""
    
    # ????? web_scraping
    scraping_stats = db.execute(text("""
        SELECT 
            status,
            COUNT(*) as count
        FROM web_scraping
        GROUP BY status
    """)).fetchall()

    analysis_stats = db.execute(text("""
        SELECT
            analysis,
            COUNT(*) as count
        FROM web_scraping
        GROUP BY analysis
    """)).fetchall()

    analysis_summary = {
        "analyzed": sum(row.count for row in analysis_stats if bool(row.analysis)),
        "pending": sum(row.count for row in analysis_stats if not bool(row.analysis)),
    }
    analysis_summary["total"] = analysis_summary["analyzed"] + analysis_summary["pending"]

    # ????? articles
    article_stats = db.execute(text("""
        SELECT 
            COUNT(*) as total_articles,
            COUNT(DISTINCT source_id) as sources_used,
            AVG(impact_score) as avg_impact_score
        FROM articles
    """)).fetchone()
    
    # ????? technologies
    tech_stats = db.execute(text("""
        SELECT 
            COUNT(*) as total_technologies,
            COUNT(DISTINCT category) as categories
        FROM technologies
    """)).fetchone()
    
    # ????? article_tech_map
    mapping_stats = db.execute(text("""
        SELECT 
            COUNT(*) as total_mappings,
            AVG(confidence) as avg_confidence
        FROM article_tech_map
    """)).fetchone()
    
    return {
        "web_scraping": {row.status: row.count for row in scraping_stats},
        "web_scraping_analysis": analysis_summary,
        "articles": {
            "total": article_stats.total_articles,
            "sources_used": article_stats.sources_used,
            "avg_impact_score": float(article_stats.avg_impact_score or 0)
        },
        "technologies": {
            "total": tech_stats.total_technologies,
            "categories": tech_stats.categories
        },
        "mappings": {
            "total": mapping_stats.total_mappings,
            "avg_confidence": float(mapping_stats.avg_confidence or 0)
        }
    }
















