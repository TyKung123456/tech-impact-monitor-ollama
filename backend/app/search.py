import meilisearch
from .settings import settings

client = meilisearch.Client(settings.meili_url, settings.meili_master_key)

def ensure_indexes():
    # Create index if not exists
    try:
        client.get_index("articles")
    except Exception:
        client.create_index("articles", {"primaryKey": "id"})