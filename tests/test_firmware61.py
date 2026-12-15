"""Fork: behaviour of the add-on with the ioBroker display firmware 61."""
import unittest
from unittest.mock import Mock, patch

from test_appdaemon_compat import ha_cards, ha_control, load_panel
from libs.icon_mapping import get_icon_char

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


if __name__ == '__main__':
    unittest.main()
