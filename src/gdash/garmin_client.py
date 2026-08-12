"""Verbindung zu Garmin Connect über zwischengespeicherte Tokens.

Im Normalbetrieb wird nie ein Passwort angefasst: ``connect()`` lädt die
OAuth-Tokens aus ``~/.garminconnect`` (dasselbe Verzeichnis, das auch
``garmin_mcp`` benutzt — wer den Server schon eingerichtet hat, ist hier
sofort startklar) und meldet sich damit an.

``authenticate()`` ist der einmalige Sonderweg: einmal E-Mail, Passwort und
gegebenenfalls MFA-Code eingeben, danach liegen die Tokens auf der Platte und
halten rund ein halbes Jahr.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

DEFAULT_TOKENSTORE = "~/.garminconnect"


class GarminAuthError(RuntimeError):
    """Kein gültiges Token vorhanden — einmalige Anmeldung nötig."""


def tokenstore_path() -> Path:
    """Verzeichnis mit den gespeicherten Tokens."""

    return Path(os.environ.get("GARMINTOKENS", DEFAULT_TOKENSTORE)).expanduser()


def has_tokens() -> bool:
    store = tokenstore_path()
    if not store.is_dir():
        return False
    return any(store.iterdir())


def connect() -> Any:
    """Angemeldeten ``Garmin``-Client zurückgeben. Nutzt ausschließlich Tokens."""

    try:
        from garminconnect import Garmin
    except ModuleNotFoundError as exc:  # pragma: no cover - Abhängigkeit fehlt
        raise GarminAuthError(
            "Das Paket 'garminconnect' fehlt. Installieren mit: pip install garminconnect"
        ) from exc

    store = tokenstore_path()
    if not has_tokens():
        raise GarminAuthError(
            f"Keine Garmin-Tokens unter {store} gefunden.\n"
            "Einmalig anmelden mit:  python -m gdash.auth\n"
            "(oder den vorhandenen Tokenstore von garmin_mcp über die "
            "Umgebungsvariable GARMINTOKENS setzen)"
        )

    client = Garmin()
    try:
        client.login(str(store))
    except Exception as exc:  # noqa: BLE001 - Bibliothek wirft sehr verschiedene Typen
        raise GarminAuthError(
            f"Anmeldung mit den Tokens unter {store} fehlgeschlagen: {exc}\n"
            "Tokens laufen nach etwa einem halben Jahr ab. Neu anmelden mit: "
            "python -m gdash.auth"
        ) from exc
    return client


def authenticate(email: str | None = None, password: str | None = None) -> Path:
    """Einmalige interaktive Anmeldung; schreibt die Tokens auf die Platte."""

    import getpass

    try:
        from garminconnect import Garmin
    except ModuleNotFoundError as exc:  # pragma: no cover
        raise GarminAuthError(
            "Das Paket 'garminconnect' fehlt. Installieren mit: pip install garminconnect"
        ) from exc

    email = email or os.environ.get("GARMIN_EMAIL") or input("Garmin E-Mail: ").strip()
    password = password or os.environ.get("GARMIN_PASSWORD") or getpass.getpass("Passwort: ")

    def prompt_mfa() -> str:
        return input("MFA-Code: ").strip()

    client = Garmin(email=email, password=password, prompt_mfa=prompt_mfa)
    client.login()

    store = tokenstore_path()
    store.mkdir(parents=True, exist_ok=True)
    client.garth.dump(str(store))
    return store
