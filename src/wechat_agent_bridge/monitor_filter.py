"""Decide which incoming sessions are worth waking an agent for.

Only real friends' private chats pass. Group chats, official accounts
and service/promotion accounts are noise for an assistant and are
filtered out. This module is pure logic: feed it session ids from
whatever message source you use.
"""
from __future__ import annotations

# Session-id shapes seen in WeChat local data.
_GROUP_SUFFIX = "@chatroom"
_OFFICIAL_PREFIX = "gh_"          # official accounts
_SERVICE_SUFFIXES = ("@openim", "@kefu")  # customer-service / open IM


def is_real_private_chat(session_id, known_friends=None):
    if not session_id or not isinstance(session_id, str):
        return False
    if session_id.endswith(_GROUP_SUFFIX):
        return False
    if session_id.startswith(_OFFICIAL_PREFIX):
        return False
    if session_id.endswith(_SERVICE_SUFFIXES):
        return False
    if known_friends is not None and session_id not in known_friends:
        return False
    return True


def filter_new_messages(messages, known_friends=None):
    """messages: iterable of dicts with at least session_id/from_self.
    Returns only other people's messages in real private chats."""
    return [m for m in messages
            if not m.get("from_self")
            and is_real_private_chat(m.get("session_id", ""), known_friends)]
