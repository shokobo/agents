"""Claude Code loads the plugins as they are, and the bot writes only to the product's channels.

Run: python3 -m unittest discover -s plugins/watch/tests
It needs `claude` and `zulipmcp` on the PATH, and no login: the address of the model is a closed port.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common/tests"))
from loading import WritesOnlyToTheProductsChannels, start  # noqa: E402


class Watch(WritesOnlyToTheProductsChannels, unittest.TestCase):
    agent = "watch"

    def test_only_what_the_two_plugins_hold_is_loaded(self):
        loaded, _ = start("watch", {})
        self.assertEqual([p["name"] for p in loaded["plugins"] if p["path"] != "builtin"], ["common", "watch"])
        self.assertEqual([a for a in loaded["agents"] if ":" in a], ["watch:watch"])
        self.assertEqual([s for s in loaded["skills"] if ":" in s],
                         ["common:ask-owner", "common:memory", "common:report", "common:zulip"])
        self.assertEqual([s["name"] for s in loaded["mcp_servers"]], ["plugin:watch:zulip"])
        self.assertLessEqual(set(loaded["tools"]), {"Bash", "Read", "Grep", "Glob", "Skill", "ToolSearch"})


if __name__ == "__main__":
    unittest.main()
