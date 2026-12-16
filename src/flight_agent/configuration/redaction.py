from typing import Any


def redact(value: Any, secrets: tuple[str, ...] = ()) -> Any:
    if isinstance(value, dict):
        protected = {"api_key", "apikey", "authorization", "key", "token", "password"}
        return {
            redact(str(key), secrets): "[redacted]"
            if str(key).lower() in protected
            else redact(item, secrets)
            for key, item in value.items()
        }
    if isinstance(value, (tuple, list)):
        return [redact(item, secrets) for item in value]
    if isinstance(value, str):
        for secret in sorted(set(filter(None, secrets)), key=len, reverse=True):
            value = value.replace(secret, "[redacted]")
    return value
