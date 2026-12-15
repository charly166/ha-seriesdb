"""Kleine Hilfsfunktionen."""
from __future__ import annotations

import unicodedata


def title_sort_key(title: str | None) -> str:
    """Sortierschlüssel für Titel.

    Ohne Groß-/Kleinschreibung, ohne Akzente und ohne führende Sonderzeichen:
    ``lower()`` allein sortiert nach Unicode-Codepunkt, deshalb landen Titel mit
    Akzentbuchstaben ("Éclair") oder einem führenden Anführungszeichen, Leer-
    oder unsichtbaren Zeichen (z.B. U+200B) hinter dem "Z".
    """
    decomposed = unicodedata.normalize("NFKD", title or "")
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    key = stripped.casefold()
    # Alles vor dem ersten Buchstaben/der ersten Ziffer ignorieren
    # (Interpunktion, Anführungszeichen, Leerraum, unsichtbare Steuerzeichen).
    start = next((i for i, c in enumerate(key) if c.isalnum()), len(key))
    return key[start:] or key
