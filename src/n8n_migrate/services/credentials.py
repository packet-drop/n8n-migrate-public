from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable


class CredentialServiceError(Exception):
    """Raised when credential discovery or recreation fails."""


@dataclass(frozen=True)
class CredentialSummary:
    id: str
    name: str
    type: str


@dataclass(frozen=True)
class CredentialRecreationResult:
    source_id: str
    source_name: str
    credential_type: str
    destination_id: str
    status: str
    error_message: str = ""


def list_credentials(client: Any) -> list[CredentialSummary]:
    """Normalize credentials returned by the Public API without secret data."""

    items = client.list_credentials()
    results: list[CredentialSummary] = []
    for item in items:
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        credential_type = item.get("type") or item.get("credentialType")
        if not isinstance(credential_type, str) or not credential_type:
            continue
        results.append(
            CredentialSummary(
                id=str(item["id"]),
                name=str(item.get("name", item["id"])),
                type=credential_type,
            )
        )
    return results


def build_credential_payload(
    credential: CredentialSummary,
    data: dict[str, Any],
    *,
    destination_project_id: str | None = None,
) -> dict[str, Any]:
    """Build the strict destination credential create payload."""

    if not isinstance(data, dict) or not data:
        raise CredentialServiceError("Credential data is required.")
    payload: dict[str, Any] = {
        "name": credential.name,
        "type": credential.type,
        "data": data,
    }
    if destination_project_id:
        payload["projectId"] = destination_project_id
    return payload


def recreate_credential(
    destination_client: Any,
    credential: CredentialSummary,
    data: dict[str, Any],
    *,
    destination_project_id: str | None = None,
) -> CredentialRecreationResult:
    """Create one destination credential from values entered by the operator."""

    try:
        created = destination_client.create_credential(
            build_credential_payload(
                credential, data, destination_project_id=destination_project_id
            )
        )
        destination_id = created.get("id") if isinstance(created, dict) else None
        if destination_id is None:
            raise CredentialServiceError("Created credential response is missing an ID.")
        requires_auth = bool(
            created.get("authorizationRequired")
            or created.get("oauthAuthorizationRequired")
        )
        return CredentialRecreationResult(
            source_id=credential.id,
            source_name=credential.name,
            credential_type=credential.type,
            destination_id=str(destination_id),
            status="authorization-required" if requires_auth else "success",
        )
    except Exception as error:
        return CredentialRecreationResult(
            source_id=credential.id,
            source_name=credential.name,
            credential_type=credential.type,
            destination_id="",
            status="failed",
            error_message=_safe_credential_error(error, data),
        )


def collect_schema_values(
    schema: dict[str, Any],
    prompt: Callable[[str, bool], str],
    *,
    credential_type: str = "",
) -> dict[str, Any]:
    """Collect schema properties through a caller-provided, secret-safe prompt."""

    properties = schema.get("properties", schema)
    if schema_is_complex(schema):
        raise CredentialServiceError(
            "Credential schema contains conditional or composite rules."
        )
    if not isinstance(properties, dict):
        raise CredentialServiceError("Credential schema has no properties.")
    required_raw = schema.get("required", [])
    required = set(required_raw) if isinstance(required_raw, list) else set()
    aws_fields = {"region", "accessKeyId", "secretAccessKey"}
    is_aws = credential_type.casefold() == "aws"
    values: dict[str, Any] = {}
    for name, details in properties.items():
        if not isinstance(name, str) or not isinstance(details, dict):
            continue
        if is_aws and name not in aws_fields:
            continue
        if (
            name == "allowedDomains"
            and values.get("allowedHttpRequestDomains") != "domains"
        ):
            continue
        label = str(details.get("displayName") or details.get("title") or name)
        if name == "allowedHttpRequestDomains":
            label = (
                "Allowed HTTP Request Domains "
                "(source setting is unavailable; choose again)"
            )
        elif name == "allowedDomains":
            label = "Allowed Domains (source setting is unavailable; enter again)"
        elif credential_type == "httpQueryAuth" and name == "name":
            label = "Query parameter name (source value is unavailable; enter again)"
        enum_values = details.get("enum")
        if not is_aws and isinstance(enum_values, list) and enum_values:
            label += f" [{'/'.join(str(value) for value in enum_values)}]"
        raw = prompt(
            f"{label}{' (required)' if name in required else ' (optional)'}",
            _credential_field_is_sensitive(name, details),
        )
        if raw == "" and name not in required:
            continue
        if raw == "" and name in required:
            raise CredentialServiceError(f"Credential field '{name}' is required.")
        values[name] = _coerce_schema_value(raw, details.get("type"))
    return values


def _credential_field_is_sensitive(name: str, details: dict[str, Any]) -> bool:
    """Classify credential values without hiding ordinary configuration fields."""

    if details.get("format") in ("password", "secret"):
        return True
    type_options = details.get("typeOptions")
    if isinstance(type_options, dict) and bool(type_options.get("password")):
        return True
    normalized = "".join(character for character in name.casefold() if character.isalnum())
    return (
        normalized == "value"
        or normalized == "accesskeyid"
        or "password" in normalized
        or "secret" in normalized
        or "token" in normalized
        or "apikey" in normalized
        or "privatekey" in normalized
    )


def _coerce_schema_value(value: str, value_type: Any) -> Any:
    if value_type == "boolean":
        lowered = value.strip().lower()
        if lowered in ("true", "yes", "1"):
            return True
        if lowered in ("false", "no", "0"):
            return False
        raise CredentialServiceError("Boolean credential values must be true or false.")
    if value_type == "number":
        try:
            return float(value)
        except ValueError as error:
            raise CredentialServiceError("Credential value must be a number.") from error
    if value_type == "integer":
        try:
            return int(value)
        except ValueError as error:
            raise CredentialServiceError("Credential value must be an integer.") from error
    if value_type in ("object", "array"):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as error:
            raise CredentialServiceError(
                f"Credential value must be valid JSON {value_type}."
            ) from error
        if value_type == "object" and not isinstance(parsed, dict):
            raise CredentialServiceError("Credential value must be a JSON object.")
        if value_type == "array" and not isinstance(parsed, list):
            raise CredentialServiceError("Credential value must be a JSON array.")
        return parsed
    return value


def schema_is_complex(schema: dict[str, Any]) -> bool:
    """Return True when safe prompting requires evaluating JSON Schema branches."""

    return any(key in schema for key in ("allOf", "anyOf", "oneOf", "if", "then", "else"))


def parse_credential_data_json(raw: str) -> dict[str, Any]:
    """Parse operator-entered credential data without retaining or echoing it."""

    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise CredentialServiceError("Credential data must be valid JSON.") from error
    if not isinstance(value, dict) or not value:
        raise CredentialServiceError("Credential data must be a non-empty JSON object.")
    return value


def _safe_credential_error(error: Exception, data: dict[str, Any]) -> str:
    """Redact entered values if an API or validation error echoes request data."""

    message = str(error)
    secrets = list(_credential_strings(data))
    for secret in sorted(secrets, key=len, reverse=True):
        message = message.replace(secret, "[REDACTED]")
    return message


def _credential_strings(value: Any):
    if isinstance(value, dict):
        for nested in value.values():
            yield from _credential_strings(nested)
    elif isinstance(value, (list, tuple, set)):
        for nested in value:
            yield from _credential_strings(nested)
    elif isinstance(value, str) and value:
        yield value
