from celery import Celery
from sqlalchemy.orm import Session
from datetime import datetime
import hashlib
from app.db import SessionLocal
from sqlalchemy import text
from app.models import Article, Technology, ArticleTech
from app.workers.scraping.fetcher import fetch_html
from app.workers.scraping.extract import extract_article
import asyncio
from app.workers.logic.classify import classify_article
from app.workers.logic.dedupe import canonicalize_url
from app.email_utils import build_high_impact_email, send_email_notification, extract_impacted_systems
from app.ai import (
    analyze_url_with_ollama,
    llm_classify_and_score,
    compare_internal,
    generate_impact_summary,
    load_internal_systems,
    calibrate_impact_score,
    get_internal_systems_prompt,
)

celery = Celery(__name__)
celery.config_from_object("celeryconfig")

@celery.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 5})
def process_url(self, url: str):
    html = fetch_html(url)
    art = extract_article(url, html)
    return process_article_record(art).get()


@celery.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 5})
def analyze_url_task(self, url: str):
    """Celery task to analyze a URL using Ollama."""
    result = asyncio.run(analyze_url_with_ollama(url))
    # In a real application, you might store this result in a database
    # or send it to another service. For now, we just return it.
    return result


@celery.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 5})
def process_all_news_for_analysis_task(self):
    """
    Celery task to trigger AI analysis for all pending web_scraping records and persist the results.
    """
    db: Session = SessionLocal()
    processed_count = 0
    success_count = 0
    failed_count = 0
    errors: list[str] = []
    internal_systems = load_internal_systems()
    tech_stack_prompt = get_internal_systems_prompt(internal_systems) if internal_systems else None

    try:
        rows = db.execute(
            text(
                """
                SELECT id, url, canonical_url, title, content, published_at,
                       source_name, source_url, hash
                FROM web_scraping
                WHERE analysis = false
                ORDER BY created_at ASC
                """
            )
        ).fetchall()

        for row in rows:
            processed_count += 1
            scraping_id = row.id
            try:
                db.execute(
                    text(
                        """
                        UPDATE web_scraping
                        SET status = 'processing',
                            processed_at = CURRENT_TIMESTAMP,
                            analysis = false
                        WHERE id = :id
                        """
                    ),
                    {"id": scraping_id},
                )
                db.commit()

                raw_title = (row.title or "").strip()
                safe_title = raw_title if raw_title else (row.url or f"Scraped news #{scraping_id}")
                raw_content = row.content or ""
                safe_text = raw_content.strip() or safe_title

                topic, score, _classification_meta = asyncio.run(
                    llm_classify_and_score(safe_title, safe_text)
                )

                matches = compare_internal(f"{safe_title}\n{safe_text}", internal_systems)

                summary, actions, severity, _confidence, _summary_meta = asyncio.run(
                    generate_impact_summary(
                        title=safe_title,
                        text=safe_text,
                        matches=matches,
                        topic=topic,
                        impact_score=score,
                        internal_items=internal_systems,
                        tech_stack_prompt=tech_stack_prompt,
                    )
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
                    asyncio.run(send_email_notification(email_subject, email_body))

                matched_names = [m.get("name") for m in matches if m.get("name")]
                reason_parts: list[str] = []
                if summary:
                    reason_parts.append(summary)
                if matched_names:
                    reason_parts.append("Matched technologies: " + ", ".join(matched_names))
                if actions:
                    reason_parts.append("Recommended actions: " + "; ".join(actions))
                reason_text = " ".join(reason_parts).strip()
                if not reason_text:
                    reason_text = "AI analysis completed without additional notes."

                source_name = (row.source_name or "").strip()
                source_id = None
                if source_name:
                    source_id = db.execute(
                        text("SELECT id FROM sources WHERE name = :name"),
                        {"name": source_name},
                    ).scalar()
                    if not source_id:
                        base_url = (row.source_url or row.url or "").strip() or source_name
                        source_id = db.execute(
                            text(
                                """
                                INSERT INTO sources (name, base_url, enabled)
                                VALUES (:name, :base_url, true)
                                ON CONFLICT (name) DO UPDATE
                                    SET base_url = EXCLUDED.base_url,
                                        updated_at = CURRENT_TIMESTAMP,
                                        enabled = true
                                RETURNING id
                                """
                            ),
                            {"name": source_name, "base_url": base_url},
                        ).scalar()

                canonical_raw = (row.canonical_url or "").strip()
                canonical_url = canonical_raw or (row.url or "").strip()
                if not canonical_url:
                    canonical_url = f"web-scraping://{row.hash or scraping_id}"

                source_text = source_name or (row.source_url or row.url or "unknown")

                db.execute(
                    text(
                        """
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
                        """
                    ),
                    {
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
                    },
                )

                db.execute(
                    text(
                        """
                        UPDATE web_scraping
                        SET status = 'processed',
                            processed_at = CURRENT_TIMESTAMP,
                            analysis = true,
                            error_message = NULL
                        WHERE id = :id
                        """
                    ),
                    {"id": scraping_id},
                )
                db.commit()
                success_count += 1
            except Exception as exc:
                db.rollback()
                error_text = str(exc)[:1000]
                db.execute(
                    text(
                        """
                        UPDATE web_scraping
                        SET status = 'failed',
                            error_message = :error,
                            processed_at = CURRENT_TIMESTAMP,
                            analysis = false
                        WHERE id = :id
                        """
                    ),
                    {"id": scraping_id, "error": error_text},
                )
                db.commit()
                failed_count += 1
                errors.append(f"Failed to process web_scraping {scraping_id}: {exc}")

    except Exception as exc:
        db.rollback()
        errors.append(f"Error fetching web_scraping rows for analysis: {exc}")
    finally:
        db.close()

    return {
        "processed_count": processed_count,
        "success_count": success_count,
        "failed_count": failed_count,
        "errors": errors,
    }

@celery.task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 5})
def process_article_record(self, art: dict):
    # art: {url,title,text,published_at?,source?}
    db: Session = SessionLocal()
    try:
        can_url = canonicalize_url(art.get("url", ""))
        h = hashlib.sha256((can_url or art.get("url", "") + art.get("title", "")).encode("utf-8")).hexdigest()
        # Check duplicate by canonical_url
        exists = db.query(Article).filter(Article.canonical_url == can_url).first()
        if exists:
            return {"status": "duplicate", "id": exists.id}

        topic, reason, techs, score = classify_article(art.get("title",""), art.get("text",""))

        a = Article(
            url=art.get("url",""),
            canonical_url=can_url or art.get("url",""),
            source=art.get("source") or "unknown",
            title=art.get("title",""),
            text=art.get("text",""),
            published_at=art.get("published_at") or datetime.utcnow(),
            topic=topic,
            reason=reason,
            impact_score=score,
            hash=h,
        )
        db.add(a)
        db.commit()
        db.refresh(a)

        # map technologies
        tech_ids = []
        for name in techs:
            t = db.query(Technology).filter(Technology.name == name).first()
            if not t:
                t = Technology(name=name, aliases="")
                db.add(t); db.commit(); db.refresh(t)
            tech_ids.append(t.id)
        for tid in tech_ids:
            db.add(ArticleTech(article_id=a.id, tech_id=tid))
        db.commit()
        return {"status": "ok", "id": a.id, "topic": topic, "impact": score}
    finally:
        db.close()










