import uuid
from supabase import create_client, Client

from app.core.config import settings

_client: Client | None = None


def get_supabase() -> Client:
    global _client
    if _client is None:
        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
    return _client


def upload_file(file_bytes: bytes, file_name: str, content_type: str) -> str:
    """Dosyayı Supabase Storage'a yükler, storage path döner."""
    from fastapi import HTTPException
    client = get_supabase()
    path = f"{uuid.uuid4()}_{file_name}"
    try:
        client.storage.from_(settings.SUPABASE_BUCKET).upload(
            path=path,
            file=file_bytes,
            file_options={"content-type": content_type},
        )
    except Exception as e:
        raise HTTPException(503, f"Depolama servisi şu an erişilemiyor: {e}")
    return path


def get_signed_url(path: str, expires_in: int = 3600) -> str:
    """Geçici erişim URL'i üretir (varsayılan 1 saat)."""
    client = get_supabase()
    result = client.storage.from_(settings.SUPABASE_BUCKET).create_signed_url(path, expires_in)
    return result["signedURL"]


def delete_file(path: str) -> None:
    client = get_supabase()
    client.storage.from_(settings.SUPABASE_BUCKET).remove([path])
