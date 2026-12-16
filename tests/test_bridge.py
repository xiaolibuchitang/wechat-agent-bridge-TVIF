import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wechat_agent_bridge.client import HookError, WeChatHookClient  # noqa: E402
from wechat_agent_bridge.contacts import (  # noqa: E402
    AmbiguousTarget, ContactBook, TargetNotFound)
from wechat_agent_bridge.mcp_server import _check_mcp_target_policy  # noqa: E402
from wechat_agent_bridge.monitor_filter import (  # noqa: E402
    filter_new_messages, is_real_private_chat)

CONTACTS = [
    {"username": "wxid_a", "displayName": "张三", "initials": "zs"},
    {"username": "wxid_b", "displayName": "张三丰", "initials": "zsf"},
    {"username": "wxid_c", "displayName": "李四", "initials": "ls"},
    {"username": "wxid_d", "displayName": "王五", "initials": "ls"},
]

DUMMY_TOKEN = "a" * 64


class TestContacts(unittest.TestCase):
    def setUp(self):
        self.book = ContactBook(CONTACTS, {"boss": "张三"})

    def test_alias(self):
        self.assertEqual(self.book.resolve("boss")["username"], "wxid_a")

    def test_exact_beats_substring(self):
        self.assertEqual(self.book.resolve("张三")["username"], "wxid_a")

    def test_initials_unique(self):
        self.assertEqual(self.book.resolve("zs")["username"], "wxid_a")

    def test_initials_ambiguous(self):
        with self.assertRaises(AmbiguousTarget):
            self.book.resolve("ls")

    def test_substring_unique(self):
        self.assertEqual(self.book.resolve("三丰")["username"], "wxid_b")

    def test_not_found(self):
        with self.assertRaises(TargetNotFound):
            self.book.resolve("赵六")

    def test_empty_target_rejected(self):
        with self.assertRaises(TargetNotFound):
            self.book.resolve("   ")


class TestMonitorFilter(unittest.TestCase):
    def test_private_friend(self):
        self.assertTrue(is_real_private_chat("wxid_a", {"wxid_a"}))

    def test_group_filtered(self):
        self.assertFalse(is_real_private_chat("12345@chatroom"))

    def test_official_filtered(self):
        self.assertFalse(is_real_private_chat("gh_abc123"))

    def test_unknown_filtered_when_friends_known(self):
        self.assertFalse(is_real_private_chat("wxid_stranger", {"wxid_a"}))

    def test_filter_messages(self):
        msgs = [
            {"session_id": "wxid_a", "from_self": False, "text": "hi"},
            {"session_id": "wxid_a", "from_self": True, "text": "mine"},
            {"session_id": "999@chatroom", "from_self": False, "text": "group"},
            {"session_id": "gh_news", "from_self": False, "text": "promo"},
        ]
        kept = filter_new_messages(msgs, {"wxid_a"})
        self.assertEqual([m["text"] for m in kept], ["hi"])


class TestClientSecurity(unittest.TestCase):
    def test_rejects_non_loopback_url_by_default(self):
        with self.assertRaises(HookError):
            WeChatHookClient(base_url="http://192.168.1.100:30001", token=DUMMY_TOKEN)

    def test_rejects_file_outside_allowed_dirs(self):
        with tempfile.TemporaryDirectory() as allowed_dir, tempfile.TemporaryDirectory() as outside_dir:
            secret_file = Path(outside_dir) / "secret.txt"
            secret_file.write_text("top-secret", encoding="utf-8")
            client = WeChatHookClient(
                base_url="http://127.0.0.1:30001",
                token=DUMMY_TOKEN,
                state_root=allowed_dir,
                allowed_send_dirs=[allowed_dir],
            )
            with self.assertRaises(HookError):
                client._stage_file(secret_file, enforce_whitelist=True)

    def test_mcp_target_allowlist(self):
        contact = {"username": "wxid_a", "displayName": "张三", "initials": "zs"}
        with mock.patch.dict(os.environ, {"WECHAT_MCP_ALLOW_TARGETS": "张三,李四"}):
            _check_mcp_target_policy("张三", contact)
        with mock.patch.dict(os.environ, {"WECHAT_MCP_ALLOW_TARGETS": "李四"}):
            with self.assertRaises(PermissionError):
                _check_mcp_target_policy("张三", contact)


if __name__ == "__main__":
    unittest.main()
