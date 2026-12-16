"""Let your AI agent use your own WeChat account: text, native voice
messages, files and images, through a local hook HTTP API."""

from .client import HookError, WeChatHookClient
from .contacts import AmbiguousTarget, ContactBook, TargetNotFound
from .monitor_filter import filter_new_messages, is_real_private_chat
from .voice import synthesize_voice, synthesized_voice

__all__ = [
    "WeChatHookClient", "HookError",
    "ContactBook", "TargetNotFound", "AmbiguousTarget",
    "is_real_private_chat", "filter_new_messages",
    "synthesize_voice", "synthesized_voice",
]
__version__ = "0.1.0"
