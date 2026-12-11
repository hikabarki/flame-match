"""Explicit runtime configuration; never read credentials from browser input."""
import os
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    publishable_key: str
    secret_key: str
    database_url: str
    origin: str
    secure: bool

    @classmethod
    def load(cls):
        origin = os.environ.get('APP_ORIGIN', 'http://127.0.0.1:8000').rstrip('/')
        secure = os.environ.get('COOKIE_SECURE', 'true' if os.environ.get('VERCEL') or origin.startswith('https:') else 'false').lower() == 'true'
        url = os.environ.get('SUPABASE_URL', '').rstrip('/')
        if url and urlparse(url).scheme != 'https' and urlparse(url).hostname not in ('localhost', '127.0.0.1'):
            raise RuntimeError('Supabase URL must use HTTPS')
        if secure and urlparse(origin).scheme != 'https':
            raise RuntimeError('Secure cookies require an HTTPS APP_ORIGIN')
        if not secure and urlparse(origin).hostname not in ('localhost', '127.0.0.1'):
            raise RuntimeError('Insecure cookies are local development only')
        return cls(url, os.environ.get('SUPABASE_PUBLISHABLE_KEY', ''),
                   os.environ.get('SUPABASE_SECRET_KEY', ''), os.environ.get('DATABASE_URL', ''), origin, secure)

    @property
    def ready(self):
        return bool(self.supabase_url and self.publishable_key and self.database_url)
