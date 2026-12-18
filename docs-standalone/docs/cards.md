# Cards

## Supported card types

- `cardEntities`
- `cardGrid`
- `cardGrid3` (fork, firmware 61)
- `cardQR`
- `cardPower`
- `cardMedia`
- `cardThermo`
- `cardAlarm`
- `cardUnlock`

## Common card keys

key | required | type | description
-- | -- | -- | --
`type` | yes | string | Card type.
`title` | no | string | Card title.
`key` | no | string | Navigation key used by `navigate.<key>`.

## `cardEntities`, `cardGrid` and `cardGrid3`

```yaml
- type: cardEntities
  title: Main
  key: main
  entities:
    - entity: light.kitchen
    - entity: navigate.settings
      icon: mdi:cog
```

- `entities` is required.
- `cardGrid` auto-switches to `cardGrid2` if more than 6 entities are present.
- Fork: `cardGrid3` shows four large tiles (2×2), for example for scenes. It needs display firmware 61 and shows at most 4 entities.

```yaml
- type: cardGrid3
  title: Szenen
  entities:
    - entity: scene.baden
      name: Baden
      icon: mdi:bathtub
```

## `cardQR`

```yaml
- type: cardQR
  title: Guest WiFi
  qrCode: "WIFI:S:myssid;T:WPA;P:mypassword;;"
  entities:
    - entity: iText.myssid
      name: SSID
      icon: mdi:wifi
```

Keys:

- `qrCode` optional (default value exists, but set it explicitly)
- supports optional `entity` / `entities`

## `cardPower`

```yaml
- type: cardPower
  title: Energy
  entities:
    - entity: sensor.house_power
    - entity: delete
    - entity: sensor.solar_power
```

Notes:

- `entities` is required.
- Set `speed` on each entity to control animation. It accepts numbers or Home Assistant templates, with or without the `ha:` prefix.
- Speeds are clamped to the TFT range of -120 to 120. Negative values reverse the flow; zero stops it. Invalid or unavailable values use zero. Fractional values are truncated toward zero.

```yaml
- type: cardPower
  title: Energy
  entities:
    - entity: sensor.house_power
    - entity: delete
    - entity: sensor.solar_power
      speed: '{{ states("sensor.solar_animation_speed") }}'
```

## `cardMedia`

```yaml
- type: cardMedia
  title: Living Room
  entity: media_player.living_room
  entities:
    - entity: light.ambient
    - entity: switch.tv_bias_light
```

Notes:

- Set `entity` to the main media entity; the editor requires it for media, thermostat, and alarm cards.
- Additional `entities` are rendered as action buttons on the bottom row.
- Fork: for a Music Assistant player the card adds two buttons, playlists and favourites, that open a list of the player's library and start the chosen entry. `musicAssistantLists: false` hides them. The bottom row holds six buttons in all.
- Fork: `shortcuts` and `speakerGroups` fill the rest of that row for Music Assistant players:

```yaml
- type: cardMedia
  title: Musik Bad
  entity: media_player.bath
  shortcuts:
    - {name: Bad, media: Bad, type: playlist}
    - {name: Radio, media: Radio Bob, type: radio}
    - {name: Podcast, media: Lage der Nation, type: podcast}
  speakerGroups:
    - {name: Nur Dusche, players: [media_player.bath]}
    - {name: Bad zusammen, players: [media_player.bath, media_player.tub]}
```

  The first player of a group plays and the others are joined to it.
  Shortcuts take an optional `icon` (e.g. `mdi:numeric-1-circle-outline`) and `color` (`[r, g, b]`); without a colour the three get teal, amber and rose.
- Fork: while the card's player is playing, the panel does not switch to the screensaver (`stayOnWhilePlaying: false` turns that off). Once playback stops, the normal `sleepTimeout` runs again.

## Fork: light effects with their own action

An `effectList` on a light entity may mix plain effect names with entries that call an action:

```yaml
- entity: light.ceiling_ring
  effectList:
    - {name: Party, service: aqara_advanced_lighting.set_dynamic_effect, data: {preset: t1m_party, turn_on: true}}
    - {name: Aus, service: aqara_advanced_lighting.stop_effect}
```

The light's `entity_id` is added to `data`. `effectList: []` hides the effect button.

## `cardThermo`

```yaml
- type: cardThermo
  title: Heating
  entity: climate.downstairs
  supported_modes: ["heat", "off"]
```

Keys:

- `entity` required
- `supported_modes` optional (filters shown HVAC mode buttons)

## `cardAlarm`

```yaml
- type: cardAlarm
  title: House Alarm
  entity: alarm_control_panel.house
  supported_modes: ["arm_home", "arm_away", "arm_night"]
```

Keys:

- `entity` required
- `supported_modes` optional

## `cardUnlock`

```yaml
- type: cardUnlock
  title: Admin
  pin: 1234
  destination: navigate.admin
```

Keys:

- `pin` required
- `destination` required

Typical target in `hiddenCards`:

```yaml
hiddenCards:
  - type: cardGrid
    key: admin
    title: Admin
    entities:
      - entity: switch.maintenance_mode
```

## Hidden-card navigation (4.8.5+)

Hidden cards retain their left-hand Back/Up button. Configure `navItem2` to add a right-hand button, for example a shortcut to a card with `key: home`:

```yaml
hiddenCards:
  - type: cardGrid
    title: Lights
    key: lights
    navItem2:
      entity: navigate.home
      icon: mdi:home
    entities:
      - entity: light.kitchen
```

Main cards continue to use automatic previous/next navigation.
