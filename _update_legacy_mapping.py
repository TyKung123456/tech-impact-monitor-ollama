import re
from datetime import datetime
from pathlib import Path

path = Path(r'backend/app/main.py')
text = path.read_text(encoding='utf-8')

# Update pick block
def replace_pick_block(text: str) -> str:
    pattern = re.compile(
        r"    id_c = pick\([^\n]+\)\n\n    url_c = pick\([^\n]+\)\n\n    canonical_c = pick\([^\n]+\)\n\n    title_c = pick\([^\n]+\)\n\n    text_c = pick\([^\n]+\)\n\n    topic_c = pick\([^\n]+\)\n\n    reason_c = pick\([^\n]+\)\n\n    impact_c = pick\([^\n]+\)\n\n    date_c = pick\([^\n]+\)\n\n    source_c = pick\([^\n]+\)\n\n    techs_c = pick\([^\n]+\)")

    replacement = (
        "    id_c = pick(\"id\", \"_id\", \"scrape_id\", \"article_id\")\n\n"
        "    url_c = pick(\"url\", \"link\", \"href\", \"scrape_url\")\n\n"
        "    canonical_c = pick(\"canonical_url\", \"canonical\", \"article_url\", \"scrape_canonical_url\")\n\n"
        "    title_c = pick(\"title\", \"headline\", \"name\", \"scrape_title\")\n\n"
        "    text_c = pick(\"text\", \"content\", \"body\", \"summary\", \"description\", \"scrape_summary\", \"article_summary\", \"scrape_text\", \"article_text\")\n\n"
        "    topic_c = pick(\"topic\", \"category\", \"tag\", \"scrape_topic\", \"article_topic\")\n\n"
        "    reason_c = pick(\"reason\", \"summary\", \"description\", \"scrape_reason\", \"article_reason\")\n\n"
        "    impact_c = pick(\"impact_score\", \"impact\", \"score\", \"rank\", \"scrape_impact\", \"article_impact_score\")\n\n"
        "    date_c = pick(\"published_at\", \"published\", \"date\", \"created_at\", \"timestamp\", \"scrape_published_at\", \"article_published_at\")\n\n"
        "    source_c = pick(\"source\", \"site\", \"domain\", \"publisher\", \"scrape_source\", \"scrape_source_name\", \"scrape_source_id\", \"article_source\")\n\n"
        "    techs_c = pick(\"technologies\", \"tech\", \"tags\", \"scrape_technologies\", \"article_technologies\")\n\n"
        "    hash_c = pick(\"hash\", \"digest\", \"scrape_hash\", \"article_hash\")\n\n"
        "    source_id_c = pick(\"source_id\", \"scrape_source_id\", \"article_source_id\")\n\n"
        "    created_c = pick(\"created_at\", \"created\", \"scrape_created_at\", \"article_created_at\")\n\n"
        "    updated_c = pick(\"updated_at\", \"updated\", \"scrape_processed_at\", \"article_updated_at\")"
    )

    new_text, count = pattern.subn(replacement, text, count=1)
    if count == 0:
        raise SystemExit('pick block not found')
    return new_text


def replace_append_block(text: str) -> str:
    pattern = re.compile(
        r"        id_value = get\(id_c, len\(items\) \+ 1\)[\s\S]+?items.append\(\s*ArticleOut\([\s\S]+?\)\s*\)"
    )

    replacement = (
        "        id_value = get(id_c, len(items) + 1)\n"
        "        try:\n"
        "            id_value = int(id_value)\n"
        "        except (TypeError, ValueError):\n"
        "            id_value = len(items) + 1\n\n"
        "        try:\n"
        "            canonical_col = canonical_c\n"
        "        except NameError:\n"
        "            canonical_col = None\n"
        "        url_value = str(get(url_c, \"\")) if url_c is not None else \"\"\n"
        "        if not url_value:\n"
        "            url_value = str(get(canonical_col, \"\")) if canonical_col is not None else \"\"\n"
        "        url_value = url_value or \"\"\n"
        "        canonical_value = str(get(canonical_col, \"\")) if canonical_col is not None else url_value\n"
        "        if not canonical_value:\n"
        "            canonical_value = url_value\n\n"
        "        title_value = str(get(title_c, \"\")) if title_c is not None else \"\"\n"
        "        text_raw = get(text_c, \"\") if text_c is not None else \"\"\n"
        "        text_value = str(text_raw) if text_raw is not None else \"\"\n"
        "        reason_raw = get(reason_c, None) if reason_c is not None else None\n"
        "        if reason_raw is not None:\n"
        "            reason_value = str(reason_raw)\n"
        "        else:\n"
        "            reason_value = text_value[:200] if text_value else \"\"\n\n"
        "        topic_value = _normalize_topic(get(topic_c, \"Other\") if topic_c is not None else \"Other\")\n\n"
        "        impact_raw = get(impact_c, 0.0)\n"
        "        try:\n"
        "            impact_value = float(impact_raw or 0.0)\n"
        "        except (TypeError, ValueError):\n"
        "            impact_value = 0.0\n\n"
        "        def _coerce_datetime(value):\n"
        "            if isinstance(value, datetime):\n"
        "                return value\n"
        "            if isinstance(value, str):\n"
        "                for fmt in (\"%Y-%m-%d %H:%M:%S\", \"%Y-%m-%dT%H:%M:%S\", \"%Y-%m-%d %H:%M:%S.%f\", \"%Y-%m-%dT%H:%M:%S.%f\", \"%Y-%m-%d\"):\n"
        "                    try:\n"
        "                        return datetime.strptime(value, fmt)\n"
        "                    except ValueError:\n"
        "                        continue\n"
        "                try:\n"
        "                    return datetime.fromisoformat(value)\n"
        "                except ValueError:\n"
        "                    pass\n"
        "            return datetime.utcnow()\n\n"
        "        published_raw = get(date_c, None)\n"
        "        published_value = _coerce_datetime(published_raw) if published_raw is not None else None\n\n"
        "        source_raw = get(source_c, None) if source_c is not None else None\n"
        "        source_value = str(source_raw) if source_raw not in (None, \"\") else None\n\n"
        "        hash_raw = get(hash_c, \"\") if 'hash_c' in locals() else ''\n"
        "        hash_value = str(hash_raw) if hash_raw is not None else \"\"\n\n"
        "        source_id_raw = get(source_id_c, None) if 'source_id_c' in locals() else None\n"
        "        try:\n"
        "            source_id_value = int(source_id_raw) if source_id_raw is not None else None\n"
        "        except (TypeError, ValueError):\n"
        "            source_id_value = None\n\n"
        "        created_raw = get(created_c, None) if 'created_c' in locals() else None\n"
        "        created_value = _coerce_datetime(created_raw) if created_raw is not None else datetime.utcnow()\n\n"
        "        updated_raw = get(updated_c, None) if 'updated_c' in locals() else None\n"
        "        updated_value = _coerce_datetime(updated_raw) if updated_raw is not None else created_value\n\n"
        "        items.append(\n"
        "            ArticleOut(\n"
        "                id=id_value,\n"
        "                url=url_value,\n"
        "                canonical_url=canonical_value,\n"
        "                title=title_value,\n"
        "                text=text_value,\n"
        "                topic=topic_value,\n"
        "                reason=reason_value,\n"
        "                technologies=tech_list,\n"
        "                impact_score=impact_value,\n"
        "                published_at=published_value,\n"
        "                hash=hash_value,\n"
        "                source_id=source_id_value,\n"
        "                source=source_value,\n"
        "                created_at=created_value,\n"
        "                updated_at=updated_value,\n"
        "            )\n"
        "        )"
    )

    new_text, count = pattern.subn(replacement, text, count=1)
    if count == 0:
        raise SystemExit('ArticleOut block not found')
    return new_text


text = replace_pick_block(text)
text = replace_append_block(text)
path.write_text(text, encoding='utf-8')
