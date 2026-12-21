"""Upload validators shared by every app."""
import os
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def _size_mb(f):
    return (getattr(f, "size", 0) or 0) / (1024 * 1024)


def validate_image_file(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in IMAGE_EXTENSIONS:
        raise ValidationError("Upload a JPG, PNG, WEBP or GIF image.")
    if _size_mb(f) > settings.MAX_IMAGE_SIZE_MB:
        raise ValidationError(f"Images must be {settings.MAX_IMAGE_SIZE_MB} MB or smaller.")


def validate_pdf_file(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext != ".pdf":
        raise ValidationError("Only PDF files are allowed.")
    if _size_mb(f) > settings.MAX_PDF_SIZE_MB:
        raise ValidationError(f"PDFs must be {settings.MAX_PDF_SIZE_MB} MB or smaller.")
    # Check the magic bytes so a renamed .exe cannot pass as a PDF.
    try:
        pos = f.tell()
        f.seek(0)
        head = f.read(5)
        f.seek(pos)
    except (AttributeError, OSError, ValueError):
        return
    if head and not head.startswith(b"%PDF"):
        raise ValidationError("This file does not look like a real PDF.")


def video_embed_url(url):
    """Turn a YouTube / Vimeo page URL into an embeddable player URL, else None."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    video_id = None
    if host == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    elif host in {"youtube.com", "youtube-nocookie.com"}:
        if parsed.path == "/watch":
            for part in parsed.query.split("&"):
                if part.startswith("v="):
                    video_id = part[2:]
        elif parsed.path.startswith(("/embed/", "/shorts/", "/live/")):
            video_id = parsed.path.split("/")[2]
    elif host in {"vimeo.com", "player.vimeo.com"}:
        digits = [p for p in parsed.path.split("/") if p.isdigit()]
        if digits:
            return f"https://player.vimeo.com/video/{digits[-1]}"
        return None
    if video_id and all(c.isalnum() or c in "-_" for c in video_id):
        return f"https://www.youtube-nocookie.com/embed/{video_id}"
    return None


# Friendly names for common video sites (shown on the video card).
VIDEO_SITES = {
    "youtube.com": "YouTube", "youtu.be": "YouTube", "youtube-nocookie.com": "YouTube",
    "vimeo.com": "Vimeo", "facebook.com": "Facebook", "fb.watch": "Facebook",
    "drive.google.com": "Google Drive", "dailymotion.com": "Dailymotion", "loom.com": "Loom",
    "tiktok.com": "TikTok", "instagram.com": "Instagram", "linkedin.com": "LinkedIn",
    "udemy.com": "Udemy", "coursera.org": "Coursera", "ted.com": "TED", "twitch.tv": "Twitch",
}


def video_info(url):
    """Details for showing any online video link as a card:
    {"site": "YouTube", "domain": "youtube.com", "thumbnail": "https://..." or None}."""
    if not url:
        return None
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    for prefix in ("www.", "m.", "web.", "player."):
        host = host.removeprefix(prefix)
    site = next((name for domain, name in VIDEO_SITES.items() if host == domain or host.endswith("." + domain)), None)
    thumbnail = None
    embed = video_embed_url(url)
    if embed and "youtube" in embed:
        thumbnail = f"https://i.ytimg.com/vi/{embed.rsplit('/', 1)[-1]}/hqdefault.jpg"
    return {"site": site or host or "Video", "domain": host, "thumbnail": thumbnail}


def is_youtube(url):
    """True for any YouTube video link (youtube.com/watch, youtu.be, shorts, live, embed)."""
    embed = video_embed_url(url)
    return bool(embed and "youtube" in embed)
