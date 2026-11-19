import time
import unittest
from server import SERVICE, STREAM_TTL_SECONDS, cps_events, dispatch, safe

class QueensTests(unittest.TestCase):
    def test_safety(self):
        self.assertFalse(safe((0,),0)); self.assertFalse(safe((0,),1)); self.assertTrue(safe((0,),2))
    def test_lazy_open_and_limits(self):
        opened=SERVICE.open({'size':4}); ident=opened['stream_id']
        self.assertFalse(SERVICE.streams[ident].done)
        one=SERVICE.next({'stream_id':ident,'limit':1}); self.assertEqual(len(one['events']),1)
        many=SERVICE.next({'stream_id':ident,'limit':32}); self.assertLessEqual(len(many['events']),32)
    def test_all_eight_queens_solutions(self):
        solutions=[tuple(e['board']) for e in cps_events(8) if e['event']=='solution']
        self.assertEqual(len(solutions),92); self.assertEqual(len(set(solutions)),92)
    def test_event_kinds_and_done(self):
        events=list(cps_events(4)); self.assertEqual(events[-1],{'event':'done'})
        self.assertTrue({'try','place','reject','backtrack','solution','done'} <= {e['event'] for e in events})
    def test_close_and_unknown(self):
        ident=SERVICE.open({'size':4})['stream_id']; self.assertEqual(SERVICE.close({'stream_id':ident}),{'closed':True})
        with self.assertRaises(Exception): SERVICE.next({'stream_id':ident,'limit':1})
    def test_done_releases_iterator_and_repeats(self):
        ident = SERVICE.open({'size':4})['stream_id']
        while not SERVICE.next({'stream_id':ident, 'limit':32})['done']: pass
        self.assertIsNone(SERVICE.streams[ident].iterator)
        self.assertEqual(SERVICE.next({'stream_id':ident, 'limit':1}), {'events':[], 'done':True})
    def test_expiration_and_rpc_validation(self):
        ident=SERVICE.open({'size':4})['stream_id']; SERVICE.streams[ident].touched=time.monotonic()-STREAM_TTL_SECONDS-1
        with self.assertRaises(Exception): SERVICE.next({'stream_id':ident,'limit':1})
        self.assertEqual(dispatch({'jsonrpc':'2.0','method':'missing','params':{},'id':1})['error']['code'], -32601)
        self.assertEqual(dispatch({'jsonrpc':'1.0','method':'queens.open','params':{},'id':1})['error']['code'], -32600)
        self.assertEqual(dispatch({'jsonrpc':'2.0','method':'queens.open','params':{'size':3},'id':1})['error']['code'], -32602)
        self.assertIsNone(dispatch({'jsonrpc':'2.0','method':'service.health','params':{}}))
