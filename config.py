"""Application configuration (env-driven)."""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)

def _database_uri() -> str:
    """Use DATABASE_URL when provided, else a local SQLite file."""
    url = os.getenv("DATABASE_URL", "")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("postgresql://"):
        # Force the psycopg2 driver: requirements.txt installs psycopg2-binary,
        # while newer SQLAlchemy defaults postgresql:// to the psycopg (v3) driver.
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    if url:
        return url
    return "sqlite:///" + os.path.join(INSTANCE_DIR, "app.db")

class Config:
    # App identity
    APP_NAME = os.getenv("APP_NAME", "MindSpark")

    # Security
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me-in-production")

    # Database
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # File uploads (photos of problems)
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB
    ALLOWED_IMAGE_TYPES = {
        "image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif",
    }

    # AI (Google Gemini - free tier)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    # Email (used to send password-reset codes)
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "").replace(" ","")
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() in ("1", "true", "yes")
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "false").lower() in ("1", "true", "yes")