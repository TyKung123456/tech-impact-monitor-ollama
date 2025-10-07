import httpx, orjson
from typing import Tuple, List
from app.settings import settings

PROMPT_TEMPLATE = """You are an Impact-driven Tech News Analyzer.
Analyze the following news and respond in STRICT JSON with keys: topic, reason, technologies, impact_score.
- topic: one of ["EOL/EOS","Security","Ownership","Policy","Other"]
- reason: 1-3 sentences explaining the impact, concise, factual
- technologies: array of technology names detected (must be drawn from the provided list when possible)
- impact_score: 0-100 integer
Consider the organization tracks these technologies: {tech_list}
---
TITLE: {title}
CONTENT: {text}
"""

def call_ollama(prompt: str) -> dict:
    if not settings.ollama_base_url:
        raise RuntimeError("OLLAMA_BASE_URL is not configured")
    url = settings.ollama_base_url.rstrip('/') + "/api/generate"
    payload = {
        "model": settings.llm_model_name,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1}
    }
    with httpx.Client(timeout=60) as client:
        r = client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
        # Ollama /api/generate returns {'response': '...'} with the text
        txt = data.get("response","").strip()
        # Try to locate a JSON block
        start = txt.find("{")
        end = txt.rfind("}")
        if start != -1 and end != -1 and end > start:
            sub = txt[start:end+1]
            try:
                return orjson.loads(sub)
            except Exception:
                pass
        # Fallback: try direct parse
        return orjson.loads(txt)

def analyze_with_llm(title: str, text: str, technologies: List[str]) -> Tuple[str,str,List[str],float]:
    prompt = PROMPT_TEMPLATE.format(title=title[:4000], text=text[:8000], tech_list=technologies[:100])
    out = call_ollama(prompt)
    topic = out.get("topic","Other")
    reason = out.get("reason","")
    techs = out.get("technologies",[]) or []
    score = float(out.get("impact_score", 10))
    # Normalize topic
    if topic not in ["EOL/EOS","Security","Ownership","Policy","Other"]:
        topic = "Other"
    # Clamp score
    score = max(0.0, min(100.0, score))
    # Keep only technologies that are in the known list (case-insensitive match)
    known_lower = {t.lower(): t for t in technologies}
    filtered = []
    for t in techs:
        key = str(t).lower()
        if key in known_lower:
            filtered.append(known_lower[key])
    # if none matched, keep original suggestion but limited to 3
    if not filtered and techs:
        filtered = [str(techs[0])][:3]
    return topic, reason, filtered, score