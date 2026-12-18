"""Fork: behaviour of the add-on with the ioBroker display firmware 61."""
import unittest
from unittest.mock import Mock, patch

from test_appdaemon_compat import ha_cards, ha_control, load_panel
from libs.icon_mapping import get_icon_char
from libs.helper import rgb_dec565

HA = ha_cards.libs.home_assistant

LIGHT = {'entity_id': 'light.ring', 'state': 'on',
         'attributes': {'effect_list': ['Blink', 'Rainbow'], 'supported_color_modes': ['hs']}}
CLIMATE = {'entity_id': 'climate.bath', 'state': 'heat',
           'attributes': {'hvac_modes': ['auto', 'heat', 'off'], 'preset_modes': ['boost', 'none'],
                          'preset_mode': 'none', 'current_temperature': 22.4, 'temperature': 21,
                          'min_temp': 5, 'max_temp': 30, 'target_temp_step': 0.5, 'hvac_action': 'idle',
                          'friendly_name': 'Bath'}}


class Firmware61PanelTests(unittest.TestCase):
    def setUp(self):
        self.cache = patch.dict(HA.home_assistant_entity_state_cache,
                                {'light.ring': LIGHT, 'climate.bath': CLIMATE}, clear=True)
        self.cache.start()
        self.module, self.panel = load_panel()
        panel = self.panel
        panel.settings = {'locale': 'en_US', 'screensaver': {}}
        panel.model = 'eu'
        panel.screensaver = ha_cards.Screensaver('en_US', {'type': 'screensaver', 'entities': []}, panel)
        self.first = ha_cards.EntitiesCard('en_US', {'type': 'cardEntities', 'title': 'First', 'entities': []}, panel)
        self.lights = ha_cards.EntitiesCard('en_US', {'type': 'cardEntities', 'title': 'Lights',
                                                      'entities': [{'entity': 'light.ring'}]}, panel)
        panel.cards = {self.first.iid: self.first, self.lights.iid: self.lights}
        panel.hidden_cards = {}
        panel.current_card = self.lights
        panel.privious_cards = [self.first]
        panel._active_detail = None
        panel._last_detail_payload = None

    def tearDown(self):
        self.cache.stop()

    def messages(self):
        return [call.args[0][1] for call in self.panel.msg_out_queue.put.call_args_list]

    def test_closing_a_popup_stays_on_the_card(self):
        self.panel.customrecv_event_callback('event,buttonPress2,popupLight,bExit')
        self.assertIs(self.panel.current_card, self.lights)
        self.assertEqual(self.panel.privious_cards, [self.first])
        self.assertEqual(self.messages()[0], 'pageType~cardEntities')

    def test_effect_choice_after_popup_exit_sets_effect(self):
        iid = self.lights.entities[0].iid
        with patch.object(HA, 'call_service', return_value=True) as call:
            # Firmware 61 sends bExit and the choice together when an entry is tapped.
            self.panel.customrecv_event_callback('event,buttonPress2,popupInSel,bExit')
            self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid},mode-light,1')
        call.assert_called_once_with(entity_name='light.ring', domain='light', service='turn_on',
                                     service_data={'effect': 'Rainbow'})

    def test_effect_entry_with_own_action(self):
        self.lights.entities[0].config['effectList'] = [
            'Rainbow', {'name': 'Party', 'service': 'aqara_advanced_lighting.set_dynamic_effect',
                        'data': {'preset': 't1m_party', 'turn_on': True}}]
        iid = self.lights.entities[0].iid
        self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid}')
        self.assertTrue(self.messages()[-1].endswith('~Rainbow?Party~'))
        with patch.object(HA, 'call_service', return_value=True) as call:
            self.panel.customrecv_event_callback('event,buttonPress2,popupInSel,bExit')
            self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid},mode-light,1')
        call.assert_called_once_with(entity_name=None, domain='aqara_advanced_lighting',
                                     service='set_dynamic_effect',
                                     service_data={'entity_id': 'light.ring', 'preset': 't1m_party',
                                                   'turn_on': True})

    def test_empty_effect_list_hides_effect_button(self):
        iid = self.lights.entities[0].iid
        on = {**LIGHT, 'state': 'on', 'attributes': {**LIGHT['attributes'], 'brightness': 100}}
        with patch.dict(HA.home_assistant_entity_state_cache, {'light.ring': on}):
            self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupLight,iid.{iid}')
            self.assertTrue(self.messages()[-1].endswith('~enable'))
            self.lights.entities[0].config['effectList'] = []
            self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupLight,iid.{iid}')
            self.assertTrue(self.messages()[-1].endswith('~disable'))

    def test_unknown_iid_is_logged_not_raised(self):
        with patch.object(HA, 'call_service', return_value=True) as call, self.assertLogs(level='ERROR'):
            self.panel.customrecv_event_callback('event,buttonPress2,iid.missing,mode-light,0')
        call.assert_not_called()

    def test_insel_paging_report_is_not_answered(self):
        iid = self.lights.entities[0].iid
        self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid}')
        self.assertEqual(len(self.messages()), 1)
        self.assertTrue(self.messages()[0].startswith('entityUpdateDetail2~'))
        self.panel.msg_out_queue.reset_mock()
        self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid},bModeNext,0')
        self.assertEqual(self.messages(), [])


class Firmware61GridTests(unittest.TestCase):
    def test_grid3_shows_four_large_tiles_and_runs_scenes(self):
        scene = {'entity_id': 'scene.bath', 'state': 'scening', 'attributes': {'friendly_name': 'Baden'}}
        with patch.dict(HA.home_assistant_entity_state_cache, {'scene.bath': scene}, clear=True):
            module, panel = load_panel()
            panel.settings = {'locale': 'en_US', 'screensaver': {}}
            panel.model = 'eu'
            panel.screensaver = ha_cards.Screensaver('en_US', {'type': 'screensaver', 'entities': []}, panel)
            panel._active_detail = None
            panel._last_detail_payload = None
            _, card = ha_cards.card_factory('en_US', {'type': 'cardGrid3', 'title': 'Szenen', 'entities': [
                {'entity': 'scene.bath', 'name': 'Baden', 'font': 'large'}]}, panel)
            self.assertEqual(card.type, 'cardGrid3')
            panel.cards = {card.iid: card}
            panel.hidden_cards = {}
            panel.current_card = card
            panel.privious_cards = []
            panel.render_current_page(switchPages=True)
            sent = [c.args[0][1] for c in panel.msg_out_queue.put.call_args_list]
            self.assertEqual(sent[0], 'pageType~cardGrid3')
            tile = sent[-1].split('~')[14:19]
            self.assertEqual(tile[0], 'button')
            self.assertTrue(tile[2].endswith('\u00ac3'))
            self.assertEqual(tile[4], 'Baden')
            iid = card.entities[0].iid
            with patch.object(HA, 'call_service', return_value=True) as call:
                panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid},button')
            call.assert_called_once_with(entity_name='scene.bath', domain='scene', service='turn_on',
                                         service_data={})


class Firmware61ControlTests(unittest.TestCase):
    def test_media_shuffle_uses_shuffle_set(self):
        player = {'state': 'playing', 'attributes': {'shuffle': False}}
        with patch.object(HA, 'get_entity_data', return_value=player), \
                patch.object(HA, 'call_service', return_value=True) as call:
            ha_control.handle_buttons('media_player.bath', 'media-shuffle', None)
        call.assert_called_once_with(entity_name='media_player.bath', domain='media_player',
                                     service='shuffle_set', service_data={'shuffle': True})

    def test_effect_list_from_config_needs_no_state(self):
        with patch.object(HA, 'get_entity_data', return_value=None), \
                patch.object(HA, 'call_service', return_value=True) as call:
            ha_control.handle_buttons('light.ring', 'mode-light', '0', entity_config={'effectList': ['Fire']})
        call.assert_called_once_with(entity_name='light.ring', domain='light', service='turn_on',
                                     service_data={'effect': 'Fire'})

    def test_boost_button_toggles_preset(self):
        for current, expected in (('none', 'boost'), ('boost', 'none')):
            data = {'attributes': {'preset_modes': ['boost', 'none'], 'preset_mode': current}}
            with patch.object(HA, 'get_entity_data', return_value=data), \
                    patch.object(HA, 'call_service', return_value=True) as call:
                ha_control.handle_buttons('climate.bath', 'hvac_action', 'boost')
            call.assert_called_once_with(entity_name='climate.bath', domain='climate', service='set_preset_mode',
                                         service_data={'preset_mode': expected})

    def test_hvac_mode_buttons_unchanged(self):
        with patch.object(HA, 'call_service', return_value=True) as call:
            ha_control.handle_buttons('climate.bath', 'hvac_action', 'auto')
        call.assert_called_once_with(entity_name='climate.bath', domain='climate', service='set_hvac_mode',
                                     service_data={'hvac_mode': 'auto'})


class Firmware61ThermoTests(unittest.TestCase):
    def render(self, state):
        panel = Mock(model='eu', temp_unit='celsius', msg_out_queue=Mock(), sendTopic='t')
        with patch.dict(HA.home_assistant_entity_state_cache, {'climate.bath': state}, clear=True):
            card = ha_cards.ClimateCard('en_US', {'type': 'cardThermo', 'entity': 'climate.bath'}, panel)
            card.gen_nav = Mock(return_value='~'.join([''] * 12))
            card.render()
        return panel.msg_out_queue.put.call_args.args[0][1].split('~')

    def buttons(self, fields):
        # entityUpd~title~12 nav fields~iid~current~dest~state~min~max~step = fields 0..20, then 8 buttons
        return [fields[21 + 4 * i:25 + 4 * i] for i in range(8)]

    def test_boost_thermostat_gets_iobroker_buttons(self):
        shown = [b for b in self.buttons(self.render(CLIMATE)) if b[0]]
        self.assertEqual([b[3] for b in shown], ['auto', 'heat', 'off', 'boost'])
        self.assertEqual([b[0] for b in shown[:2]], [get_icon_char('alpha-a-circle'), get_icon_char('alpha-m-circle')])
        self.assertEqual(shown[3][0], get_icon_char('fast-forward-60'))
        self.assertTrue(all(b[2] == '1' for b in shown))
        inactive = ha_cards.THERMO_INACTIVE_COLOR
        self.assertEqual([int(b[1]) for b in shown], [inactive, 64512, inactive, inactive])

    def test_active_boost_is_coloured(self):
        state = {**CLIMATE, 'attributes': {**CLIMATE['attributes'], 'preset_mode': 'boost'}}
        shown = [b for b in self.buttons(self.render(state)) if b[0]]
        self.assertEqual(int(shown[3][1]), ha_cards.THERMO_BOOST_COLOR)

    def test_thermostat_without_boost_keeps_upstream_icons(self):
        attributes = {k: v for k, v in CLIMATE['attributes'].items() if not k.startswith('preset')}
        shown = [b for b in self.buttons(self.render({**CLIMATE, 'attributes': attributes})) if b[0]]
        self.assertEqual([b[3] for b in shown], ['auto', 'heat', 'off'])
        self.assertEqual(shown[1][0], get_icon_char('fire'))


MA_PLAYER = {'entity_id': 'media_player.bath', 'state': 'idle',
             'attributes': {'mass_player_type': 'player', 'supported_features': 8320575, 'volume_level': 0.3,
                            'source': 'Music Assistant Queue', 'source_list': [], 'shuffle': False,
                            'friendly_name': 'Bath'}}
LIBRARY = {'playlist': [{'name': 'Morning \U0001F31E Mix', 'uri': 'library://playlist/1', 'media_type': 'playlist'},
                        {'name': 'Rock?~Classics', 'uri': 'library://playlist/2', 'media_type': 'playlist'}]}


def fake_library(domain, service, data, timeout=3.0):
    if data.get('favorite'):
        return {'items': [{'name': 'Radio Bob', 'uri': 'library://radio/7', 'media_type': 'radio'}]
                if data['media_type'] == 'radio' else []}
    return {'items': LIBRARY.get(data['media_type'], [])}


class MusicAssistantListTests(unittest.TestCase):
    def setUp(self):
        ma = self.ma = ha_cards.libs.music_assistant
        ma._items.clear()
        ma._cards.clear()
        ma._active.clear()
        ma._config_entries.clear()
        self.cache = patch.dict(HA.home_assistant_entity_state_cache, {'media_player.bath': MA_PLAYER}, clear=True)
        self.cache.start()
        self.patches = [patch.object(HA, 'request', return_value={'config_entry_id': 'entry1'}),
                        patch.object(HA, 'call_service_response', side_effect=fake_library)]
        for p in self.patches:
            p.start()
        self.module, self.panel = load_panel()
        panel = self.panel
        panel.settings = {'locale': 'de_DE', 'screensaver': {}}
        panel.model = 'eu'
        panel.screensaver = ha_cards.Screensaver('de_DE', {'type': 'screensaver', 'entities': []}, panel)
        self.card = ha_cards.MediaCard('de_DE', {'type': 'cardMedia', 'title': 'Musik Bad',
                                                 'entity': 'media_player.bath'}, panel)
        self.card.gen_nav = Mock(return_value='~'.join([''] * 12))
        panel.cards = {self.card.iid: self.card}
        panel.hidden_cards = {}
        panel.current_card = self.card
        panel.privious_cards = []
        panel._active_detail = None
        panel._last_detail_payload = None

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.cache.stop()

    def messages(self):
        return [call.args[0][1] for call in self.panel.msg_out_queue.put.call_args_list]

    def test_media_card_offers_playlists_and_favorites(self):
        self.card.render()
        message = self.messages()[-1]
        iid = self.card.entities[0].iid
        self.assertIn(f'~input_sel~iid.{iid}?playlists~{get_icon_char("playlist-play")}~', message)
        self.assertIn(f'~input_sel~iid.{iid}?favorites~', message)
        self.assertIn('~Playlisten~', message)
        self.assertLess(len(message), 600)

    def test_buttons_can_be_switched_off(self):
        self.card.config['musicAssistantLists'] = False
        self.card.render()
        self.assertNotIn('?playlists', self.messages()[-1])

    def test_popup_lists_cleaned_names_and_choice_plays(self):
        iid = self.card.entities[0].iid
        self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid}?playlists')
        self.assertEqual(self.messages()[-1].split('~')[1:2], [f'iid.{iid}?playlists'])
        self.assertTrue(self.messages()[-1].endswith('~playlists~~Morning Mix?RockClassics~'))
        with patch.object(HA, 'call_service', return_value=True) as call:
            self.panel.customrecv_event_callback('event,buttonPress2,popupInSel,bExit')
            self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid}?playlists,mode-playlists,1')
        call.assert_called_once_with('media_player.bath', 'music_assistant', 'play_media',
                                     {'media_id': 'library://playlist/2', 'media_type': 'playlist',
                                      'enqueue': 'replace'})

    def test_favorites_cover_all_media_types(self):
        iid = self.card.entities[0].iid
        self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid}?favorites')
        self.assertTrue(self.messages()[-1].endswith('~favorites~~Radio Bob~'))

    def test_long_lists_are_cut_to_fit_the_popup(self):
        many = [{'name': f'Playlist number {i:03d} with long name', 'uri': f'u{i}'} for i in range(100)]
        with patch.dict(LIBRARY, {'playlist': many}):
            items = self.ma.get_items('media_player.bath', 'playlists')
        self.assertLessEqual(sum(len(label) + 1 for label, _, _ in items), self.ma.MAX_LIST_LENGTH)
        self.assertTrue(all(len(label) <= self.ma.MAX_NAME for label, _, _ in items))


    def configure(self, **config):
        self.card.config.update(config)
        self.ma.register_card('media_player.bath', self.card.config)

    def test_full_bottom_row_with_groups_and_shortcuts(self):
        self.configure(speakerGroups=[{'name': 'Nur Dusche', 'players': ['media_player.bath']},
                                      {'name': 'Bad zusammen', 'players': ['media_player.bath', 'media_player.tub']}],
                       shortcuts=[{'name': 'Bad', 'media': 'Bad'},
                                  {'name': 'Radio Bob', 'media': 'Radio Bob', 'type': 'radio'},
                                  {'name': 'Podcast', 'media': 'Lage der Nation', 'type': 'podcast'}])
        self.card.render()
        fields = self.messages()[-1].split('~')
        slots = [fields[i:i + 6] for i in range(len(fields)) if fields[i] in ('input_sel', 'button', 'media_pl')
                 and i > 20]
        self.assertEqual([s[1].split('?')[1] for s in slots],
                         ['speakers', 'playlists', 'favorites', 'shortcut1', 'shortcut2', 'shortcut3'])
        self.assertEqual(slots[0][4], 'Nur Dusche')
        self.assertEqual(slots[4][2], get_icon_char('radio'))
        self.assertLess(len(self.messages()[-1]), 600)

    def test_shortcut_plays_configured_media(self):
        self.configure(shortcuts=[{'name': 'Radio', 'media': 'Radio Bob', 'type': 'radio'}])
        iid = self.card.entities[0].iid
        with patch.object(HA, 'call_service', return_value=True) as call:
            self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid}?shortcut1,button')
        call.assert_called_once_with('media_player.bath', 'music_assistant', 'play_media',
                                     {'media_id': 'Radio Bob', 'media_type': 'radio', 'enqueue': 'replace'})

    def test_shortcuts_get_distinct_colours_and_own_colour_wins(self):
        self.configure(shortcuts=[{'name': '1', 'media': 'Kurzwahl 1'}, {'name': '2', 'media': 'Kurzwahl 2'},
                                  {'name': '3', 'media': 'Kurzwahl 3', 'color': [255, 0, 0]}])
        self.card.render()
        message = self.messages()[-1]
        iid = self.card.entities[0].iid
        colours = [message.split(f'iid.{iid}?shortcut{n}~')[1].split('~')[1] for n in (1, 2, 3)]
        self.assertEqual(colours, [str(rgb_dec565(self.ma.SHORTCUT_COLORS[0])),
                                   str(rgb_dec565(self.ma.SHORTCUT_COLORS[1])),
                                   str(rgb_dec565([255, 0, 0]))])

    def test_play_pause_change_reloads_the_page(self):
        self.card.render()
        self.card.render()
        self.assertNotIn('pageType~cardMedia', self.messages())
        with patch.dict(HA.home_assistant_entity_state_cache, {'media_player.bath': {**MA_PLAYER, 'state': 'playing'}}):
            self.card.render()
        self.assertEqual(self.messages()[-2], 'pageType~cardMedia')
        self.assertIn(get_icon_char('pause'), self.messages()[-1])

    def test_display_stays_on_while_music_plays(self):
        timeouts = lambda: [m for m in self.messages() if m.startswith('timeout~')]
        self.panel.settings['sleepTimeout'] = 20
        self.panel._sent_sleep_timeout = 20
        playing = {**MA_PLAYER, 'state': 'playing'}
        with patch.dict(HA.home_assistant_entity_state_cache, {'media_player.bath': playing}):
            self.panel.render_current_page(switchPages=True)
            self.panel.ha_event_callback('media_player.bath')
        self.assertEqual(timeouts(), ['timeout~0'])
        self.panel.ha_event_callback('media_player.bath')
        self.assertEqual(timeouts(), ['timeout~0', 'timeout~20'])
        self.card.config['stayOnWhilePlaying'] = False
        with patch.dict(HA.home_assistant_entity_state_cache, {'media_player.bath': playing}):
            self.panel.ha_event_callback('media_player.bath')
        self.assertEqual(timeouts(), ['timeout~0', 'timeout~20'])

    def test_speaker_groups_join_unjoin_and_switch_leader(self):
        self.configure(speakerGroups=[{'name': 'Nur Dusche', 'players': ['media_player.bath']},
                                      {'name': 'Nur Wanne', 'players': ['media_player.tub']},
                                      {'name': 'Alle', 'players': ['media_player.bath', 'media_player.tub',
                                                                   'media_player.hall']}])
        iid = self.card.entities[0].iid
        tub = {'entity_id': 'media_player.tub', 'state': 'idle',
               'attributes': {'media_title': 'Tub song', 'volume_level': 0.5, 'supported_features': 0}}
        joined = {**MA_PLAYER, 'state': 'playing',
                  'attributes': {**MA_PLAYER['attributes'], 'group_members': ['media_player.bath', 'media_player.tub']}}
        with patch.dict(HA.home_assistant_entity_state_cache, {'media_player.bath': joined, 'media_player.tub': tub}):
            self.panel.customrecv_event_callback(f'event,pageOpenDetail,popupInSel,iid.{iid}?speakers')
            self.assertTrue(self.messages()[-1].endswith('~speakers~~Nur Dusche?Nur Wanne?Alle~'))
            with patch.object(HA, 'call_service', return_value=True) as call:
                self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid}?speakers,mode-speakers,2')
            call.assert_called_once_with('media_player.bath', 'media_player', 'join',
                                         {'group_members': ['media_player.tub', 'media_player.hall']})
            with patch.object(HA, 'call_service', return_value=True) as call:
                self.panel.customrecv_event_callback(f'event,buttonPress2,iid.{iid}?speakers,mode-speakers,1')
            self.assertEqual([c.args for c in call.call_args_list], [
                ('media_player.tub', 'media_player', 'unjoin', {}),
                ('media_player.tub', 'music_assistant', 'transfer_queue',
                 {'source_player': 'media_player.bath', 'auto_play': True})])
            # The card now shows and controls the tub player.
            self.card.render()
            fields = self.messages()[-1].split('~')
            self.assertEqual(fields[14:16], ['media_player.tub', 'Tub song'])
            self.assertIn('media_player.tub', self.card.get_entities())


if __name__ == '__main__':
    unittest.main()
