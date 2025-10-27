import asyncio
import json
import re
import logging
from pathlib import Path  # Import Path for file operations
from typing import Any, Awaitable, Callable, Dict, List, Sequence, Tuple, TypedDict

import httpx
from .workers.logic.dedupe import canonicalize_url
# Removed SQLAlchemy imports as we are no longer using the database for internal tech
# from sqlalchemy import MetaData, Table, select
# from sqlalchemy.exc import SQLAlchemyError
# from sqlalchemy.sql import quoted_name

from .settings import settings
# Removed db import as we are no longer using the database for internal tech
# from .db import engine

logger = logging.getLogger(__name__)

_GOOGLE_API_KEYS: List[str] = settings.google_api_keys_list()
if not _GOOGLE_API_KEYS and settings.google_api_key:
    _GOOGLE_API_KEYS = [settings.google_api_key]
_GOOGLE_API_KEYS = [item for item in _GOOGLE_API_KEYS if item]
_GOOGLE_KEY_LOCK = asyncio.Lock()
_GOOGLE_KEY_CURSOR = 0

# -----------------------------
# Constants & mappings
# -----------------------------
RISK_LEVEL_TO_SCORE = {
    "วิกฤต": 95.0,
    "สูง": 75.0,
    "ปานกลาง": 55.0,
    "ต่ำ": 25.0,
}

CONFIDENCE_TO_VALUE = {
    "สูง": 0.85,
    "ปานกลาง": 0.6,
    "ต่ำ": 0.35,
}

# -----------------------------
# Types
# -----------------------------
class InternalTech(TypedDict, total=False):
    name: str
    aliases: List[str]
    owner: str
    description: str
    category: str
    tags: List[str]
    raw: Dict[str, Any]


class MatchedTech(TypedDict, total=False):
    name: str
    matched_on: str
    matched_value: str
    owner: str | None
    aliases: List[str]
    description: str | None
    category: str | None
    tags: List[str]
    confidence: float | None


ProviderFunc = Callable[[str, str], Awaitable[Tuple[str | None, Dict[str, Any] | None]]]

# -----------------------------
# Internal tech catalogue loader
# -----------------------------

INTERNAL_TECH_FILE = Path(__file__).parent / "data" / "internal_tech_stack.json"


_INTERNAL_SYSTEMS_CACHE: Dict[str, Any] = {
    "items": None,
    "mtime": None,
    "prompt": None,
}

def load_internal_systems() -> List[InternalTech]:
    """Load internal systems from a JSON file with basic on-disk caching."""
    cache = _INTERNAL_SYSTEMS_CACHE

    if not INTERNAL_TECH_FILE.exists():
        if cache["items"]:
            logger.warning(
                "Internal tech stack file missing at %s; using cached items (%s entries)",
                INTERNAL_TECH_FILE,
                len(cache["items"] or []),
            )
            return cache["items"] or []
        logger.warning("Internal tech stack file not found at %s; returning empty list", INTERNAL_TECH_FILE)
        cache["items"] = []
        cache["mtime"] = None
        cache["prompt"] = None
        return []

    try:
        mtime = INTERNAL_TECH_FILE.stat().st_mtime
    except OSError as exc:
        logger.warning("Unable to stat internal tech stack file %s: %s", INTERNAL_TECH_FILE, exc)
        return cache["items"] or []

    if cache["items"] is not None and cache["mtime"] == mtime:
        return cache["items"]

    try:
        with open(INTERNAL_TECH_FILE, "r", encoding="utf-8") as f:
            raw_items = json.load(f)

        items: List[InternalTech] = []
        for entry in raw_items:
            parsed = _parse_structured_item(entry)
            if parsed:
                # Store raw entry for debugging/completeness if needed, similar to DB approach
                parsed["raw"] = entry
                items.append(parsed)

        deduped = _dedupe_internal_items(items)
        cache["items"] = deduped
        cache["mtime"] = mtime
        cache["prompt"] = None
        logger.info("Loaded %s internal systems from %s", len(deduped), INTERNAL_TECH_FILE)
        return deduped
    except json.JSONDecodeError as e:
        logger.error("Failed to parse internal tech stack JSON file %s: %s", INTERNAL_TECH_FILE, e)
        return cache["items"] or []
    except Exception as e:
        logger.exception("Error loading internal tech stack from file %s: %s", INTERNAL_TECH_FILE, e)
        return cache["items"] or []

# -----------------------------
# Tech stack prompt (dynamic from file)
# -----------------------------
from collections import defaultdict

def build_techstack_prompt_from_items(items: List[InternalTech]) -> str:
    """Build a readable markdown section grouping technologies by category.
    If category is empty, they go under a generic bucket.
    """
    buckets: Dict[str, List[str]] = defaultdict(list)
    for it in items:
        cat = (it.get("category") or "รายการเทคโนโลยีอื่น ๆ").strip()
        name = (it.get("name") or "").strip()
        if not name:
            continue
        buckets[cat].append(name)

    lines: List[str] = []
    for cat in sorted(buckets.keys(), key=str.lower):
        lines.append(f"### {cat}")
        names = sorted(set(buckets[cat]), key=str.lower)
        # chunk lines to keep prompt compact
        chunk = 60
        for i in range(0, len(names), chunk):
            lines.append("- " + ", ".join(names[i:i + chunk]))
        lines.append("")
    return "\n".join(lines)


def get_internal_systems_prompt(internal_items: List[InternalTech] | None = None) -> str:
    """Return a cached markdown prompt for the internal tech stack."""
    cache = _INTERNAL_SYSTEMS_CACHE
    cache_items = cache.get("items")

    # If caller doesn't pass items or passes the cached list, reuse the shared prompt.
    if internal_items is None or internal_items is cache_items:
        if internal_items is None:
            internal_items = load_internal_systems()
            cache_items = cache.get("items") or internal_items

        cached_prompt = cache.get("prompt")
        if isinstance(cached_prompt, str) and cached_prompt:
            return cached_prompt

        prompt = build_techstack_prompt_from_items(cache_items or internal_items)
        cache["prompt"] = prompt
        return prompt

    # Otherwise build a prompt based on the provided list (no caching assumed).
    return build_techstack_prompt_from_items(internal_items)

# -----------------------------
# LLM helpers
# -----------------------------
async def llm_classify_and_score(title: str, text: str, *, preferred_provider: str | None = None) -> Tuple[str, float, Dict[str, Any] | None]:
    """Use configured providers to classify topic and score impact.

    NOTE: คีย์ JSON ของฟังก์ชันนี้ยังเป็นอังกฤษเพื่อความเข้ากันได้กับ backend.
    """
    prompt = (
        "You are a news triage assistant. Read the title and content and return a concise JSON with keys: "
        "topic (one of: EOL/EOS, Security, Ownership, Policy, Technology, Other) and impact_score (0-100).\n"
        "The impact_score should reflect the severity and urgency of the news for an organization.\n"
        "Use the following guidelines for impact_score:\n"
        "- 0-20: Low impact, informational, no immediate action required.\n"
        "- 21-50: Medium impact, potential relevance, monitor for updates, minor action might be needed.\n"
        "- 51-80: High impact, significant relevance, requires attention and planning, immediate action likely.\n"
        "- 81-100: Critical impact, urgent and severe, requires immediate action and executive attention.\n"
        "Only assign impact_score >= 60 when the article names specific technologies, products, cloud services, "
        "software versions, or policies that clearly affect enterprise systems and demand concrete action.\n"
        "If the article is speculative, marketing focused, or does not mention concrete technology or enterprise "
        "systems, keep impact_score at 0-40 and consider topic='Other'.\n"
        "General consumer technology trends or announcements without operational impact should remain <= 30 and "
        "use topic='Other'.\n"
        f"Title: {title}\nContent: {_trim_text(text, 4000)}\nRespond only JSON."
    )

    payload, meta = _strip_and_parse(await _fetch_json_response(
        prompt,
        ollama_timeout=settings.ollama_classify_timeout_seconds,
        google_temperature=0.0,
        preferred_provider=preferred_provider,
        google_model_fallbacks=settings.google_model_fallback_list(),
    ))
    if payload:
        topic = str(payload.get("topic", "Other")).strip() or "Other"
        score = _safe_float(payload.get("impact_score"))
        if score is None:
            score = 0.0
        score = max(0.0, min(100.0, score))
        return topic, score, meta

    topic, score = rule_based_classify(title, text)
    return topic, score, meta


def rule_based_classify(title: str, text: str) -> Tuple[str, float]:
    t = (title or "") + "\n" + (text or "")
    lower = t.lower()
    if any(k in lower for k in ["eol", "end of life", "eos", "deprecated"]):
        return "EOL/EOS", 70.0
    if any(k in lower for k in ["cve-", "vulnerab", "ransomware", "malware", "exploit", "patch"]):
        return "Security", 60.0
    if any(k in lower for k in ["acquire", "acquisition", "merger", "spin-off", "ownership"]):
        return "Ownership", 40.0
    if any(k in lower for k in ["policy", "regulation", "compliance", "law"]):
        return "Policy", 30.0
    return "Other", 20.0


def compare_internal(text: str, internal_items: List[InternalTech]) -> List[MatchedTech]:
    if not text:
        return []
    lowered = text.lower()
    matches: List[MatchedTech] = []
    seen: set[tuple[str, str]] = set()
    for item in internal_items:
        name = item.get("name")
        if not name:
            continue
        search_terms = [name, *_to_list(item.get("aliases"))]
        for term in search_terms:
            term_clean = str(term).strip()
            if not term_clean:
                continue
            if not _term_in_text(term_clean, lowered):
                continue
            key = (name.strip().lower(), term_clean.lower())
            if key in seen:
                continue
            seen.add(key)
            matches.append(
                MatchedTech(
                    name=name,
                    matched_on="name" if term_clean.lower() == name.strip().lower() else "alias",
                    matched_value=term_clean,
                    owner=item.get("owner"),
                    aliases=_to_list(item.get("aliases")),
                    description=item.get("description"),
                    category=item.get("category"),
                    tags=_to_list(item.get("tags")),
                    confidence=0.9 if term_clean.lower() == name.strip().lower() else 0.7,
                )
            )
            break
    return matches


async def generate_impact_summary(
    title: str,
    text: str,
    matches: List[MatchedTech],
    topic: str,
    impact_score: float,
    *,
    preferred_provider: str | None = None,
    internal_items: List[InternalTech] | None = None,
    tech_stack_prompt: str | None = None,
) -> Tuple[str | None, List[str], float | None, float | None, Dict[str, Any] | None]:
    """สร้างสรุปผลกระทบ (ภาษาไทยเท่านั้น) + action items จากข่าวที่กำหนด"""
    matched_lines: List[str] = []
    for m in matches:
        parts: List[str] = [m.get("name", "")]
        matched_on = m.get("matched_on")
        matched_value = m.get("matched_value")
        if matched_on and matched_value and matched_on != "name":
            parts.append(f"matched via {matched_on}: {matched_value}")
        owner = m.get("owner")
        if owner:
            parts.append(f"owner: {owner}")
        desc = m.get("description")
        if desc:
            parts.append(f"note: {desc[:120]}")
        tags = m.get("tags") or []
        if tags:
            parts.append(f"tags: {', '.join(tags[:5])}")
        matched_lines.append(" | ".join(filter(None, parts)))
    matched_context = "\n".join(f"- {line}" for line in matched_lines) if matched_lines else "- ไม่มี"

    if internal_items is None:
        internal_items = load_internal_systems()
    tech_stack_section = tech_stack_prompt or get_internal_systems_prompt(internal_items)

    schema_json = """{
  "สรุปจากข่าว": "string",
  "การประเมินผลกระทบ": {
    "มีผลกระทบ": true|false,
    "หมวดหมู่ผลกระทบ": "string",
    "ระดับความเสี่ยง": "วิกฤต/สูง/ปานกลาง/ต่ำ",
    "เทคโนโลยีที่ได้รับผลกระทบ": ["array"],
    "ระดับความมั่นใจ": "สูง/ปานกลาง/ต่ำ"
  },
  "รายละเอียดเทคโนโลยีที่ได้รับผลกระทบ": [
    {
      "เทคโนโลยี": "string",
      "การใช้งานปัจจุบัน": "string",
      "คำอธิบายผลกระทบ": "string",
      "ความเสี่ยงทางธุรกิจ": "string"
    }
  ],
  "การดำเนินการที่แนะนำ": {
    "ทันที": ["array"],
    "ระยะสั้น": ["array"],
    "ระยะยาว": ["array"]
  },
  "กำหนดเวลา": {
    "กำหนดเวลาประเมิน": "YYYY-MM-DD",
    "กำหนดเวลาดำเนินการ": "YYYY-MM-DD หรือ null",
    "วันที่ทบทวน": "YYYY-MM-DD"
  },
  "ผู้มีส่วนเกี่ยวข้อง": {
    "เจ้าของหลัก": "string",
    "ทีมเทคนิค": ["array"],
    "ผู้มีส่วนได้ส่วนเสียทางธุรกิจ": ["array"]
  },
  "หมายเหตุเพิ่มเติม": "string"
}"""

    prompt = f"""
# บทบาทของคุณ
คุณเป็นผู้เชี่ยวชาญด้านความปลอดภัยไซเบอร์และการประเมินความเสี่ยงทางเทคโนโลยี มีหน้าที่วิเคราะห์ข่าวสารเทคโนโลยีเพื่อประเมินผลกระทบที่อาจเกิดขึ้นกับระบบขององค์กร

โปรดใช้ `impact_score` ที่ให้มาเป็นแนวทางหลักในการกำหนด `ระดับความเสี่ยง` และตั้งค่า `มีผลกระทบ` เป็น `false` หาก `impact_score` เป็น 0

หาก `impact_score` น้อยกว่า 50 หรือไม่พบเทคโนโลยีภายใน ให้ตีความว่าเป็นสถานการณ์เฝ้าระวัง ตั้ง `มีผลกระทบ` เป็น `false` และใช้ `ระดับความเสี่ยง` = `ต่ำ` เว้นแต่ข้อความในข่าวยืนยันเหตุการณ์ร้ายแรงอย่างชัดเจน (เช่น zero-day, data breach, ransomware)

หากไม่พบเทคโนโลยีภายในที่เกี่ยวข้อง (ในส่วน 'เทคโนโลยีภายในที่ตรวจพบจากข่าว' แสดงเป็น '- ไม่มี') ให้สรุปผลกระทบในเชิงทั่วไปและแนะนำการติดตามข่าวสารเพิ่มเติมแทนการระบุผลกระทบต่อระบบเฉพาะเจาะจง

# หมวดหมู่ผลกระทบ (แนวแนะนำ)
1) EOL/EOS  2) ช่องโหว่ความปลอดภัย  3) เหตุการณ์รั่วไหล/ถูกแฮก  4) อัปเดตสำคัญ/แพตช์  5) API/SDK เลิกใช้
6) บริการขัดข้อง/สถานะ  7) เปลี่ยนแปลงไลเซนส์/ราคา  8) ควบรวม/ซื้อกิจการ  9) นโยบาย/กฎระเบียบ  10) เปลี่ยนแปลงผลิตภัณฑ์  11) อื่น ๆ

# ระดับความเสี่ยง (mapping ภายใน)
- วิกฤต: ต้องดำเนินการทันที
- สูง: ภายใน 1–2 สัปดาห์
- ปานกลาง: 1–3 เดือน
- ต่ำ: เฝ้าระวัง/วางแผนอนาคต

# เทคโนโลยีที่บริษัทใช้งาน (จากฐานข้อมูล)
{tech_stack_section}

# เทคโนโลยีภายในที่ตรวจพบจากข่าว
{matched_context}

# ข้อมูลข่าว
- หัวข้อ: {title}
- เนื้อหา (ตัดความยาว):
{_trim_text(text, 3500)}

สำหรับ `การใช้งานปัจจุบัน` และ `ความเสี่ยงทางธุรกิจ` ของเทคโนโลยีที่ได้รับผลกระทบ ให้สรุปจากข้อมูลที่มีในข่าวและคำอธิบายเทคโนโลยี หรือระบุ 'N/A' หากไม่สามารถระบุได้ชัดเจน

สำหรับ `กำหนดเวลา` ให้ระบุวันที่ที่สมเหตุสมผลตาม `ระดับความเสี่ยง` หรือระบุ `null` หากไม่มีข้อมูลเพียงพอในข่าว

# รูปแบบผลลัพธ์ (ตัวอย่าง JSON)
{schema_json}

ข้อกำหนดภาษา: **ให้ตอบกลับเป็นภาษาไทยเท่านั้น** ห้ามใช้ภาษาอื่นหรือผสมภาษาอังกฤษ (ยกเว้นชื่อเฉพาะของเทคโนโลยี/ผลิตภัณฑ์ และรหัสมาตรฐานเช่น CVE) และต้องส่งกลับเป็น JSON เพียงหนึ่งชุด ไม่มีคำอธิบายเพิ่มเติม
"""

    payload, meta = _strip_and_parse(await _fetch_json_response(
        prompt,
        ollama_timeout=settings.ollama_summary_timeout_seconds,
        google_temperature=0.2,
        preferred_provider=preferred_provider,
        google_model_fallbacks=settings.google_model_fallback_list(),
    ))
    if payload:
        summary = str(payload.get("สรุปจากข่าว") or "").strip() or None
        impact_section = payload.get("การประเมินผลกระทบ") or {}
        risk_level = str(impact_section.get("ระดับความเสี่ยง") or "").strip()
        severity = RISK_LEVEL_TO_SCORE.get(risk_level)
        if severity is None:
            severity = _safe_float(impact_section.get("severity"))
        if severity is None:
            severity = _safe_float(payload.get("severity"))

        confidence_label = str(impact_section.get("ระดับความมั่นใจ") or "").strip()
        confidence = CONFIDENCE_TO_VALUE.get(confidence_label)
        if confidence is None:
            confidence = _safe_float(payload.get("confidence"))

        actions_section = payload.get("การดำเนินการที่แนะนำ") or {}
        actions: List[str] = []
        for key in ("ทันที", "ระยะสั้น", "ระยะยาว"):
            value = actions_section.get(key)
            if isinstance(value, str):
                value = [value]
            if isinstance(value, list):
                actions.extend([str(v).strip() for v in value if str(v).strip()])

        if not actions:
            extra_actions = payload.get("recommended_actions") or payload.get("actions") or []
            if isinstance(extra_actions, str):
                extra_actions = [extra_actions]
            if isinstance(extra_actions, list):
                actions.extend([str(v).strip() for v in extra_actions if str(v).strip()])

        if meta is None:
            meta = {}
        meta["risk_level"] = risk_level
        impacted_tech = impact_section.get("เทคโนโลยีที่ได้รับผลกระทบ")
        if isinstance(impacted_tech, list):
            meta["impacted_tech"] = [str(t).strip() for t in impacted_tech if str(t).strip()]
        else:
            meta["impacted_tech"] = []
        meta["raw_response"] = payload

        return summary, actions, severity, confidence, meta

    summary, actions, severity, conf = _fallback_impact_summary(topic, impact_score, matches)
    return summary, actions, severity, conf, meta

# -----------------------------
# Provider orchestration
# -----------------------------
async def _fetch_json_response(
    prompt: str,
    *,
    ollama_timeout: float,
    google_temperature: float = 0.0,
    preferred_provider: str | None = None,
    google_model_fallbacks: List[str] | None = None,
) -> Tuple[Dict[str, Any] | None, Dict[str, Any] | None]:
    """Fetch JSON response from available AI providers (Ollama, Google, Groq)."""
    providers: List[Tuple[str, str, ProviderFunc]] = []

    # Add Ollama provider if configured
    if settings.ollama_base_url:
        async def _ollama_handler(model_name: str, prompt_text: str) -> Tuple[str | None, Dict[str, Any] | None]:
            return await _call_ollama(model_name, prompt_text, timeout=ollama_timeout)
        providers.append(("ollama", settings.llm_model_name, _ollama_handler))
        logger.info("Ollama provider configured: %s with model %s", settings.ollama_base_url, settings.llm_model_name)


    # Add Hugging Face provider if configured
    if settings.huggingface_api_token and settings.huggingface_model_name:
        async def _huggingface_handler(model_name: str, prompt_text: str) -> Tuple[str | None, Dict[str, Any] | None]:
            return await _call_huggingface(model_name, prompt_text, timeout=settings.huggingface_timeout_seconds)
        providers.append(('huggingface', settings.huggingface_model_name, _huggingface_handler))
        logger.info('Hugging Face provider configured with model %s', settings.huggingface_model_name)

    # Add Google AI provider if configured
    if settings.google_api_key:
        async def _google_handler(model_name: str, prompt_text: str) -> Tuple[str | None, Dict[str, Any] | None]:
            return await _call_google(
                model_name,
                prompt_text,
                temperature=google_temperature,
                fallbacks=google_model_fallbacks,
            )
        providers.append(("google", settings.google_model_name, _google_handler))
        logger.info("Google AI provider configured with model %s", settings.google_model_name)

    # Add Groq provider if configured
    if settings.groq_api_key:
        groq_fallbacks = settings.groq_model_fallback_list()

        async def _groq_handler(model_name: str, prompt_text: str) -> Tuple[str | None, Dict[str, Any] | None]:
            return await _call_groq(
                model_name,
                prompt_text,
                temperature=google_temperature,
                fallbacks=groq_fallbacks,
            )

        providers.append(("groq", settings.groq_model_name, _groq_handler))
        logger.info("Groq provider configured with model %s", settings.groq_model_name)

    if not providers:
        logger.warning("no AI providers configured; unable to generate response")
        return None, None

    logger.debug("trying %s AI providers", len(providers))

    ordering_preference = preferred_provider
    if ordering_preference is None:
        # Prefer Google, then Groq, and finally Ollama by default
        for candidate in ("google", "huggingface", "groq", "ollama"):
            if any(name == candidate for name, _, _ in providers):
                ordering_preference = candidate
                break

    priority_map = {"google": 1, "huggingface": 2, "groq": 3, "ollama": 4}
    if ordering_preference:
        priority_map[ordering_preference] = 0

    providers = sorted(providers, key=lambda item: (priority_map.get(item[0], 99), item[0]))

    for provider_name, model_name, caller in providers:
        try:
            logger.debug("attempting provider %s with model %s", provider_name, model_name)
            text, raw = await caller(model_name, prompt)
        except Exception as e:
            logger.warning("provider %s failed: %s", provider_name, e)
            continue
        if not text:
            logger.debug("provider %s returned empty response", provider_name)
            continue
        return {"_text": text}, {"provider": provider_name, "raw": raw}

    return None, None

async def _call_ollama(model: str, prompt: str, *, timeout: float) -> Tuple[str | None, Dict[str, Any] | None]:
    """Call Ollama API with proper error handling and port mapping support."""
    base = settings.ollama_base_url
    if not base:
        logger.warning("OLLAMA_BASE_URL is not configured; skip Ollama provider")
        return None, None

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            url = f"{base.rstrip('/')}/api/generate"
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1, "top_p": 0.9, "num_predict": 1024},
            }
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            out = data.get("response") if isinstance(data, dict) else None
            return (out if isinstance(out, str) else None), data
    except httpx.TimeoutException:
        logger.warning("Ollama request timed out after %ss", timeout)
        return None, None
    except httpx.ConnectError as e:
        logger.warning("Failed to connect to Ollama at %s: %s", base, e)
        return None, None
    except Exception as e:
        logger.exception("Error calling Ollama: %s", e)
        return None, None

def _normalize_google_model_name(model: str | None) -> List[str]:
    # Normalize Google model ids to current naming scheme.
    name = (model or '').strip()
    if not name:
        return []

    mapping = {
        'gemini-pro': 'gemini-1.0-pro',
        'gemini-1.5-pro': 'gemini-1.5-pro',
        'gemini-1.5-flash': 'gemini-1.5-flash',
        'gemini-1.5-pro-exp': 'gemini-1.5-pro-exp',
        'gemini-pro-vision': 'gemini-1.0-pro-vision',
    }

    base = mapping.get(name, name)

    candidates: List[str] = []

    def add(candidate: str) -> None:
        candidate = candidate.strip()
        if candidate and candidate not in candidates:
            candidates.append(candidate)

    if base.endswith('-latest'):
        add(base)
        add(base[:-7])
    else:
        if any(base.startswith(prefix) for prefix in ('gemini-1.0', 'gemini-1.5', 'gemini-2.0')):
            add(f"{base}-latest")
        add(base)

    if name != base:
        add(name)

    return candidates

def _mask_api_key(value: str) -> str:
    if not value:
        return "<empty>"
    if len(value) <= 6:
        return value[:2] + "***"
    return f"{value[:3]}...{value[-3:]}"

async def _reserve_google_key_start() -> int:
    """Return the starting index for Google API key rotation."""
    if len(_GOOGLE_API_KEYS) <= 1:
        return 0
    async with _GOOGLE_KEY_LOCK:
        global _GOOGLE_KEY_CURSOR
        start = _GOOGLE_KEY_CURSOR
        _GOOGLE_KEY_CURSOR = (_GOOGLE_KEY_CURSOR + 1) % len(_GOOGLE_API_KEYS)
        return start

async def _call_huggingface(model: str, prompt: str, *, timeout: float) -> Tuple[str | None, Dict[str, Any] | None]:
    "Call the Hugging Face Inference API for text generation."
    token = settings.huggingface_api_token
    if not token:
        logger.info('Hugging Face API token not configured')
        return None, None

    base = settings.huggingface_api_base or 'https://api-inference.huggingface.co/models'
    url = f"{base.rstrip('/')}" + '/' + model
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }

    payload: Dict[str, Any] = {
        'inputs': prompt,
        'parameters': {
            'max_new_tokens': 1024,
            'temperature': 0.1,
            'top_p': 0.9,
            'return_full_text': False,
        },
        'options': {'use_cache': True},
    }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code == 503:
                logger.warning('Hugging Face model %s is loading; retry later', model)
                return None, {'status': 503, 'detail': 'model loading'}
            resp.raise_for_status()
            data = resp.json()
    except httpx.TimeoutException:
        logger.warning('Hugging Face request timed out after %ss', timeout)
        return None, None
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response else None
        logger.warning('Hugging Face request failed with status %s: %s', status, exc)
        return None, {'status': status, 'error': str(exc)}
    except Exception as exc:
        logger.exception('Error calling Hugging Face Inference API: %s', exc)
        return None, None

    text: str | None = None
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            generated = first.get('generated_text')
            if isinstance(generated, str):
                text = generated
            else:
                details = first.get('details')
                if isinstance(details, dict):
                    maybe_text = details.get('generated_text')
                    if isinstance(maybe_text, str):
                        text = maybe_text
    elif isinstance(data, dict):
        generated = data.get('generated_text')
        if isinstance(generated, str):
            text = generated
        else:
            choices = data.get('choices')
            if isinstance(choices, list) and choices:
                first_choice = choices[0]
                if isinstance(first_choice, dict):
                    message = first_choice.get('text')
                    if not isinstance(message, str):
                        msg_dict = first_choice.get('message')
                        if isinstance(msg_dict, dict):
                            message = msg_dict.get('content')
                    if isinstance(message, str):
                        text = message
        error_msg = data.get('error') if isinstance(data, dict) else None
        if error_msg:
            logger.warning('Hugging Face error for model %s: %s', model, error_msg)

    if text:
        return text, data

    logger.debug('Hugging Face provider returned no usable text')
    return None, data

async def _call_groq(
    model: str,
    prompt: str,
    *,
    temperature: float,
    fallbacks: List[str] | None = None,
) -> Tuple[str | None, Dict[str, Any] | None]:
    """Call Groq's OpenAI-compatible API (free-tier) with proper error handling."""
    api_key = settings.groq_api_key
    if not api_key:
        logger.info("Groq API key not configured")
        return None, None

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    timeout = settings.groq_timeout_seconds
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    raw_models = [model]
    if fallbacks:
        raw_models.extend(fallbacks)

    for m in raw_models:
        payload = {
            "model": m,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": max(0.0, min(1.0, temperature)),
            "max_tokens": 1024,
        }

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, dict):
                    choices = data.get("choices") or []
                    if choices:
                        message = choices[0].get("message") or {}
                        text = message.get("content")
                        if isinstance(text, str) and text.strip():
                            logger.debug("Successfully called Groq with model: %s", m)
                            return text, data
        except httpx.TimeoutException:
            logger.warning("Groq request timed out with model: %s", m)
            continue
        except httpx.HTTPStatusError as e:
            try:
                body = e.response.text
            except Exception:
                body = "<no-body>"
            logger.warning("Groq HTTP error with model %s: %s - %s", m, e.response.status_code, body)
            continue
        except Exception as e:
            logger.exception("Error calling Groq with model %s: %s", m, e)
            continue

    logger.warning("Groq models failed or returned empty responses.")
    return None, None

async def _call_google(
    model: str,
    prompt: str,
    *,
    temperature: float,
    fallbacks: List[str] | None = None,
) -> Tuple[str | None, Dict[str, Any] | None]:
    """Call Google AI API with key rotation and graceful fallbacks."""
    api_keys = list(_GOOGLE_API_KEYS)
    if not api_keys:
        logger.info("Google API key not configured")
        return None, None

    endpoint = settings.google_api_endpoint.rstrip("/")

    raw_models = [model]
    if fallbacks:
        raw_models.extend(fallbacks)

    models_to_try: List[str] = []
    for item in raw_models:
        models_to_try.extend(_normalize_google_model_name(item))

    if not models_to_try:
        logger.warning("No Google AI models to try after normalization.")
        return None, None

    start_index = await _reserve_google_key_start()
    total_keys = len(api_keys)
    rotation_errors: List[str] = []

    for attempt in range(total_keys):
        key_index = (start_index + attempt) % total_keys
        api_key = api_keys[key_index]
        masked_key = _mask_api_key(api_key)
        key_failed = False

        for m in models_to_try:
            url = f"{endpoint}/models/{m}:generateContent?key={api_key}"
            payload = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": max(0.0, min(1.0, temperature)),
                    "topP": 0.95,
                    "maxOutputTokens": 1024,
                },
            }

            try:
                async with httpx.AsyncClient(timeout=settings.google_timeout_seconds) as client:
                    resp = await client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    text = _google_extract_text(data)
                    if text:
                        logger.debug(
                            "Successfully called Google AI with model %s using key index %s",
                            m,
                            key_index,
                        )
                        if isinstance(data, dict):
                            meta = data.setdefault("_meta", {})
                            if isinstance(meta, dict):
                                meta["google_api_key_index"] = key_index
                        return text, data
            except httpx.TimeoutException:
                logger.warning(
                    "Google AI request timed out with model %s using key %s",
                    m,
                    masked_key,
                )
                continue
            except httpx.HTTPStatusError as e:
                try:
                    body = e.response.text
                except Exception:
                    body = "<no-body>"
                status = e.response.status_code
                logger.warning(
                    "Google AI HTTP error with model %s using key %s: %s - %s",
                    m,
                    masked_key,
                    status,
                    body,
                )
                if status in {401, 403, 429}:
                    rotation_errors.append(f"{masked_key}:{status}")
                    key_failed = True
                    break
                continue
            except httpx.RequestError as e:
                logger.warning(
                    "Google AI request error with key %s: %s",
                    masked_key,
                    e,
                )
                rotation_errors.append(f"{masked_key}:request-error")
                key_failed = True
                break
            except Exception as e:
                logger.exception(
                    "Error calling Google AI with model %s using key %s: %s",
                    m,
                    masked_key,
                    e,
                )
                rotation_errors.append(f"{masked_key}:exception")
                key_failed = True
                break

        if key_failed:
            continue

    logger.warning("All Google AI models failed or returned empty responses.")
    if rotation_errors:
        logger.warning("Google API key rotation errors: %s", ", ".join(rotation_errors))
    return None, None

def _google_extract_text(data: Dict[str, Any]) -> str | None:
    try:
        candidates = data.get("candidates") or []
        for cand in candidates:
            content = cand.get("content") or {}
            parts = content.get("parts") or []
            for part in parts:
                text = part.get("text")
                if text:
                    return str(text)
    except Exception:
        return None
    return None

# -----------------------------
# Parsing & utilities
# -----------------------------

def _parse_structured_item(entry: Any) -> InternalTech | None:
    """Parse structured item from SW-Architecture-like table with flexible field mapping."""
    if isinstance(entry, str):
        entry = {"name": entry}
    if not isinstance(entry, dict):
        return None

    def pick(*keys: str) -> str | None:
        for key in keys:
            if key in entry and str(entry[key]).strip():
                return str(entry[key]).strip()
        return None

    # Flexible name field mapping
    name = pick("name", "technology", "system", "application", "tech", "software_name", "product_name", "tool_name")
    if not name:
        return None

    item: InternalTech = {"name": name}

    # aliases
    aliases = _to_list(entry.get("aliases") or entry.get("alias") or entry.get("aka") or entry.get("alternative_names") or entry.get("other_names"))
    if aliases:
        item["aliases"] = aliases

    # owner
    owner = pick("owner_vendor", "owner", "vendor", "team", "product_owner", "maintainer", "company", "organization", "department")
    if owner:
        item["owner"] = owner

    # description
    description = pick("description", "summary", "notes", "details", "overview", "purpose")
    if description:
        item["description"] = description

    # category
    category = pick("category", "technology_type", "tier", "group", "classification", "type", "domain", "area")
    if category:
        item["category"] = category

    # tags
    tags = _to_list(entry.get("tags") or entry.get("keywords") or entry.get("labels") or entry.get("technologies") or entry.get("frameworks"))
    if tags:
        item["tags"] = tags

    return item

def _dedupe_internal_items(items: List[InternalTech]) -> List[InternalTech]:
    dedup: Dict[str, InternalTech] = {}
    for item in items:
        name = item.get("name")
        if not name:
            continue
        key = name.strip().lower()
        if not key:
            continue
        if key not in dedup:
            dedup[key] = dict(item)
            continue
        existing = dedup[key]
        existing["aliases"] = _extend_unique(existing.get("aliases"), item.get("aliases"))
        existing["tags"] = _extend_unique(existing.get("tags"), item.get("tags"))
        for field in ("owner", "description", "category"):
            if not existing.get(field) and item.get(field):
                existing[field] = item[field]
        raw = dict(existing.get("raw", {}))
        raw.update(item.get("raw", {}))
        if raw:
            existing["raw"] = raw
    return list(dedup.values())

def _extend_unique(existing: List[str] | None, new: List[str] | None) -> List[str]:
    base = list(existing or [])
    seen = {b.strip().lower() for b in base if b}
    for val in new or []:
        s = str(val).strip()
        if not s:
            continue
        if s.lower() in seen:
            continue
        base.append(s)
        seen.add(s.lower())
    return base

def _to_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        seq = value
    else:
        # do NOT split on '/': keep tokens like C/C++ intact
        seq = re.split(r"[;,|]", str(value))
    out: List[str] = []
    seen: set[str] = set()
    for item in seq:
        if item is None:
            continue
        s = str(item).strip()
        if not s:
            continue
        lower = s.lower()
        if lower in seen:
            continue
        seen.add(lower)
        out.append(s)
    return out

def _term_in_text(term: str, lowered: str) -> bool:
    if not term:
        return False
    term_lower = term.lower()
    idx = lowered.find(term_lower)
    while idx != -1:
        before = lowered[idx - 1] if idx > 0 else " "
        after_index = idx + len(term_lower)
        after = lowered[after_index] if after_index < len(lowered) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        idx = lowered.find(term_lower, idx + 1)
    return False

def _fallback_impact_summary(topic: str, impact_score: float, matches: List[MatchedTech]) -> Tuple[str, List[str], float, float]:
    names = [m.get("name", "") for m in matches if m.get("name")]
    topic_lower = (topic or "").lower()
    if matches:
        summary = (
            "บทความนี้อ้างอิงถึง "
            + ", ".join(names)
            + f" และถูกจัดหมวดหมู่เป็น {topic}. โปรดตรวจสอบระบบที่เกี่ยวข้องเพื่อประเมินผลกระทบ."
        )
    else:
        summary = f"ไม่พบการอ้างอิงเทคโนโลยีภายในโดยตรง หมวดหมู่: {topic or 'Other'}."
    actions: List[str] = []
    if matches and topic_lower == "security":
        actions.append("ตรวจสอบสถานะการแพตช์และมาตรการบรรเทาความเสี่ยงของเทคโนโลยีที่พบ")
    if matches and topic_lower in {"eol/eos", "eol", "eos"}:
        actions.append("วางแผนอัปเกรด/ทดแทนก่อนถึงกำหนด EOL/EOS")
    if matches and topic_lower == "ownership":
        actions.append("ประสานเจ้าของระบบเพื่อตรวจสอบการสนับสนุนจากผู้ผลิตและผลกระทบด้านสัญญา")
    if matches and topic_lower == "policy":
        actions.append("ทบทวนข้อกำกับ/นโยบายที่เกี่ยวข้องและปรับปรุงกระบวนการ")
    if matches and not actions:
        actions.append("แจ้งเจ้าของระบบที่เกี่ยวข้องเพื่อประเมินผลกระทบทางธุรกิจและวางแผนตอบสนอง")
    if not matches:
        actions.append("ติดตามข่าว/ประกาศเพิ่มเติมเพื่อยืนยันผลกระทบต่อองค์กร")
    severity = max(impact_score, 40.0 if matches else impact_score * 0.5)
    severity = min(100.0, severity)
    confidence = 0.5
    return summary, actions, severity, confidence

def _trim_text(text: str, limit: int) -> str:
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."

def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except Exception:
        return None

def calibrate_impact_score(*,
    llm_score: float | None,
    severity: float | None,
    topic: str,
    title: str,
    text: str,
    matches: Sequence[MatchedTech] | Sequence[Dict[str, Any]] | None,
) -> float:
    """Return a normalized impact score (0-100) using LLM output plus heuristics."""
    llm_val = _safe_float(llm_score) or 0.0
    severity_val = _safe_float(severity)

    _rule_topic, rule_score = rule_based_classify(title, text)
    base = rule_score
    if llm_val > 0.0:
        base = (llm_val * 0.6) + (rule_score * 0.4)

    if severity_val is not None:
        base = max(base, severity_val)

    blob = f"{title}\n{text}".lower()
    topic_lower = (topic or "").lower()

    critical_terms = [
        'zero-day', '0-day', 'cve-', 'remote code execution', 'data breach',
        'ransomware', 'actively exploited', 'critical vulnerability', 'supply-chain attack',
    ]
    high_terms = [
        'security flaw', 'exploit', 'breach', 'leak', 'hack', 'outage', 'downtime',
        'privilege escalation', 'severe vulnerability', 'credential theft', 'exposure of data',
    ]
    medium_terms = [
        'deprecation', 'sunset', 'end of life', 'end-of-life', 'compliance', 'regulation',
        'merger', 'acquisition', 'ownership change', 'spin-off', 'policy update',
    ]
    deescalate_terms = [
        'rumor', 'speculation', 'proposal', 'considering', 'beta', 'preview', 'concept',
        'rumoured', 'plan to', 'planning to', 'potential update', 'discussion draft',
    ]

    critical_hit = any(term in blob for term in critical_terms)
    high_hit = any(term in blob for term in high_terms)
    medium_hit = any(term in blob for term in medium_terms)

    if critical_hit:
        base = max(base, 85.0)
    elif high_hit:
        base = max(base, 70.0)
    elif medium_hit:
        base = max(base, 55.0)

    match_count = sum(1 for _ in matches) if matches else 0
    cap_no_match: float | None = None
    if match_count:
        base += min(20.0, match_count * 5.0)
    else:
        cap_no_match = 42.0
        if high_hit:
            cap_no_match = 60.0
        if critical_hit:
            cap_no_match = 72.0
        if topic_lower in {'other', 'policy'}:
            cap_no_match = min(cap_no_match, 40.0)
        base = min(base, cap_no_match)

    if any(term in blob for term in deescalate_terms):
        base -= 10.0
        if match_count == 0 and cap_no_match is not None:
            base = min(base, max(30.0, cap_no_match - 5.0))

    if len(blob) < 400:
        base = min(base, 50.0)

    if llm_val > 0.0:
        base = min(base, llm_val + 20.0)
        if match_count:
            base = max(base, llm_val * 0.7)
        elif cap_no_match is not None:
            base = min(base, cap_no_match)
            if not critical_hit and not high_hit:
                base = min(base, max(35.0, llm_val * 0.75))

    return max(0.0, min(100.0, round(base, 1)))


def _strip_code_fences(s: str) -> str:
    s = (s or "").strip()
    # normalize smart quotes to ASCII
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2019", "'").replace("\u2018", "'")
    if s.startswith("```"):
        # remove first fence line
        s = re.sub(r"^```[a-zA-Z0-9]*\s*", "", s)
        # remove trailing fence
        s = re.sub(r"\s*```\s*$", "", s)
    return s.strip()

def _extract_json(s: str) -> Dict[str, Any] | None:
    s = _strip_code_fences(s)
    try:
        start = s.index("{")
        end = s.rindex("}")
        candidate = s[start : end + 1]
        return json.loads(candidate)
    except Exception:
        return None

def _strip_and_parse(resp: Tuple[Dict[str, Any] | None, Dict[str, Any] | None]) -> Tuple[Dict[str, Any] | None, Dict[str, Any] | None]:
    payload, meta = resp
    if not payload:
        return None, meta
    text = payload.get("_text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        return None, meta
    parsed = _extract_json(text)
    if parsed:
        return parsed, meta
    return None, meta

# -----------------------------
# Public API for URL analysis
# -----------------------------
from .workers.scraping.fetcher import fetch_html
from .workers.scraping.extract import extract_article
from .email_utils import build_high_impact_email, send_email_notification, extract_impacted_systems

async def analyze_url_with_llm(url: str, *, preferred_provider: str | None = None) -> Dict[str, Any]:
    """Fetch content from a URL, extract article text, and run LLM analysis using the configured provider."""
    logger.info("Starting %s analysis for URL: %s", preferred_provider or "default", url)

    if preferred_provider == "google" and not settings.google_api_key:
        logger.warning("Gemini/Google API key not configured; cannot analyze URL with Gemini provider")
        return {"url": url, "status": "failed", "reason": "Gemini API key not configured"}

    try:
        html_content = fetch_html(url)
        article_data = extract_article(url, html_content)
        title = article_data.get("title", url)
        text = article_data.get("text", "")

        if not text:
            logger.warning("No main text extracted from URL: %s", url)
            return {"url": url, "status": "failed", "reason": "No text extracted"}

        topic, score, classify_meta = await llm_classify_and_score(title, text, preferred_provider=preferred_provider)

        internal_items = load_internal_systems()
        tech_stack_prompt = get_internal_systems_prompt(internal_items)
        matches = compare_internal(text, internal_items)

        if topic != "Technology" and not matches:
            score = 0.0
            logger.info("Impact score set to 0 because no technology-related news or matches were found.")

        summary, actions, severity, confidence, impact_meta = await generate_impact_summary(
            title=title,
            text=text,
            matches=matches,
            topic=topic,
            impact_score=score,
            preferred_provider=preferred_provider,
            internal_items=internal_items,
            tech_stack_prompt=tech_stack_prompt,
        )

        impacted_systems = extract_impacted_systems(matches)
        risk_level = None
        if isinstance(impact_meta, dict):
            raw_risk = impact_meta.get("risk_level")
            if isinstance(raw_risk, str):
                risk_level = raw_risk

        effective_score = calibrate_impact_score(
            llm_score=score,
            severity=severity,
            topic=topic,
            title=title,
            text=text,
            matches=matches,
        )

        if effective_score > 85 and impacted_systems:
            email_subject, email_body = build_high_impact_email(
                title=title,
                url=url,
                topic=topic,
                summary=summary,
                actions=actions or [],
                score=effective_score,
                impacted_systems=impacted_systems,
            )
            await send_email_notification(email_subject, email_body)

        return {
            "url": url,
            "status": "success",
            "title": title,
            "extracted_text_length": len(text),
            "raw_article": {
                "url": url,
                "canonical_url": canonicalize_url(url),
                "title": title,
                "text": text,
                "source": article_data.get("source"),
                "published_at": article_data.get("published_at"),
            },
            "analysis": {
                "topic": topic,
                "impact_score": effective_score,
                "classification_score": score,
                "summary": summary,
                "actions": actions,
                "severity": severity,
                "confidence": confidence,
                "matched_technologies": [m["name"] for m in matches],
                "matched_details": matches,
                "risk_level": risk_level,
                "raw_classify_meta": classify_meta,
                "raw_impact_meta": impact_meta,
            },
        }
    except httpx.HTTPStatusError as e:
        logger.error("HTTP error fetching URL %s: %s", url, e)
        return {"url": url, "status": "failed", "reason": f"HTTP error: {e.response.status_code}"}
    except httpx.RequestError as e:
        logger.error("Request error fetching URL %s: %s", url, e)
        return {"url": url, "status": "failed", "reason": f"Request error: {e}"}
    except Exception as e:
        logger.exception("Unexpected error analyzing URL: %s", url)
        return {"url": url, "status": "failed", "reason": f"Unexpected error: {e}"}

async def analyze_url_with_ollama(url: str) -> Dict[str, Any]:
    return await analyze_url_with_llm(url)

async def analyze_url_with_gemini(url: str) -> Dict[str, Any]:
    return await analyze_url_with_llm(url, preferred_provider="google")


 
