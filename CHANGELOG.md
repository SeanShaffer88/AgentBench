# Changelog

## [1.0.1] - 2026-12-19

### Fixed
- Bound the MCP stdio handshake to the configured deadline in both `test` and `tools`.
- Ignore unrelated JSON-RPC messages, prevent stderr backpressure, and wait for the spawned server process to stop.

## [1.0.0] - 2026-12-19

### Added
- MCP server registry with 6 starter servers.
- Real stdio MCP test: initialize and tools/list.
- Registry validation.
- Daily JSONL run log.
- Local Ollama model list.
- Desktop UI with dark mode, grouped servers, and progress bar.

### Changed
- None.

### Deprecated
- None.

### Removed
- None.

### Fixed
- None.

### Security
- No secrets stored. Tests stop every server they start.
