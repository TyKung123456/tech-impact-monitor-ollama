from celery import Celery
from sqlalchemy.orm import Session, load_only
from datetime import datetime
import hashlib
from app.db import SessionLocal, engine
from sqlalchemy import inspect
from app.models import Article, Technology, ArticleTech
from app.settings import settings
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



_ARTICLE_COLUMNS_CACHE: set[str] | None = None

def _get_article_columns() -> set[str]:
    """Return the set of column names currently available on the articles table."""
    global _ARTICLE_COLUMNS_CACHE
    if _ARTICLE_COLUMNS_CACHE is None or not _ARTICLE_COLUMNS_CACHE:
        try:
            inspector = inspect(engine)
            _ARTICLE_COLUMNS_CACHE = {col["name"] for col in inspector.get_columns("articles")}
        except Exception:
            _ARTICLE_COLUMNS_CACHE = set()
    return _ARTICLE_COLUMNS_CACHE


def _build_load_only_attrs() -> list:
    columns = _get_article_columns()
    desired = ("id", "title", "text", "url", "canonical_url", "topic", "reason", "impact_score", "published_at")
    attrs = []
    for name in desired:
        if name in columns:
            attrs.append(getattr(Article, name))
    return attrs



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
    Celery task to trigger AI analysis for all news articles in the database.
    """
    db: Session = SessionLocal()
    processed_count = 0
    success_count = 0
    failed_count = 0
    errors: list[str] = []
    internal_systems = load_internal_systems()
    tech_stack_prompt = get_internal_systems_prompt(internal_systems) if internal_systems else None

    article_columns = _get_article_columns()
    load_only_attrs = _build_load_only_attrs()
    supports_analysis_flag = "analysis" in article_columns
    supports_error_field = "error_message" in article_columns
    supports_reason = "reason" in article_columns
    supports_topic = "topic" in article_columns
    supports_impact_score = "impact_score" in article_columns
    supports_updated_at = "updated_at" in article_columns

    try:
        query = db.query(Article)
        if load_only_attrs:
            query = query.options(load_only(*load_only_attrs))

        if supports_analysis_flag:
            articles_to_analyze = query.filter(Article.analysis == False).all()
        else:
            articles_to_analyze = query.all()

        for article in articles_to_analyze:
            processed_count += 1
            try:
                title = (getattr(article, "title", "") or "").strip()
                text_body = (getattr(article, "text", "") or "").strip()

                if not title or not text_body:
                    raise ValueError(f"Article {getattr(article, 'id', 'unknown')} missing title or text for analysis")

                topic, score, _classification_meta = asyncio.run(llm_classify_and_score(title, text_body))

                matches = compare_internal(f"{title}\n{text_body}", internal_systems)

                summary, actions, severity, confidence, _summary_meta = asyncio.run(
                    generate_impact_summary(
                        title=title,
                        text=text_body,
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
                    title=title,
                    text=text_body,
                    matches=matches,
                )

                if effective_score > 85 and impacted_systems:
                    email_subject, email_body = build_high_impact_email(
                        title=title,
                        url=getattr(article, "url", None),
                        topic=topic,
                        summary=summary,
                        actions=actions or [],
                        score=effective_score,
                        impacted_systems=impacted_systems,
                    )
                    asyncio.run(send_email_notification(email_subject, email_body))

                if supports_topic:
                    article.topic = topic
                if supports_impact_score:
                    article.impact_score = effective_score
                if supports_reason:
                    article.reason = summary
                if supports_analysis_flag:
                    article.analysis = True
                if supports_updated_at:
                    article.updated_at = datetime.utcnow()
                if supports_error_field:
                    article.error_message = None

                db.add(article)
                db.commit()
                success_count += 1
            except Exception as e:
                db.rollback()
                failed_count += 1
                errors.append(f"Failed to analyze article {getattr(article, 'id', 'unknown')}: {e}")

                updated = False
                if supports_analysis_flag:
                    article.analysis = False
                    updated = True
                if supports_error_field:
                    article.error_message = str(e)
                    updated = True
                if supports_updated_at:
                    article.updated_at = datetime.utcnow()
                    updated = True

                if updated:
                    db.add(article)
                    db.commit()

    except Exception as e:
        db.rollback()
        errors.append(f"Error fetching articles for analysis: {e}")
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










