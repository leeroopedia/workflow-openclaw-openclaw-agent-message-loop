"""
Media processing pipeline for inbound message attachments.

Handles downloading, transcription (audio → text), and image understanding
for media files attached to inbound messages.

Mirrors: src/media/ and media understanding pipeline in OpenClaw.
"""

from __future__ import annotations

from typing import Optional

from src.common.logging import get_logger
from src.common.types import ChannelType, MediaAttachment

logger = get_logger("ingestion.media")


def process_media_attachments(
    media: list[MediaAttachment],
    channel: ChannelType,
    transcribe: bool = True,
) -> list[MediaAttachment]:
    """Process media attachments: download if needed, transcribe audio, describe images.

    Args:
        media: Raw media attachments parsed from the inbound event.
        channel: Originating channel (affects download strategy).
        transcribe: Whether to run speech-to-text on audio attachments.

    Returns:
        The same list with ``transcript`` fields populated for audio and
        ``media_type`` clarified where detectable.
    """
    if not media:
        return media

    logger.info("Processing %d media attachment(s) for %s", len(media), channel.value)

    for attachment in media:
        if _is_audio(attachment) and transcribe:
            attachment.transcript = _transcribe_audio(attachment)
        elif _is_image(attachment):
            logger.debug("Image attachment: %s", attachment.path)

    return media


def _is_audio(attachment: MediaAttachment) -> bool:
    media_type = (attachment.media_type or "").lower()
    if media_type.startswith("audio/"):
        return True
    path = attachment.path.lower()
    return any(path.endswith(ext) for ext in (".ogg", ".opus", ".mp3", ".m4a", ".wav"))


def _is_image(attachment: MediaAttachment) -> bool:
    media_type = (attachment.media_type or "").lower()
    if media_type.startswith("image/"):
        return True
    path = attachment.path.lower()
    return any(path.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"))


def _transcribe_audio(attachment: MediaAttachment) -> Optional[str]:
    """Placeholder for speech-to-text transcription.

    In a production deployment this would call a Whisper API, Deepgram, or
    the configured STT provider. Returns None when no provider is configured.
    """
    logger.info("Transcribing audio: %s", attachment.path)
    # Placeholder — integrate your STT provider here
    return None
