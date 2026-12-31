"""Claude Code loads the plugins as they are, the helper can only read, the bot writes only to the
product's channels, and the commands in the instructions do what the text says.

Run: python3 -m unittest discover -s plugins/architect/tests
It needs `claude`, `zulipmcp`, `git` and `jq` on the PATH, and no login: a server on this machine answers for the model.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN.parent / "common/tests"))
from loading import WritesOnlyToTheProductsChannels, ask_zulipmcp, claude_code, start  # noqa: E402

TEXT = (PLUGIN / "agents/architect.md").read_text()
READER = (PLUGIN / "agents/reader.md").read_text()
ZULIP = "mcp__plugin_architect_zulip__"
CLONE, COMPARE = re.findall(r"```sh\n(.*?)```", TEXT, re.S)

# Stands in for gh: the pull requests are in a file, one "branch state commit" on a line.
GH = """#!/bin/sh
[ "$1 $2" = "pr view" ] || exit 9
while read -r branch state commit; do
  [ "$branch" = "$3" ] || continue
  jq -nr --arg s "$state" --arg c "$commit" "{state: \\$s, headRefOid: \\$c, url: \\"https://example.com/1\\"} | $7"
  exit
done < "$PULLS"
echo "no pull requests found for branch \\"$3\\"" >&2
exit 1
"""


class Model(ThreadingHTTPServer):
    """Answers for the model. As the architect it starts a reader and then, which must fail, an agent of
    another kind. Keeps what each request offered and what came back."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.offered, self.results = {}, []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def answer(self, asked):
        system = json.dumps(asked.get("system", ""))
        who = next((name for name, text in (("reader", READER), ("architect", TEXT))
                    if text.split("---\n", 2)[2].strip().split("\n")[0] in system), None)
        if who is None:
            return "text", "none"
        self.offered[who] = [tool["name"] for tool in asked.get("tools", [])]
        if who == "reader":
            return "text", "the reader's answer"
        self.results = [block for message in asked["messages"] if isinstance(message["content"], list)
                        for block in message["content"] if block["type"] == "tool_result"]
        kinds = ["architect:reader", "general-purpose"]
        if len(self.results) == len(kinds):
            return "text", "the final message"
        return "tool_use", {"description": "One question", "prompt": "What is in here?", "run_in_background": False,
                            "subagent_type": kinds[len(self.results)]}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if not self.path.startswith("/v1/messages?") and self.path != "/v1/messages":
            return self.send_error(404)
        kind, what = self.server.answer(asked)
        if kind == "text":
            block, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": what}
        else:
            block = {"type": "tool_use", "id": f"toolu_{len(self.server.results)}", "name": "Agent", "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(what)}
        events = [
            {"type": "message_start", "message": {"id": "msg_1", "type": "message", "role": "assistant", "model": "none",
                                                  "content": [], "stop_reason": None, "stop_sequence": None,
                                                  "usage": {"input_tokens": 1, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn" if kind == "text" else "tool_use",
                                                "stop_sequence": None}, "usage": {"output_tokens": 1}},
            {"type": "message_stop"}]
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        self.wfile.write("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode())

    def log_message(self, *_):
        pass


class Architect(WritesOnlyToTheProductsChannels, unittest.TestCase):
    agent = "architect"

    def test_only_what_the_two_plugins_hold_is_loaded(self):
        loaded, _ = start("architect", {})
        self.assertEqual([p["name"] for p in loaded["plugins"] if p["path"] != "builtin"], ["common", "architect"])
        self.assertEqual([a for a in loaded["agents"] if ":" in a], ["architect:architect", "architect:reader"])
        self.assertEqual([s for s in loaded["skills"] if ":" in s],
                         ["common:ask-owner", "common:memory", "common:report", "common:zulip"])
        self.assertEqual([s["name"] for s in loaded["mcp_servers"]], ["plugin:architect:zulip"])
        # The Zulip tools are missing here: a stand-in takes the place of their server.
        self.assertEqual({"Task" if t == "Agent" else t for t in loaded["tools"]},
                         {"Task", "Bash", "Read", "Write", "Edit", "Skill", "ToolSearch", "WebFetch", "WebSearch"})

    def test_every_zulip_tool_it_names_is_one_that_zulipmcp_has(self):
        named = re.findall(ZULIP + r"(\w+)", TEXT)
        has = ask_zulipmcp("import asyncio, json; from zulipmcp import mcp;"
                           " print(json.dumps([tool.name for tool in asyncio.run(mcp.list_tools())]))")
        self.assertEqual(len(named), 6)
        self.assertLessEqual(set(named), set(has))

    def test_it_starts_helpers_that_can_only_read_and_no_others(self):
        model = Model()
        self.addCleanup(model.server_close)
        self.addCleanup(model.shutdown)
        with claude_code("architect", {}, f"http://127.0.0.1:{model.server_port}") as (run, _):
            events = [json.loads(line) for line in run.stdout]
        self.assertEqual(events[-1].get("result"), "the final message")
        self.assertEqual(sorted(model.offered["reader"]), ["Glob", "Grep", "Read"])
        reader, other = model.results
        self.assertIn("the reader's answer", json.dumps(reader["content"]))
        self.assertFalse(reader.get("is_error"))
        self.assertTrue(other.get("is_error"), other)


class Commands(unittest.TestCase):
    """The two blocks of commands in the instructions, run as they stand but for the place of the clone."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "gh").write_text(GH)
        (self.folder / "gh").chmod(0o755)
        self.pulls = self.folder / "pulls"
        self.pulls.write_text("")
        self.env = {"PATH": f"{self.folder}:{os.environ['PATH']}", "HOME": str(self.folder), "PULLS": str(self.pulls),
                    "GIT_CONFIG_NOSYSTEM": "1"}
        self.github = self.folder / "github"
        self.run_in(self.folder, "git init -q --bare -b main github && git clone -q github first 2>/dev/null"
                    " && cd first && git config user.name t && git config user.email t@example.com"
                    " && git commit -q --allow-empty -m one && git commit -q --allow-empty -m two && git push -q origin HEAD:main")
        self.run_in(self.folder, f"git clone -q --depth 1 file://{self.github} checkout")
        self.work = self.folder / "work"
        self.run_in(self.folder / "checkout", CLONE.replace("/tmp/work", str(self.work)).replace("NAME", "An agent", 1)
                    .replace("ADDRESS", "agent@example.com"))
        self.run_in(self.work, "git switch -q --no-track -c day origin/main")

    def run_in(self, where, script):
        return subprocess.run(["bash", "-c", script], cwd=where, env=self.env, text=True, check=True,
                              stdout=subprocess.PIPE).stdout

    def commit(self, text):
        self.run_in(self.work, f"echo {text} > page && git add page && git commit -q -m {text}")
        return self.run_in(self.work, "git rev-parse HEAD").strip()

    def compare(self):
        said = self.run_in(self.folder, COMPARE.replace("/tmp/work", str(self.work)))
        uncommitted, rest = said.removeprefix("Not committed:\n").split("Not pushed:\n")
        unpushed, branches = rest.split("Each branch, its commit, and its pull request with the commit that GitHub has:\n")
        return uncommitted, unpushed, dict(line.split(" ", 1) for line in branches.splitlines())

    def test_the_clone_has_the_history_and_the_agents_name(self):
        self.assertEqual(self.run_in(self.folder / "checkout", "git rev-list --count HEAD").strip(), "1")
        self.commit("page")
        self.assertEqual(self.run_in(self.work, "git rev-list --count HEAD").strip(), "3")
        self.assertEqual(self.run_in(self.work, "git log -1 --format='%an %ae %cn %ce'").strip(),
                         "An agent agent@example.com An agent agent@example.com")

    def test_what_is_pushed_is_not_called_lost(self):
        commit = self.commit("page")
        self.run_in(self.work, "git push -q origin day")
        self.pulls.write_text(f"day OPEN {commit}\n")
        uncommitted, unpushed, branches = self.compare()
        self.assertEqual((uncommitted, unpushed), ("", ""))
        self.assertEqual(branches["day"], f"{commit} OPEN {commit} https://example.com/1")

    def test_what_is_not_committed_is_named(self):
        self.commit("page")
        self.run_in(self.work, "git push -q origin day && echo more >> page && git stash -q && echo new > other")
        uncommitted, unpushed, _ = self.compare()
        self.assertIn("?? other", uncommitted)
        self.assertIn("stash@{0}", uncommitted)
        self.assertEqual([line for line in unpushed.splitlines() if " on day: " not in line], [])  # only the stash

    def test_a_file_that_git_ignores_is_named(self):
        self.run_in(self.work, "echo notes >> .git/info/exclude && echo text > notes")
        self.assertIn("!! notes", self.compare()[0])

    def test_what_is_not_pushed_is_named_also_when_it_is_on_no_branch(self):
        self.commit("on-a-branch")
        self.run_in(self.work, "git switch -q --detach origin/main")
        self.commit("on-none")
        _, unpushed, branches = self.compare()
        self.assertIn("on-a-branch", unpushed)
        self.assertIn("on-none", unpushed)
        self.assertIn("no pull requests found", branches["day"])

    def test_a_commit_on_no_branch_is_named_wherever_it_stands_by_then(self):
        commit = self.commit("in-time")
        self.run_in(self.work, "git push -q origin day && git switch -q --detach")
        self.commit("on-none")
        self.run_in(self.work, "git switch -q day 2>/dev/null && git switch -q -c gone")
        self.commit("on-a-deleted-branch")
        self.run_in(self.work, "git switch -q day && git branch -q -D gone")
        self.pulls.write_text(f"day OPEN {commit}\n")
        _, unpushed, branches = self.compare()
        self.assertEqual(sorted(line.split(" ", 1)[1] for line in unpushed.splitlines()), ["on-a-deleted-branch", "on-none"])
        self.assertEqual(branches["day"], f"{commit} OPEN {commit} https://example.com/1")

    def test_a_push_that_the_remote_refuses_is_named(self):
        (self.github / "hooks/pre-receive").write_text("#!/bin/sh\nexit 1\n")
        (self.github / "hooks/pre-receive").chmod(0o755)
        self.commit("refused")
        self.run_in(self.work, "git push -q origin day 2>/dev/null || true")
        self.assertIn("refused", self.compare()[1])

    def test_a_push_after_the_merge_shows_two_commits(self):
        merged = self.commit("in-time")
        self.run_in(self.work, "git push -q origin day")
        late = self.commit("too-late")
        self.run_in(self.work, "git push -q origin day")
        self.pulls.write_text(f"day MERGED {merged}\n")
        _, unpushed, branches = self.compare()
        self.assertEqual(unpushed, "")
        self.assertEqual(branches["day"], f"{late} MERGED {merged} https://example.com/1")


if __name__ == "__main__":
    unittest.main()
