"""Fork: playlists and favourites of Music Assistant players on the media card.

Firmware 61 shows them like the ioBroker script: two extra buttons on cardMedia
that open popupInSel. The popup's id is the player's iid with "?playlists" or
"?favorites" appended, and a choice comes back as mode-playlists / mode-favorites
with the index into the list.
"""
import logging
import re
import time
from threading import RLock

import libs.home_assistant as ha

LISTS = ("playlists", "favorites")
FAVORITE_TYPES = ("playlist", "album", "artist", "radio", "track")
CACHE_SECONDS = 300
RETRY_SECONDS = 30
MAX_NAME = 22
# popupInSel keeps 900 characters per command; leave room for the header.
MAX_LIST_LENGTH = 780

_lock = RLock()
_items = {}          # (entity_id, kind) -> (expires, [(label, uri, media_type)])
_config_entries = {}  # entity_id -> config_entry_id


def is_player(attributes):
    return bool((attributes or {}).get("mass_player_type"))


def split_list_id(panel_id):
    """'iid.X?playlists' -> ('iid.X', 'playlists'); anything else -> (panel_id, None)."""
    base, _, kind = (panel_id or "").partition("?")
    return (base, kind) if kind in LISTS else (panel_id, None)


def clean_name(name):
    # '~' and '?' separate fields and entries; symbols and emoji are not in the panel font.
    text = "".join(c for c in str(name or "") if c not in "~?" and ord(c) < 0x2000)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_NAME:
        text = text[:MAX_NAME - 1].rstrip() + "."
    return text


def _config_entry(entity_id):
    with _lock:
        if entity_id in _config_entries:
            return _config_entries[entity_id]
    result = ha.request({"type": "config/entity_registry/get", "entity_id": entity_id})
    entry = result.get("config_entry_id") if isinstance(result, dict) else None
    if entry:
        with _lock:
            _config_entries[entity_id] = entry
    return entry


def _fetch(entity_id, kind):
    entry = _config_entry(entity_id)
    if not entry:
        logging.error("No Music Assistant config entry found for %s", entity_id)
        return None
    queries = [("playlist", False)] if kind == "playlists" else [(t, True) for t in FAVORITE_TYPES]
    items = []
    for media_type, favorite in queries:
        data = {"config_entry_id": entry, "media_type": media_type, "limit": 100}
        if favorite:
            data["favorite"] = True
        response = ha.call_service_response("music_assistant", "get_library", data)
        if not response:
            return None
        for item in response.get("items") or []:
            label = clean_name(item.get("name"))
            if label and item.get("uri"):
                items.append((label, item["uri"], item.get("media_type", media_type)))
    length = 0
    for index, (label, _, _) in enumerate(items):
        length += len(label) + 1
        if length > MAX_LIST_LENGTH:
            logging.warning("Music Assistant %s of %s cut to %d entries for the panel", kind, entity_id, index)
            return items[:index]
    return items


def get_items(entity_id, kind):
    with _lock:
        cached = _items.get((entity_id, kind))
        if cached and cached[0] > time.monotonic():
            return cached[1]
    items = _fetch(entity_id, kind)
    expires = time.monotonic() + (CACHE_SECONDS if items is not None else RETRY_SECONDS)
    if items is None:
        items = cached[1] if cached else []
    with _lock:
        _items[(entity_id, kind)] = (expires, items)
    return items


def detail_payload(panel_id, entity_id, kind, icon_color):
    labels = [label for label, _, _ in get_items(entity_id, kind)]
    return f"{panel_id}~~{icon_color}~{kind}~~{'?'.join(labels)}~"


def play(entity_id, kind, value):
    items = get_items(entity_id, kind)
    try:
        label, uri, media_type = items[int(value)]
    except (TypeError, ValueError, IndexError):
        logging.error("No Music Assistant %s entry %s for %s", kind, value, entity_id)
        return False
    data = {"media_id": uri, "media_type": media_type, "enqueue": "replace"}
    ok = ha.call_service(entity_id, "music_assistant", "play_media", data)
    if ok:
        logging.info("Playing Music Assistant %s '%s' on %s", media_type, label, entity_id)
    else:
        logging.error("Music Assistant play_media failed for %s on %s", uri, entity_id)
    return ok
