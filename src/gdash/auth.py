"""Einmalige Anmeldung: ``python -m gdash.auth``.

Danach liegen die OAuth-Tokens in ``~/.garminconnect`` und alles andere im
Projekt kommt ohne Passwort aus.
"""

from __future__ import annotations

import sys

from .garmin_client import GarminAuthError, authenticate, has_tokens, tokenstore_path


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    force = "--force" in argv

    if has_tokens() and not force:
        print(f"Es liegen bereits Tokens unter {tokenstore_path()}.")
        print("Neu anmelden erzwingen mit: python -m gdash.auth --force")
        return 0

    try:
        store = authenticate()
    except GarminAuthError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAbgebrochen.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - Anmeldung scheitert vielfältig
        print(f"Anmeldung fehlgeschlagen: {exc}", file=sys.stderr)
        return 1

    print(f"Angemeldet. Tokens liegen unter {store} und halten rund ein halbes Jahr.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
