# SPEC-02 - Configuration and LLM integration

REQ-10,07,12; AC-06,09,11. G01 is closed for design. See [ADR 003](../architecture/adr/003-configuration.md).

## Profiles and credential resolution

- Store non-secret profiles in `config.json` and saved keys in `auth.json` under the per-user application directory, outside the checkout. Use `%LOCALAPPDATA%/flight-agent` on Windows and `XDG_CONFIG_HOME/flight-agent` (default `~/.config/flight-agent`) on Linux/macOS. Sample files contain no credentials. A private `.env` in that directory may supply a named variable, with the process environment taking precedence for that name. Do not automatically load a project's `.env`.
- Profiles contain a name, provider label, `openai-compatible` protocol, base URL, model ID, inference settings and exactly one saved source: `env` with a variable name or `stored` with a credential reference. A session-only setup can resolve without a saved source. Resolve selected profile plus explicit non-secret overrides, then identify the exact connection. A session key explicitly bound to that connection wins. Otherwise use only the chosen profile source. If it is missing, malformed or bound elsewhere, fail with a diagnostic naming the source but omitting its value.
- Bind keys and environment references to `(provider_id, api_protocol, canonical_base_url)`. Normalize scheme and host case, default ports and an optional trailing slash while preserving the endpoint path. Validate the URL before resolving secrets. Reject embedded credentials, query, fragment and untrusted cleartext; allow loopback HTTP only by explicit opt-in. Do not append /v1 silently or forward authorization across origins. Changing the connection invalidates its old binding. Changing just the model keeps the binding.
- `resolve_config(sources: ConfigSources) -> LLMConfig | FakeConfig` returns one effective config. Offline mode uses `FakeConfig` and does not read credentials or require connectivity. `LLMConfig` includes provider ID, protocol, endpoint, model, key as `SecretStr`, temperature (default 0), timeout (30 s), retry limit (2) and output cap (1000 tokens). Display the selected source without its value.
- Use one validator for setup and file loading. Use hidden input; make test and save separate explicit choices. For updates write temporary siblings and atomically replace each file. Save a new credential binding before selecting it in a profile; keep the old binding usable if saving the profile fails. Apply directory and file access controls where supported. Saved keys are plaintext. Reset only selected owned settings and bindings, with confirmation. Keep keys out of argv, sample configs, exceptions, prompts, traces and manifests.

### Minimal file shape

A profile contains both the selected connection and a separate bound credential reference. The resolver compares these values before reading a key. Use explicit binding even for an environment reference. For example, a non-secret config file may contain:

```json
{
  "default_profile": "course-lab",
  "profiles": {
    "course-lab": {
      "provider_id": "course-gateway",
      "api_protocol": "openai-compatible",
      "base_url": "https://gateway.example.invalid/v1",
      "model": "example-model",
      "credential": {
        "source": "env",
        "name": "FLIGHT_AGENT_EXAMPLE_KEY",
        "binding": {
          "provider_id": "course-gateway",
          "api_protocol": "openai-compatible",
          "base_url": "https://gateway.example.invalid/v1"
        }
      }
    }
  }
}
```

With `source: stored`, use a `credential_id` in place of `name`. The corresponding `auth.json` entry holds its own connection binding and key. Compare the profile and stored binding to the effective connection. Session keys carry a binding in memory. An endpoint edited in the profile alone never moves an existing binding.

## Neutral model port (llm/contracts.py)
`Message(role, content, tool_calls, tool_call_id)`; `ToolCall(call_id: str, name: str, arguments: dict)`; `ModelReply(message: Message, usage: Usage | None, finish_reason: str | None)`; `Usage(input_tokens: int | None, output_tokens: int | None, total_tokens: int | None)`. `ModelPort.invoke(messages: Sequence[Message], tools: Sequence[ToolSchema], *, schema: dict | None=None) -> ModelReply`. Schema is optional request for structured planning/decision output; strict local validation always applies. Model may return zero/multiple calls; handle according to pattern specs. Do not store hidden reasoning. `ScriptedModel` consumes queued replies/errors, records inputs, raises explicit script exhaustion; deterministic tests assert actual calls. Framework model double should implement framework model interface (e.g. BaseChatModel) and drive native framework orchestration; do not substitute scratch loop in tests.

## Real adapters
`llm/native.py`: `OpenAICompatibleModel` uses native `openai` SDK Chat Completions; no LangChain import. `llm/framework.py`: factory for `ChatOpenAI` with same endpoint, model, settings and tool schema; normalize usage/events and use genuine LangChain/LangGraph runtime. Confirm exact installed API at the P03 offline gate; no API key or config included in prompts. Model calls instrumented including planning, repair, final synthesis and failed attempts. Disable automatic SDK retries if explicit shared retry policy used; count physical attempts and distinguish logical requests. Rate-limit transient 429 with bounded exponential backoff and jitter, honor Retry-After; no retry on auth, invalid model, quota exhaustion or permanent errors. FIT-AI docs supplied by user distinguish rate limit vs exhausted budget; use generic typed classification, not FIT special-case integration. Propagate ambiguous or missing usage as null, not zero. No automatic model fallback. Redacted endpoint/model/settings and metadata recorded per experiment.

## G03 live compatibility matrix
Opt-in `pytest -m live` or `config test`. Run authentication/basic completion, tool call arguments + matching tool-result feedback, multi-turn, planning JSON validation (native schema if supported, otherwise explicitly selected prompt+strict parse), usage capture, both adapters with same model, error classification. Do not simulate a PASS as live evidence. Record capabilities, selected structured-output mode and unsupported settings in manifest. Native tool calling required for benchmark; if unavailable block the live gate. The live gate is independent of P03 offline completion and gates P11 live execution. Both runtimes use equivalent schema mode; if native structured output unavailable use documented JSON prompt+bounded repair on both, never silent fallback mid-experiment. If model alias/backend version unknown, record as unknown and time window. If key absent, mark live gate BLOCKED; proceed with offline work only.

Acceptance: malformed URLs/config rejected; masked output contains no sentinel key even in errors; endpoint override cannot reuse old key; script exhaustion deterministic; timeout/rate-limit counts bounded; both adapters normalized to shared messages, with real verification separate. Source reference: user-provided FIT-AI documentation (updated 2026-11-03) describes OpenAI-compatible chat and tool use; this is not an executed capability test.
