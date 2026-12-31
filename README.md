# Agents

Definitions of software agents, as a plugin marketplace for Claude Code. They are written for any product: what an agent needs to know about a product, and every key it uses, stays with that product.

- `plugins/`: one plugin per agent, and one with what every agent needs.
- `skills/`: skills that several agents share.

`main` holds only changes that the owner wrote or approved. Issues are switched off, and pull requests are open to collaborators only.

## The plugins

| Plugin | |
|---|---|
| `common` | What every agent needs: how to report, keep a memory, write on Zulip and ask the owner. It is not an agent |
| `watch` | The daily check of a product's health. It measures, changes nothing, files an issue for each new finding and tells the owner of the urgent ones |
| `architect` | The daily review of a product's architecture. It judges what changed against the quality attributes, keeps the architecture pages true, and writes only by pull request, issue, comment and message |

An agent is started with both `common` and its own plugin, and gets nothing of the others:

```sh
claude --plugin-dir plugins/common --plugin-dir plugins/watch --agent watch:watch
```

An agent's plugin holds its instructions in `agents/<agent>.md`, its definition in `agent.json` and its servers in `.mcp.json`. [`run-agent`](https://github.com/shokobo/run-agent) reads the definition and prepares its logins and keys.

## What `watch` takes from the product

**The file `.agents/watch.md`** in the product's repository. Without it, `watch` stops and says so. It holds:

- each signal, the command that reads it, what counts as healthy, and what a miss becomes
- where the earlier numbers are
- how issues are filed, and the product's terms for a priority
- which findings are urgent, and which end the check

**Two values,** which reach it as environment variables:

| Value | The channel on Zulip for |
|---|---|
| `PRODUCT_ZULIP_OWNER_CHANNEL` | The owner: each new urgent finding |
| `PRODUCT_ZULIP_AGENTS_CHANNEL` | Other agents, which plan on what is broken: one line with the link |

Each is the name of one channel, without a comma. If one is missing or empty, its channel is closed to the bot. If both are, every channel is.

`watch` expects its bot's `zuliprc` at `/run/agent/keys/zulip_bot`, and the program [`zulipmcp`](https://github.com/zulip/zulipmcp) on its path.

## What `architect` takes from the product

**The file `.agents/architect.md`** in the product's repository. Without it, `architect` stops and says so. What the file does not give, it does not do. It holds:

- the pages it owns, among them the quality attributes, and its memory with the point up to which it has reviewed
- what to check before it writes anything, such as whether today's review was done already. If a check says stop, it writes nothing, the message to the owner included
- the name and address it commits with, how its branches are called, and another command for its clone if a whole one is too large
- each kind of pull request it opens: what it may touch, who approves it, and whether auto-merge is turned on
- how issues and comments are written, and how to find the link of its run
- the owner's account on Zulip, as the address that Zulip shows for a sender, and a topic if it is not the usual one. Without the account, nobody's word there counts as the owner's

**The same two values as `watch`.** In the channel for the owner it sends one message for each run that went on, and reads the answers. In the one for other agents it reads what they ask of it, and sends what they plan by.

**It writes with its own login,** from a clone in `/tmp`. The GitHub app has the rights in `agent.json` and no other: it cannot change a workflow.

**Only an instruction keeps it from the following.** What stops it for certain is up to the product:

| It could | The product's own limit |
|---|---|
| Push to the main branch, merge, or change and delete other branches | Rules for branches: a pull request for the main branch, approved, and no forced push |
| Approve a pull request that somebody else opened, since its login may write them | An approval counts only from accounts that the product names, such as code owners |
| Read its bot's key and Claude's login, and write on Zulip without its server, or send them elsewhere | The bot has access to its two channels alone and is no administrator. Each of the two keys can be replaced |

Its Zulip server sends to the two channels only, but reads every public one and can react there.

**Its helper `architect:reader`** has the tools that open and search files, and no others. `architect` can start no other kind.

## Tests

```sh
python3 -m unittest discover -s plugins/watch/tests
python3 -m unittest discover -s plugins/architect/tests
```

They need `claude`, `zulipmcp`, git and `jq`, and no login. What they share is in `plugins/common/tests`.
