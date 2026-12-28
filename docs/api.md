# API

- `GET /api/health`: `{status, llm_provider, is_mock, components}`
- `POST /api/chat`: `ChatRequest` -> `Answer`
- `POST /api/chat/stream`: SSE. Each event has a `event:` name and one JSON `data:` line.
- `GET /api/evals`: contents of `evals/report.json`, or 404 `{detail}` when no report exists

SSE order: `route`, then `retrieval` and/or `sql`, any number of `trace`, `token`+, `final`, `done`.
`trace` may appear anywhere before `final`. A failure sends `error` then `done`.

| Event | Data |
|---|---|
| `route` | `{route, reason}` |
| `retrieval` | `{chunks: RetrievedChunk[]}` |
| `sql` | `SqlResult` |
| `trace` | `TraceStep` |
| `token` | `{text}` |
| `final` | `Answer` |
| `error` | `{message}` |
| `done` | `{}` |
