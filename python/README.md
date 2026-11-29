# zollo-platform (Python)

Shared backend building blocks for the Zollo Platform FastAPI apps (S1 in the plan). Each module
replaces code that was copied between navi, coterie, trove, tabula and azuregos.

| Module | What |
|---|---|
| `errors` | `AppError` and the standard subclasses (404/403/409/413/422/502), `install_error_handler` |
| `db` | `Database`: async engine + session factory + `get_db` dependency, NullPool for tests/SQLite, `worker_engine()` for Celery |
| `models` | `JSONType` (JSONB on Postgres), `str_enum` (VARCHAR enums), `UUIDMixin`, `TimestampMixin` |
| `security` | bcrypt passwords (72-byte safe), `TokenIssuer` (session JWTs), `ApiKeys` (`<app>_…` keys, SHA-256 at rest) |
| `auth` | `BearerAuth`: the `get_current_user` / `get_session_user` / `get_optional_user` / `get_admin_user` dependencies |
| `health` | `health_router`: `GET /health` (liveness) and `GET /health/ready` (database check) |
| `observability` | JSON logs with request id, `?key=` redaction, Prometheus `/metrics` |
| `mcp` | `OpenAPIMCP`: one MCP tool per OpenAPI operation, run in-process, streamable HTTP at `/mcp` (extra `mcp`) |
| `openapi_export` | CLI writing `docs/openapi.json` (and `docs/mcp-tools.json`) |
| `secretbox` | Fernet box keyed from `SECRET_KEY` (extra `crypto`) |
| `settings` | placeholder-secret check, comma-list helper |

## Install

Released as a wheel on the zollo/platform GitHub release `py-v<version>`:

```toml
dependencies = [
    "zollo-platform[mcp] @ https://github.com/zollo/platform/releases/download/py-v0.1.1/zollo_platform-0.1.1-py3-none-any.whl",
]
```

A release is cut automatically when `version` in `python/pyproject.toml` changes on `main`.

## Develop

```bash
cd python
pip install -e ".[dev]"
pytest -q
```
