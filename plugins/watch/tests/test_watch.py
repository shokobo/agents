"""Claude Code loads the plugins as they are, and the bot writes only to the product's channels.

Run: python3 -m unittest discover -s plugins/watch/tests
It needs `claude` and `zulipmcp` on the PATH, and no login: the address of the model is a closed port.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGINS = Path(__file__).resolve().parents[2]
OWNER, AGENTS = "PRODUCT_ZULIP_OWNER_CHANNEL", "PRODUCT_ZULIP_AGENTS_CHANNEL"

# Stands in for zulipmcp when Claude Code starts it, and keeps the environment it was given.
STAND_IN = """#!/bin/sh
env -0 > "$HOME/env.part" && mv "$HOME/env.part" "$HOME/env"
"""
# Asks the real zulipmcp what that environment lets it do.
ASK = """import json, sys
from zulipmcp import core
print(json.dumps([name for name in sys.argv[1:] if core.is_stream_write_allowed(name)]))
"""


def start(values):
    """Starts watch as the agent. Returns what Claude Code says it loaded, and the server's environment."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home, tools, product = (Path(folder, name) for name in ("home", "bin", "product"))
        for made in (home, tools, product):
            made.mkdir()
        (tools / "zulipmcp").write_text(STAND_IN)
        (tools / "zulipmcp").chmod(0o755)
        claude = Path(shutil.which("claude")).parent
        env = {"HOME": str(home), "PATH": f"{tools}:{claude}:{os.environ['PATH']}",
               "ANTHROPIC_API_KEY": "none", "ANTHROPIC_BASE_URL": "http://127.0.0.1:9", **values}
        command = ["claude", "-p", "Daily check", "--agent", "watch:watch", "--output-format", "stream-json",
                   "--verbose", "--plugin-dir", str(PLUGINS / "common"), "--plugin-dir", str(PLUGINS / "watch")]
        with subprocess.Popen(command, cwd=product, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as run:
            try:
                for line in run.stdout:
                    event = json.loads(line)
                    if event.get("subtype") == "init":
                        given = (home / "env").read_text().split("\0")
                        return event, dict(entry.split("=", 1) for entry in given if entry)
            finally:
                run.kill()
    raise AssertionError("Claude Code ended without saying what it loaded")


def writable(environment, *channels):
    """Which of the channels the real zulipmcp would write to."""
    python = Path(shutil.which("zulipmcp")).resolve().parent / "python"
    asked = subprocess.run([python, "-c", ASK, *channels], env=environment, capture_output=True, text=True, check=True)
    return json.loads(asked.stdout)


class Watch(unittest.TestCase):
    def test_only_what_the_two_plugins_hold_is_loaded(self):
        loaded, _ = start({})
        self.assertEqual([p["name"] for p in loaded["plugins"] if p["path"] != "builtin"], ["common", "watch"])
        self.assertEqual([a for a in loaded["agents"] if ":" in a], ["watch:watch"])
        self.assertEqual([s for s in loaded["skills"] if ":" in s],
                         ["common:ask-owner", "common:memory", "common:report", "common:zulip"])
        self.assertEqual([s["name"] for s in loaded["mcp_servers"]], ["plugin:watch:zulip"])
        self.assertLessEqual(set(loaded["tools"]), {"Bash", "Read", "Grep", "Glob", "Skill", "ToolSearch"})

    def test_the_bot_writes_to_the_products_channels_and_to_no_other(self):
        cases = {
            "both missing": ({}, []),
            "both empty": ({OWNER: "", AGENTS: ""}, []),
            "both blank": ({OWNER: " ", AGENTS: "\t"}, []),
            "one missing": ({OWNER: "Team news"}, ["team news"]),
            "one empty": ({OWNER: "", AGENTS: "agents"}, ["agents"]),
            "both set": ({OWNER: "Team news", AGENTS: "agents"}, ["team news", "agents"]),
            # What zulipmcp itself takes for "every channel".
            "every channel": ({OWNER: "__ALL__", AGENTS: "__ALL__"}, []),
        }
        for name, (values, expected) in cases.items():
            with self.subTest(name):
                _, environment = start(values)
                self.assertEqual(writable(environment, "team news", "agents", "general", "none", ""), expected)
                self.assertEqual(environment["BOT_ALLOWED_PRIVATE_STREAMS"], environment["BOT_ALLOWED_WRITE_STREAMS"])


if __name__ == "__main__":
    unittest.main()
