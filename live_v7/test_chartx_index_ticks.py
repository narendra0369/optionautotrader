import hashlib
import hmac
import os
import struct
import time
import unittest
from unittest.mock import patch

from live_v7 import chartx_index_ticks as ticks
from live_v7 import chartx_ohlc_bridge as bridge


class TestIndexTicks(unittest.TestCase):
    def test_broker_packet(self):
        for symbol, (exchange, token) in ticks.INSTRUMENTS.items():
            packet = struct.pack('<BB25sqqq', 1, exchange, token.encode(), 7, 100000, 2512345)
            self.assertEqual(ticks.decode_tick(packet, 100), (symbol, {'time': 100000, 'price': 25123.45}))
            self.assertIsNone(ticks.decode_tick(packet, 131))
            self.assertIsNone(ticks.decode_tick(packet, 94))
            self.assertIsNone(ticks.decode_tick(packet[:-1], 100))
        self.assertIsNone(ticks.decode_tick(struct.pack('<BB25sqqq', 1, 3, b'99926037', 1, 100000, 1), 100))

    def test_route_signature_scope(self):
        now = int(time.time())
        secret = 'x' * 40
        session = {'jwt': 'test', 'apiKey': 'test', 'feed': 'test'}
        with patch.dict(os.environ, {'CHARTX_DATA_ACCESS_KEY': secret, 'CHARTX_BRIDGE_ENABLED': '1',
                                     'OPTIONX_OWNER_USER_ID': 'test'}), \
             patch.object(bridge.angel_gateway, '_clean_session', return_value=session):
            scope = 'chartx-ticks-v1:0'
            signature = hmac.new(secret.encode(), f'{scope}|FINNIFTY|1m|{now}'.encode(), hashlib.sha256).hexdigest()
            self.assertEqual(bridge.authenticate('FINNIFTY', '1m', str(now), signature, scope=scope), session)
            for wrong_scope in ('chartx-ohlc-v1', 'chartx-ticks-v1:123'):
                with self.assertRaises(PermissionError):
                    bridge.authenticate('FINNIFTY', '1m', str(now), signature, scope=wrong_scope)
