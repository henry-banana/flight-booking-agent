# ADR 003 - Generic BYOK configuration

Status: Accepted in baseline v1.0.

## Context and decision

The CLI and file workflow share one resolver. Store non-secret profiles in `config.json` and saved keys in `auth.json` in the user's application directory, outside the checkout. A key is bound to a provider, API protocol and canonical endpoint. A profile chooses either a named environment variable or one saved credential. A bound key supplied in the current session overrides that selection. A selected source that cannot resolve fails with a diagnostic. See [SPEC-02](../../specs/02-configuration-and-llm.md).

Start with OpenAI-compatible Chat Completions, custom endpoints and custom model IDs. The wizard accepts a hidden key, can keep it for the current process, and writes a saved credential only after confirmation. File editing and noninteractive setup remain supported. A saved key is plaintext in the user's private application directory. An environment reference or an in-memory key avoids saving that key in the app's credential file.

## Pi reference

Reviewed local Git snapshot `d4259fac8` under the MIT license.

- `packages/coding-agent/src/core/model-runtime.ts` separates model definitions from an injected credential store.
- `packages/coding-agent/src/core/runtime-credentials.ts` overlays an in-memory credential on its store.
- `packages/coding-agent/src/cli/auth-login.ts` uses a terminal interface for hidden secret prompts.
- `packages/ai/src/auth/resolve.ts` resolves request credentials through one path.

The lab adopts separation, one resolution path and hidden entry. Its credential identity explicitly includes the endpoint and protocol. Its profile explicitly selects one credential source. The lab implements its own resolver and adapters.

## Consequences

A model change on the same connection can reuse a credential. An endpoint or protocol change requires a fresh binding. The CLI and benchmark can display the selected source and freeze non-secret settings. The application must protect its credential file and prevent a partial setup write from pairing one endpoint with another endpoint's key.
