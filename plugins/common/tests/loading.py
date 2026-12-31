"""For the tests of every agent's plugin: starts Claude Code with it, without a login and without a model.

It needs `claude` and `zulipmcp` on the PATH. Only a server on this machine, or a closed port, is asked for answers.
"""
import json
import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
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


@contextmanager
def claude_code(agent, values, model="http://127.0.0.1:9"):
    """Claude Code as the agent, with the plugins that the action gives it. Gives the process and its home."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home, tools, product = (Path(folder, name) for name in ("home", "bin", "product"))
        for made in (home, tools, product):
            made.mkdir()
        (tools / "zulipmcp").write_text(STAND_IN)
        (tools / "zulipmcp").chmod(0o755)
        claude = Path(shutil.which("claude")).parent
        env = {"HOME": str(home), "PATH": f"{tools}:{claude}:{os.environ['PATH']}",
               "ANTHROPIC_API_KEY": "none", "ANTHROPIC_BASE_URL": model, **values}
        command = ["claude", "-p", "Daily check", "--agent", f"{agent}:{agent}", "--output-format", "stream-json",
                   "--verbose", "--dangerously-skip-permissions",
                   "--plugin-dir", str(PLUGINS / "common"), "--plugin-dir", str(PLUGINS / agent)]
        with subprocess.Popen(command, cwd=product, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as run:
            try:
                yield run, home
            finally:
                run.kill()


def start(agent, values):
    """What Claude Code says it loaded, and the environment that the Zulip server was given."""
    with claude_code(agent, values) as (run, home):
        for line in run.stdout:
            event = json.loads(line)
            if event.get("subtype") == "init":
                given = (home / "env").read_text().split("\0")
                return event, dict(entry.split("=", 1) for entry in given if entry)
    raise AssertionError("Claude Code ended without saying what it loaded")


def ask_zulipmcp(script, *args, env=None):
    """What a Python script prints that uses the installed zulipmcp, read as JSON."""
    python = Path(shutil.which("zulipmcp")).resolve().parent / "python"
    asked = subprocess.run([python, "-c", script, *args], env=env, capture_output=True, text=True, check=True)
    return json.loads(asked.stdout)


class WritesOnlyToTheProductsChannels:
    """For a TestCase whose `agent` has a bot on Zulip."""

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
                _, environment = start(self.agent, values)
                self.assertEqual(ask_zulipmcp(ASK, "team news", "agents", "general", "none", "", env=environment), expected)
                self.assertEqual(environment["BOT_ALLOWED_PRIVATE_STREAMS"], environment["BOT_ALLOWED_WRITE_STREAMS"])
