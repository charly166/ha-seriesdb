"""Kleine Hilfsfunktionen."""
from __future__ import annotations

import unicodedata


def title_sort_key(title: str | None) -> str:
    """Sortierschlüssel für Titel: ohne Groß-/Kleinschreibung und ohne Akzente.

    Damit steht "Éclair" bei "E" und nicht hinter "Z" (reines ``lower()``
    sortiert nach Unicode-Codepunkt, Akzentbuchstaben landen ganz am Ende).
    """
    decomposed = unicodedata.normalize("NFKD", title or "")
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.casefold()
