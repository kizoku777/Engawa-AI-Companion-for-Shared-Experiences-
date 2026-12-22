#!/usr/bin/env python3
"""Single canonical visibility selector shared by G1 blind renderers.

The selector is sentinel-aware: when a row carries ``displayed_this_turn``
(including an explicit empty list after fail-closed duplicate suppression),
that field is authoritative and callers must never fall back to ``parsed``.
"""
from __future__ import annotations


def _as_event_list(value) -> list[dict]:
    if not isinstance(value, (list, tuple)):
        return []
    return [ev for ev in value if isinstance(ev, dict)]


def visible_events_for_row(row: dict) -> list[dict]:
    """Return the events that may be shown for one dialogue row.

    ``displayed_this_turn=[]`` is an explicit sentinel meaning "nothing was
    displayed"; it must not fall back to ``accepted`` or ``parsed``.
    """
    if not isinstance(row, dict):
        return []
    if "displayed_this_turn" in row and row["displayed_this_turn"] is not None:
        return _as_event_list(row["displayed_this_turn"])
    if "accepted" in row and row["accepted"] is not None:
        return _as_event_list(row["accepted"])
    return _as_event_list(row.get("parsed"))
