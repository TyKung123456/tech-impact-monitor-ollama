from typing import List, Tuple
import re
from datetime import datetime

from app.db import SessionLocal
from app.models import Technology
from app.settings import settings
from .llm import analyze_with_llm  # ใช้ Ollama เป็นอันดับแรก

TOPICS = ["EOL/EOS", "Security", "Ownership", "Policy", "Other"]

def _load_known_techs() -> List[str]:
    """ดึงรายการเทคโนโลยีจาก DB; ถ้าดึงไม่ได้ให้มี fallback เบื้องต้น"""
    try:
        db = SessionLocal()
        names = [t.name for t in db.query(Technology).all()]
        db.close()
        if names:
            return names
    except Exception:
        pass
    # fallback เผื่อยังไม่ได้ seed
    return ["Windows 10", "Windows", "OpenCV", "GitLab", "Linux", "Ubuntu",
            "Oracle", "PostgreSQL", "MySQL", "Kubernetes", "Docker"]

def _heuristic(title: str, text: str, known: List[str]) -> Tuple[str, str, List[str], float]:
    body = f"{title or ''}\n{text or ''}".lower()

    # หาเทคโนโลยีที่กล่าวถึง (ค้นแบบ contains)
    technologies: List[str] = []
    seen = set()
    for k in known:
        if k and k.lower() in body and k not in seen:
            technologies.append(k)
            seen.add(k)

    topic = "Other"
    reason = ""
    score = 10.0

    # EOL/EOS
    if re.search(r"\b(end of support|end[- ]of[- ]life|eol|eos)\b", body):
        topic = "EOL/EOS"
        reason = "ประกาศ/ข้อมูลเกี่ยวกับการสิ้นสุดการสนับสนุนหรืออายุการใช้งานของซอฟต์แวร์"
        score += 40

    # Security
    if re.search(r"\b(cve-\d{4}-\d{4,7}|vulnerability|zero[- ]day|rce|remote code execution|privilege escalation)\b", body):
        topic = "Security"
        reason = "พบช่องโหว่หรือคำแนะนำความปลอดภัย จำเป็นต้องอัปเดตแพตช์หรือบรรเทาความเสี่ยง"
        score += 35

    # Ownership / M&A
    if re.search(r"\b(acquisition|acquired|merger|ownership change|เข้าซื้อกิจการ|ควบรวม)\b", body):
        topic = "Ownership"
        reason = "การเปลี่ยนแปลงโครงสร้างผู้ถือหุ้น/การเข้าซื้อกิจการ อาจกระทบราคา/สัญญา/การสนับสนุน"
        score += 20

    # Policy
    if re.search(r"\b(policy|regulation|compliance|privacy act|ประกาศนโยบาย)\b", body):
        if topic == "Other":
            topic = "Policy"
            reason = "นโยบายหรือข้อกำกับใหม่ที่อาจมีผลต่อการใช้งานหรือการปฏิบัติตามข้อกำหนด"
            score += 15

    # Freshness (หยาบ ๆ)
    if re.search(r"\b202[4-6]\b", body):
        score += 5

    if topic == "Other":
        reason = "ข่าวทั่วไปเกี่ยวกับเทคโนโลยี ยังไม่เข้าข่าย EOL/ช่องโหว่/เปลี่ยนมือ/นโยบาย"
        score = max(score, 10.0)

    return topic, reason, technologies, float(min(score, 100.0))

def classify_article(title: str, text: str) -> Tuple[str, str, List[str], float]:
    """
    พยายามใช้ LLM (Ollama) ก่อน ถ้าใช้ไม่ได้ค่อยใช้ heuristic
    """
    known = _load_known_techs()

    # 1) LLM-first (ถ้ามี OLLAMA_BASE_URL)
    if getattr(settings, "ollama_base_url", None):
        try:
            topic, reason, technologies, score = analyze_with_llm(title or "", text or "", known)
            # validation เบื้องต้น
            if topic not in TOPICS:
                topic = "Other"
            score = float(max(0.0, min(100.0, score)))
            return topic, reason, technologies, score
        except Exception:
            # ตกลงมา heuristic
            pass

    # 2) Heuristic fallback
    return _heuristic(title, text, known)
