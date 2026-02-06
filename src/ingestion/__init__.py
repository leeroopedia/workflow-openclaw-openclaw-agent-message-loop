"""Stage 1 - Message Ingestion: normalize inbound messages into MsgContext envelopes."""

from src.ingestion.normalizer import normalize_message
from src.ingestion.media import process_media_attachments

__all__ = ["normalize_message", "process_media_attachments"]
