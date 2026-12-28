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

## Tests

```sh
python3 -m unittest discover -s plugins/watch/tests
```

They need `claude` and `zulipmcp`, and no login.
