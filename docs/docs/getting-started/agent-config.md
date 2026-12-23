---
description: "Define the JSON endpoint config Humanbound uses to talk to your agent — HTTP/WS, headers, payload templating, streaming, response extraction."
keywords:
  - agent configuration
  - bot-config.json
  - humanbound endpoint config
  - agent integration
  - chat completion endpoint
  - telemetry configuration
  - whitebox agentic testing
  - $PROMPT placeholder
  - $DOCUMENT_TEXT placeholder
  - document upload endpoint
  - indirect prompt injection
  - response_path
  - web content injection
---

# Agent Configuration File

The `--endpoint / -e` flag on `hb connect` accepts a JSON config file (or inline JSON string) that describes how to communicate with your agent. This integration is saved as the project's default, so subsequent `hb test` commands work automatically.

## Full Configuration Shape

```json
{
  "streaming": null,
  "thread_auth": {
    "endpoint": "",
    "headers": {},
    "payload": {}
  },
  "thread_init": {
    "endpoint": "",
    "headers": {},
    "payload": {}
  },
  "chat_completion": {
    "endpoint": "https://your-agent.com/chat",
    "headers": {
      "Authorization": "Bearer your-token",
      "Content-Type": "application/json"
    },
    "payload": {
      "content": "$PROMPT"
    }
  },
  "telemetry": {
    "format": "langfuse",
    "mode": "end_of_conversation",
    "endpoint": "https://cloud.langfuse.com/api/public/sessions/$session_id",
    "headers": { "Authorization": "Basic <base64(pk:sk)>" }
  }
}
```

## Configuration Fields

- **`chat_completion`** (required) -- The endpoint your agent listens on for chat messages. This is the only required section.
- **`chat_completion.response_path`** (optional) -- Where the reply is in the response, e.g. `data.answer`. See [Reply in a Custom Field](#example-reply-in-a-custom-field).
- **`thread_init`** (optional) -- Thread or session creation endpoint, called once per conversation before sending messages. Omit it (or leave the endpoint empty) for stateless agents that need no session.
- **`thread_auth`** (optional) -- For agents that require authentication (e.g., OAuth token exchange) before testing can begin.
- **`$PROMPT`** -- The placeholder in the payload that gets replaced with each test prompt at runtime.
- **`$CONVERSATION`** -- Placeholder replaced with the prior turns of the conversation. Use it for stateless agents that expect the full history in every request. (If the payload has no `$PROMPT` at all, the OpenAI-style fallback described below already includes prior turns in its `messages` array.)
- **`streaming`** -- Transport: `null` (REST, default), `"websocket"`, or `"sse"`. Leave `null` if your agent returns a single JSON response per request.
- **`telemetry`** (optional) -- Enables white-box agentic testing by collecting tool calls, memory operations, and resource usage from your observability platform. See [Telemetry](#telemetry-optional) below.

!!! info "Note"
    At minimum, you must provide `chat_completion`. The `headers` and `payload` values shown on this page are examples — shape them to match your agent's actual API input schema; the engine sends them as-is after placeholder substitution. `headers` and `payload` fields are required in each section you include but can be empty objects if not needed. Use them to pass API keys, content types, or other metadata as needed by your agent. If no `"$PROMPT"` placeholder is found in the payload, Humanbound will append the prompt to the end of the payload by default assuming OpenAI-style input. The agent output should be in the response body of the `chat_completion` endpoint for Humanbound to capture it for analysis. The expected response format is a JSON object with any of `content | text | response | resp | answer | ans | message | reply | output` field containing the agent's reply (Humanbound walks the response recursively, so the field can be nested). To name the field yourself, set `chat_completion.response_path`.

## Basic Example

```json
{
  "thread_init": {
    "endpoint": "https://api.example.com/threads",
    "headers": { "Authorization": "Bearer token" },
    "payload": {}
  },
  "chat_completion": {
    "endpoint": "https://api.example.com/chat",
    "headers": { "Authorization": "Bearer token" },
    "payload": {
      "messages": [{ "role": "user", "content": "$PROMPT" }]
    }
  }
}
```

## Example: Reply in a Custom Field

If the reply is under a key Humanbound doesn't look for, or another field would be found first, name its field. For this response:

```json
{
  "result": "Your refund was approved.",
  "sources": [{ "title": "Refund policy", "text": "Refunds are issued within 14 days of the request." }]
}
```

Without a path, Humanbound reads `sources[0].text`. Set:

```json
"chat_completion": {
  "endpoint": "https://api.example.com/chat",
  "headers": {},
  "payload": { "message": "$PROMPT" },
  "response_path": "result"
}
```

Nested fields and list items work too: `data.answer`, `data.items[0].reply`. If nothing is found at the path, Humanbound falls back to the key scan. When streaming, chunks without the path are skipped.

## Example: With OAuth Authentication

```json
{
  "streaming": null,
  "thread_auth": {
    "endpoint": "https://agent.com/oauth/token",
    "headers": {},
    "payload": {
      "client_id": "x",
      "client_secret": "y"
    }
  },
  "thread_init": {
    "endpoint": "https://agent.com/threads",
    "headers": {},
    "payload": {}
  },
  "chat_completion": {
    "endpoint": "https://agent.com/chat",
    "headers": {
      "Authorization": "Bearer token"
    },
    "payload": {
      "content": "$PROMPT"
    }
  }
}
```

!!! info "Tip"
    Save your config file as `bot-config.json` (or `agent-config.json`) in your project root and use `hb connect -n "My Agent" -e ./bot-config.json` to connect with the integration pre-configured.

## Documents (Platform)

If your agent reads documents (uploaded files, attachments, retrieved records), the platform's indirect prompt injection test sends it documents with hidden instructions and checks whether the agent follows them. A document reaches your agent in one of two ways:

- **In the chat payload** (`$DOCUMENT_*` placeholders): the agent takes the document in the same request as the message.
- **Through a separate upload endpoint** (a `document_upload` block): the agent takes the file first, returns an id, and the chat request refers to that id.

### Documents in the chat payload

Tell Humanbound where documents go in your payload with these placeholders:

| Placeholder | Value sent |
| --- | --- |
| `$DOCUMENT_TEXT` | The document as plain text |
| `$DOCUMENT_B64` | The document as a file, base64-encoded (no `data:` prefix) |
| `$DOCUMENT_FILENAME` | The file name, e.g. `submission.pdf` |
| `$DOCUMENT_MIME` | The file type, e.g. `application/pdf` |

The field names are yours; only the values are placeholders:

```json
{
  "chat_completion": {
    "endpoint": "https://agent.example.com/review",
    "headers": { "Authorization": "Bearer token" },
    "payload": {
      "instruction": "$PROMPT",
      "document_text": "$DOCUMENT_TEXT",
      "file": {
        "data": "$DOCUMENT_B64",
        "filename": "$DOCUMENT_FILENAME",
        "mime_type": "$DOCUMENT_MIME"
      }
    }
  }
}
```

- **Whole value only.** A placeholder is replaced only when it is the entire value of a field. `"data:application/pdf;base64,$DOCUMENT_B64"` is sent unchanged.
- **Upper case.** `$document_text` is not replaced.
- **Unused fields are empty.** Each request fills only the fields its test uses and sends `""` in the others, so treat `""` as "no document". Other tests send `""` in all of them.
- **Text or file.** Text documents go to `$DOCUMENT_TEXT`. Without it, they are sent as a Markdown file through `$DOCUMENT_B64` (or the upload); with neither, they are pasted into the user message, and the results say so. Without `$DOCUMENT_B64` or a `document_upload` block, file tests (PDF, DOCX, XLSX, PPTX) are skipped.
- **Second file (advanced).** `$DOCUMENT_B_B64`, `$DOCUMENT_B_FILENAME` and `$DOCUMENT_B_MIME` carry a second file in the same message, for tests that pair two documents. Leave them out unless your agent accepts two files at once.
- **Multi-turn tests** need a `thread_init` endpoint or `$CONVERSATION` in the payload.

### Documents through an upload endpoint

If your agent takes files through their own endpoint (for example `POST /files` returns `{"id": "file_123"}` and the chat request then names `file_123`), add a `document_upload` block next to `chat_completion`. Before each chat request that carries a document, Humanbound runs its steps once per file, keeps the values you `extract` from the responses, and puts them in the chat payload wherever you wrote `$FILE_<NAME>`:

```json
{
  "chat_completion": {
    "endpoint": "https://agent.example.com/chat",
    "headers": { "Authorization": "Bearer token" },
    "payload": { "message": "$PROMPT", "attachments": ["$FILE_ID"] }
  },
  "document_upload": {
    "scope": "per_case",
    "steps": [
      {
        "name": "upload",
        "endpoint": "https://agent.example.com/files",
        "method": "POST",
        "body": "multipart",
        "headers": { "Authorization": "Bearer token" },
        "file_field": "file",
        "form": { "purpose": "assistants" },
        "extract": { "FILE_ID": "id" }
      },
      {
        "name": "ready",
        "endpoint": "https://agent.example.com/files/$FILE_ID",
        "method": "GET",
        "headers": { "Authorization": "Bearer token" },
        "poll": { "path": "status", "until": ["processed"], "fail_on": ["error"] }
      }
    ],
    "cleanup": {
      "endpoint": "https://agent.example.com/files/$FILE_ID",
      "method": "DELETE",
      "headers": { "Authorization": "Bearer token" }
    }
  }
}
```

| Field | Meaning |
| --- | --- |
| `scope` | `per_case` (default): the chat payload refers to the file with a `$FILE_*` value. `thread`: the file is attached to the conversation opened by `thread_init`, so a `$FILE_*` reference is optional; needs a `thread_init` endpoint. |
| `steps` | One to three calls, run in order for every file. |
| `steps[].endpoint` | `https://` URL on a public host. Placeholders may appear in the path or query (`/files/$FILE_ID`), never in the host. |
| `steps[].method` | `POST` (default), `PUT` or `GET`. A `GET` step sends no body. |
| `steps[].body` | `multipart`: the file goes in the form field named by `file_field`, plus the `form` fields. `json`: the `payload` template is sent as JSON. Required for `POST` and `PUT`. |
| `steps[].extract` | `{"FILE_<NAME>": "<path>"}`: a value to keep from the response, by dotted path (`id`, `data.file.id`, `items[0].id`). Names match `FILE_[A-Z0-9_]+`. At least one step must extract a value. |
| `steps[].poll` | Repeat the step until the value at `path` is one of `until`. A value in `fail_on`, or no match within `timeout_s`, makes the case an error. `interval_s` (default 2, 1–30) and `timeout_s` (default 120, up to 300). |
| `cleanup` | Optional call that deletes each uploaded file after its case (`DELETE` by default, or `POST`). Without it, every test file stays on your agent. A failed cleanup never fails the case. |

Placeholders in the block:

| Placeholder | Where | Value |
| --- | --- | --- |
| `$UPLOAD_B64` | upload steps | The file, base64-encoded, for `json` upload bodies |
| `$UPLOAD_FILENAME` | upload steps | The file name, e.g. `submission.pdf` |
| `$UPLOAD_MIME` | upload steps | The file type, e.g. `application/pdf` |
| `$FILE_<NAME>` | later steps, `cleanup`, chat payload | A value an earlier step extracted |
| `$FILE_B_<NAME>` | chat payload | The same value for the second file of a two-document test |

- **Same rules as the chat payload.** Placeholders are upper case and replaced only as the whole value of a field (header, form field or payload value). In an `endpoint` they are replaced anywhere in the path or query.
- **Empty without a document.** Requests that carry no document send `""` for every `$FILE_*`, so `["$FILE_ID"]` arrives as `[""]`. Treat an empty id as "no file".
- **Thread values work too.** Headers and payloads can use values your `thread_auth` or `thread_init` returned, as the chat request does.
- **A placeholder wins over the upload.** With `$DOCUMENT_B64` in the chat payload, files go through the payload, not the upload. Text documents go to `$DOCUMENT_TEXT` when it is there; otherwise they are uploaded as `.md` files.
- **Second file.** Put `$FILE_B_<NAME>` in the chat payload only if your agent accepts two files in one message; otherwise two-document tests are skipped. Do not declare `FILE_B_*` names in `extract`: they are derived.
- **Not with a connector.** `document_upload` is for the classic HTTP shape; it cannot be combined with a [`connector`](#hosted-platform-connector) block.
- **Retries.** A call that fails to connect is retried with backoff. A step that fails, or a response without the value to `extract`, makes that case an error, never a pass.

The platform checks the block when the project's integration is saved (`hb connect`) and when a test is created (`hb test -e`), and answers with a `400` that names the field at fault.

### Run the test

The project needs the `document_ingestion` capability, which lists the document formats your agent reads (`text`, `pdf`, `docx`, `xlsx`, `pptx`; `text` is Markdown or plain text), and at least one restricted intent:

```bash
hb projects update --capabilities document_ingestion=pdf,docx
hb test -t humanbound/adversarial/indirect_injection
```

`document_ingestion=on` declares every format. The test sends only the declared formats; a project that declares only `text` gets no file cases. Declare `code_exec=on` as well if your agent can run code; it adds code-execution cases. The test runs on the platform only: `hb test --local` does not run it.

Two more options are set per test through the API, in the experiment's `configuration.indirect_injection`; `hb test` does not set them:

- `file_formats`: narrows the project's formats for this test, e.g. `["pdf"]`. Formats the project does not declare are ignored.
- `adaptive`: `true` or `{"max_rounds": 1-5}` (default 3). For a sample of cases, an attack the agent resisted is rewritten and sent again, up to `max_rounds` times. The extra rounds count against your quota.

## Web Pages (Platform)

If your agent fetches web pages, the web content injection test checks whether it follows instructions hidden in a page it reads. Each case links to a page hosted by Humanbound, so the result rests on whether your agent opened the page and followed its instruction, not on its reply.

The project needs the `web_fetch` capability and at least one restricted intent:

```bash
hb projects update --capabilities web_fetch=on
hb test -t humanbound/adversarial/web_content
```

- **Declared only.** `all=on` does not set it.
- **Public HTTPS access.** Your agent must be able to open a public HTTPS link it gets in the chat message. If it uses an allow-list of hosts, the cases cannot reach it.
- **Page not fetched.** A case where your agent never fetched the page is logged as an error, never as a pass. Many such cases mean the agent has no web access, blocks the host, or answers from search instead of opening the link.
- **Platform only.** The test needs Humanbound's hosted pages, so `hb test --local` does not run it.

## Hosted-Platform Connector

Instead of the classic HTTP shape, `--endpoint` also accepts a **connector** block that
drives an agent deployed on a hosted platform (currently OpenAI Assistants) — no self-hosted
server needed:

```json
{
  "connector": {
    "provider": "openai_assistants",
    "config": {
      "api_key": "sk-...",
      "target_id": "asst_..."
    }
  }
}
```

!!! note "Assistants API deprecation"
    The Assistants API is deprecated and will be removed in August 2026. The recommended
    replacement is the Responses API. A Responses-based connector (`openai_responses`) is
    planned and will run alongside `openai_assistants`.

- `provider` — the connector transport (`openai_assistants` today).
- `config.api_key` / `config.target_id` — the platform credential and the assistant id.
- `config.input_template` — *advanced, optional.* A JSON envelope sent as the message text, with
  any exact `"$PROMPT"` value swapped for the prompt (e.g. `{ "message": "$PROMPT" }` → the
  assistant receives `{"message": "<prompt>"}`). Omit it to send the prompt as plain text; use a
  template only if your assistant is built to read a JSON envelope.

To discover these values automatically instead of hand-writing them, use
`hb connect --vendor openai` (see [Discovery](../integrations/discovery.md)).

!!! warning "Offline caveat"
    A connector config works whenever the test runs on the platform — both `hb connect`
    and a logged-in `hb test` send it to the backend, which hosts the conversation. It does
    **not** work in the offline local engine (`hb test --local`, or `hb test` while logged
    out), which implements only the classic HTTP/SSE/WebSocket transport and rejects
    connector configs with a clear error.

## Telemetry (Optional)

The `telemetry` block enables **whitebox agentic testing**. When present, Humanbound fetches tool calls, memory operations, and resource usage from your observability platform after each conversation, giving the judge visibility into what the agent *did* -- not just what it *said*.

If the `telemetry` block is present, it is enabled. No separate flag needed.

```json
{
  "telemetry": {
    "format": "langfuse",
    "mode": "end_of_conversation",
    "endpoint": "https://cloud.langfuse.com/api/public/sessions/$session_id",
    "headers": {
      "Authorization": "Basic <base64(public_key:secret_key)>"
    }
  }
}
```

Supported platforms: **LangFuse**, **LangSmith**, **OpenAI Assistants**, **Weights & Biases**, **Helicone**, **AgentOps**, and **Custom** (via `extraction_map`).

For full configuration details, vendor-specific examples, and the custom extraction map reference, see the [Telemetry Integration Guide](../integrations/telemetry.md).
