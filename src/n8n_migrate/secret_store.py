from __future__ import annotations

import keyring
from keyring import errors as keyring_errors

SERVICE_NAME = "n8n-migrate"


class SecretStoreError(Exception):
	"""Base exception for secret storage failures."""


class SecretNotFoundError(SecretStoreError):
	"""Raised when a referenced secret does not exist."""


def set_api_key(secret_name: str, api_key: str) -> None:
	"""Store an API key in the system keyring."""

	if not secret_name:
		raise SecretStoreError("Secret name is required.")

	if not api_key:
		raise SecretStoreError("API key is required.")

	try:
		keyring.set_password(SERVICE_NAME, secret_name, api_key)
	except keyring_errors.KeyringError as error:
		raise SecretStoreError(
			"Unable to store API key in keyring. Check keyring backend availability."
		) from error


def get_api_key(secret_name: str) -> str:
	"""Retrieve an API key from the system keyring."""

	if not secret_name:
		raise SecretStoreError("Secret name is required.")

	try:
		api_key = keyring.get_password(SERVICE_NAME, secret_name)
	except keyring_errors.KeyringError as error:
		raise SecretStoreError(
			"Unable to read API key from keyring. Check keyring backend availability."
		) from error

	if not api_key:
		raise SecretNotFoundError(f"No API key found for secret reference '{secret_name}'.")

	return api_key


def delete_api_key(secret_name: str) -> None:
	"""Delete an API key from the system keyring."""

	if not secret_name:
		raise SecretStoreError("Secret name is required.")

	try:
		keyring.delete_password(SERVICE_NAME, secret_name)
	except keyring_errors.PasswordDeleteError as error:
		raise SecretNotFoundError(
			f"No API key found for secret reference '{secret_name}'."
		) from error
	except keyring_errors.KeyringError as error:
		raise SecretStoreError(
			"Unable to delete API key from keyring. Check keyring backend availability."
		) from error
