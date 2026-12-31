"""Settings read from environment variables, with safe defaults for a local demo."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("FIELD_DESK_DATABASE_URL", "sqlite:///./field_desk.db"))
    media_dir: Path = field(default_factory=lambda: Path(os.getenv("FIELD_DESK_MEDIA_DIR", "./media")))
    max_image_bytes: int = field(default_factory=lambda: int(os.getenv("FIELD_DESK_MAX_IMAGE_MB", "15")) * 1024 * 1024)
    max_video_bytes: int = field(default_factory=lambda: int(os.getenv("FIELD_DESK_MAX_VIDEO_MB", "300")) * 1024 * 1024)
    token_hours: int = field(default_factory=lambda: int(os.getenv("FIELD_DESK_TOKEN_HOURS", "12")))
    seed_demo_data: bool = field(default_factory=lambda: os.getenv("FIELD_DESK_SEED", "1") == "1")
