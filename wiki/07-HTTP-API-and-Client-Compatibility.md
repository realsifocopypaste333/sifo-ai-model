# HTTP API and Client Compatibility

## The SIFO service

SIFO runs its own local HTTP service. The default address is:

`http://127.0.0.1:11435`

The default bind address is localhost so the service is reachable from the same computer without being exposed to the local network or public internet by default.

The browser chat is served by the same service. Normal chat requests are routed to the SIFO native model executor; direct web and media requests use separate endpoints.

## Useful local endpoints

The current service includes the following route families:

| Route | Purpose |
|---|---|
| `GET /` | Serve the SIFO web chat interface. |
| `GET /api/version` | Report the service version. |
| `GET /api/tags` | List the currently available SIFO model identity. |
| `GET /api/ps` | Report loaded/running model information where supported. |
| `POST /api/show` | Return model metadata for the loaded model. |
| `POST /api/chat` | Submit a chat conversation to the SIFO runtime. |
| `POST /api/generate` | Submit a text-generation request. |
| `/api/web-search` | Run a direct web/news/Wikipedia search. |
| `/api/media-search` | Run direct image, video or audio search. |

The supported request/response fields are an experimental subset. Check the implementation and tests for the precise schema accepted by the current branch.

## Check the service

~~~bash
curl http://127.0.0.1:11435/
curl http://127.0.0.1:11435/api/version
curl http://127.0.0.1:11435/api/tags
~~~

## Chat request example

~~~bash
curl http://127.0.0.1:11435/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "sifo/olmo3:stage4",
    "messages": [
      {"role": "user", "content": "Explain SQLite in simple terms."}
    ],
    "stream": false,
    "options": {
      "temperature": 0.2,
      "num_predict": 64
    }
  }'
~~~

## Ollama-compatible clients

SIFO implements an experimental subset of the Ollama HTTP protocol. The Ollama CLI or another compatible client can be pointed at SIFO explicitly:

~~~bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
~~~

This makes the CLI a client of the SIFO HTTP service. It does **not** make the stock Ollama daemon understand SQLite tensors or the `.sifomodel` format.

Important distinctions:
- SIFO owns the HTTP server and native model execution.
- SIFO does not start, proxy to, modify or depend on the stock Ollama daemon.
- An Ollama-compatible request is executed by SIFO's native runtime.
- Full Ollama API compatibility is not claimed.
- The standard Ollama daemon can remain installed separately; choose the SIFO endpoint only for the client invocation you intend to route to SIFO.

## Compatibility limitations

The project implements an experimental protocol subset, including version/model listing, model metadata, chat and generation routes. It does not claim that every Ollama command works.

Do not assume support for every model-management or embedding endpoint, pull/create/copy/delete operation, every Modelfile directive, or incremental token streaming. The current response path may return the completed generation as one response chunk rather than streaming every token as it is produced.

Check the [project overview](01-Project-Overview.md) for current maturity and [security notes](08-Security-and-Privacy.md) before changing the bind address.
