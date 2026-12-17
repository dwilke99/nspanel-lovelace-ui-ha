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

LISTS = ("playlists", "favorites", "speakers")
SHORTCUTS = 3
SHORTCUT_ICONS = {"playlist": "playlist-music", "radio": "radio", "podcast": "podcast",
                  "album": "album", "artist": "account-music", "track": "music-note"}
# Fork: three distinct colours that go with the light blue of the other buttons
# (teal, amber, rose); a shortcut can set its own with color: [r, g, b].
SHORTCUT_COLORS = ([38, 166, 154], [255, 183, 77], [240, 98, 146])
FAVORITE_TYPES = ("playlist", "album", "artist", "radio", "track")
CACHE_SECONDS = 300
RETRY_SECONDS = 30
MAX_NAME = 22
# popupInSel keeps 900 characters per command; leave room for the header.
MAX_LIST_LENGTH = 780

_lock = RLock()
_items = {}          # (entity_id, kind) -> (expires, [(label, uri, media_type)])
_config_entries = {}  # entity_id -> config_entry_id
_cards = {}          # player entity_id -> media card config (shortcuts, speakerGroups)
_active = {}         # player entity_id -> leader of the chosen speaker group


def register_card(entity_id, config):
    _cards[entity_id] = config or {}


def shortcuts(entity_id):
    """Configured shortcuts of the media card, at most three."""
    result = []
    for number, item in enumerate((_cards.get(entity_id, {}).get("shortcuts") or [])[:SHORTCUTS]):
        if isinstance(item, dict) and item.get("media"):
            media_type = item.get("type", "playlist")
            color = item.get("color")
            if not (isinstance(color, list) and len(color) == 3):
                color = SHORTCUT_COLORS[number % len(SHORTCUT_COLORS)]
            result.append({"name": clean_name(item.get("name") or item["media"])[:10],
                           "media": str(item["media"]), "type": media_type,
                           "icon": item.get("icon") or SHORTCUT_ICONS.get(media_type, "play-circle"),
                           "color": color})
    return result


def speaker_groups(entity_id):
    """[(name, players)]: the first player plays, the others are joined to it."""
    groups = []
    for item in _cards.get(entity_id, {}).get("speakerGroups") or []:
        if isinstance(item, dict) and item.get("name"):
            players = [p for p in item.get("players") or [] if isinstance(p, str)]
            groups.append((clean_name(item["name"]), players or [entity_id]))
    return groups


def active_player(entity_id):
    """The player the card controls: the leader of the chosen speaker group."""
    return _active.get(entity_id, entity_id)


def _playing_set(leader):
    attributes = (ha.get_entity_data(leader) or {}).get("attributes") or {}
    return {leader} | set(attributes.get("group_members") or [])


def current_group(entity_id):
    playing = _playing_set(active_player(entity_id))
    for name, players in speaker_groups(entity_id):
        if players[0] == active_player(entity_id) and set(players) == playing:
            return name
    return ""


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
    if kind == "speakers":
        labels = [name for name, _ in speaker_groups(entity_id)]
        return f"{panel_id}~~{icon_color}~{kind}~{current_group(entity_id)}~{'?'.join(labels)}~"
    labels = [label for label, _, _ in get_items(entity_id, kind)]
    return f"{panel_id}~~{icon_color}~{kind}~~{'?'.join(labels)}~"


def handle(entity_id, suffix, btype, value):
    """Panel events for ids with a ?suffix. True when handled here."""
    if suffix.startswith("shortcut") and btype == "button":
        try:
            item = shortcuts(entity_id)[int(suffix[len("shortcut"):]) - 1]
        except (ValueError, IndexError):
            logging.error("Shortcut %s not configured for %s", suffix, entity_id)
            return True
        data = {"media_id": item["media"], "media_type": item["type"], "enqueue": "replace"}
        if not ha.call_service(entity_id, "music_assistant", "play_media", data):
            logging.error("Music Assistant shortcut %s failed on %s", item["media"], entity_id)
        return True
    if suffix == "speakers" and btype == "mode-speakers":
        set_group(entity_id, value)
        return True
    if suffix in ("playlists", "favorites") and btype == f"mode-{suffix}":
        play(entity_id, suffix, value)
        return True
    return False


def set_group(entity_id, value):
    try:
        name, players = speaker_groups(entity_id)[int(value)]
    except (TypeError, ValueError, IndexError):
        logging.error("No speaker group %s for %s", value, entity_id)
        return
    old_leader = active_player(entity_id)
    old_group = _playing_set(old_leader)
    leader, members = players[0], players[1:]
    if leader == old_leader:
        stale = old_group - set(players)
    else:
        # New leader: dissolve the old group and move the queue over.
        stale = old_group - {old_leader}
    for member in sorted(stale):
        ha.call_service(member, "media_player", "unjoin", {})
    if leader != old_leader:
        state = (ha.get_entity_data(old_leader) or {}).get("state")
        if state in ("playing", "paused"):
            ha.call_service(leader, "music_assistant", "transfer_queue",
                            {"source_player": old_leader, "auto_play": state == "playing"})
    if members:
        ha.call_service(leader, "media_player", "join", {"group_members": members})
    if leader == entity_id:
        _active.pop(entity_id, None)
    else:
        _active[entity_id] = leader
    logging.info("Speaker group of %s set to '%s' (%s)", entity_id, name, ", ".join(players))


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
