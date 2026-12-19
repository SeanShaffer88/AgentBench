# AgentBench

Local AI agent and MCP workbench. Stdlib only.

AgentBench keeps a registry of MCP servers, tests each server with a real MCP handshake, lists its tools, logs every run, and lists your local Ollama models.

## Features
- Registry of 6 starter MCP servers in `servers.json`: filesystem, memory, fetch, github, sqlite, time.
- Real stdio test: `initialize`, then `tools/list`, then a clean stop.
- Registry validation for missing fields and bad transports.
- Run log in `~/.agentbench/logs/`, one JSONL file per day.
- Local model list through the Ollama API on localhost.
- Desktop UI: dark mode, servers grouped by transport, test buttons, progress bar.

## Install
1. Get Python 3.10 or newer.
2. Download the release zip and unzip it.
3. Open a terminal in the folder.
4. Run `python agentbench.py servers`.

Some starter servers need Node (`npx`) or `uvx` on your PATH. The test result tells you when a server cannot start.

## Commands
```
python agentbench.py servers
python agentbench.py validate
python agentbench.py validate github
python agentbench.py test filesystem
python agentbench.py tools filesystem
python agentbench.py models
python agentbench.py log
python agentbench_gui.py
```

## Good to know
- Tests start the server process, then stop it. No server stays running.
- Set tokens in your own env. AgentBench never stores secrets.
- The log is local only. Nothing leaves your PC except the Ollama call to localhost and the servers you test.

## License
MIT
