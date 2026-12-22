import unittest
from types import SimpleNamespace

from aetherloom.link_health import ProbeWindow, measure_peers, overview, peer_health
from aetherloom.web_desktop import Desktop


def readings(rtts, path="direct", bad=()):
    window = ProbeWindow()
    for i, rtt in enumerate(rtts):
        window.sent(i, path, i)
        if rtt is not None:
            window.replied(i, rtt)
        window.tick(i + .5, i not in bad)
    window.tick(len(rtts) + 3, True)
    return window


class QualityTests(unittest.TestCase):
    def test_deadline_and_pending_are_distinct(self):
        w = readings([20, 25, 20])
        w.sent(88, 'direct', 7)
        w.tick(9.99, True)
        self.assertEqual(peer_health([w])['loss'], 0)
        w.tick(10, True)
        self.assertEqual(peer_health([w])['loss'], 25)
        w.replied(88, 3010)
        self.assertEqual(peer_health([w])['loss'], 25)
        w.tick(68, True)
        self.assertIsNone(peer_health([w])['score'])
        self.assertIsNone(peer_health([w])['loss'])

    def test_jitter_does_not_compare_paths_or_streams(self):
        w = readings([18, 20, 18])
        for i in (8, 9):
            w.sent(i, 'relay', i)
            w.replied(i, 100 + (i-8)*2)
            w.tick(i+.5, True)
        q = peer_health([w, readings([300, 302])])
        self.assertEqual(q['jitter'], 2)
        self.assertEqual(q['latency'], 100)
        self.assertEqual(q['samples'], 7)

    def test_each_signal_contributes(self):
        perfect = peer_health([readings([20]*20)])
        self.assertEqual(perfect['score'], 100)
        for window in [readings([150]*20), readings([1, 39]*10), readings([20]*19+[None]),
                       readings([20]*20, bad=[4, 5])]:
            self.assertLess(peer_health([window])['score'], perfect['score'])
        w = readings([20]*5)
        w.interrupted = True
        w.tick(9, True)
        self.assertFalse(w.ticks[-1][1])
        w.tick(10, True)
        self.assertTrue(w.ticks[-1][1])

    def test_missing_and_extreme_loss(self):
        for rtts in [[], [30], [30, 25]]:
            self.assertIsNone(peer_health([readings(rtts)])['score'])
        self.assertEqual(peer_health([readings([None]*6)])['score'], 0)
        self.assertLess(peer_health([readings([20]*3+[None]*7)])['score'], 60)
        intermittent = peer_health([readings([20, None, 20, None]*4)])
        self.assertIsNone(intermittent["jitter"])
        self.assertEqual(intermittent["score"], 50)
        self.assertIsNone(overview([])['score'])

    def test_host_resistant_to_one_outlier_not_a_room_wide_outage(self):
        good = {'health': peer_health([readings([25]*10)])}
        poor = {'health': peer_health([readings([210, 325, None, 270, 190, None])])}
        self.assertLess(overview([poor])['score'], 60)
        group = overview([good]*5 + [poor, {}])
        self.assertGreaterEqual(group['score'], 96)
        self.assertEqual(group['latency'], 25)
        self.assertGreater(group['loss'], 0)
        self.assertEqual(group['rated'], 6)
        self.assertLess(overview([good]*2+[poor]*4)['score'], 60)

    def test_duplicate_streams_control_and_disconnect(self):
        def stream(sid, name, rtt):
            return SimpleNamespace(peer_id=name, session=sid, probes=readings([rtt]*10),
                                   network_only=False, done=SimpleNamespace(is_set=lambda:False),
                                   path_ready=lambda _:True, active="relay")
        links = [stream(1,'A',20), stream(2,'A',20), stream(3,'B',150), stream(4,'B',999)]
        links[-1].network_only=True
        values=measure_peers(links, 15)
        self.assertEqual(values['B']['latency'],150)
        d=SimpleNamespace(streams={s.session:dict(channel="network" if s.network_only else "data",
                          peer=s.peer_id,active_path="relay",relay_ready=True,
                          relay_rtt_ms=999 if s.network_only else 20) for s in links},
                          metrics=dict(peer_health=values), phase={},nat={},data={},presence_room=None,presence_count=None)
        net=Desktop._network(d)
        self.assertEqual(net['health']['latency'],85)
        self.assertEqual(net['health']['rated'],2)
        self.assertEqual(net['peers'][1]['relay_rtt_ms'],20)
        del d.streams[3]
        self.assertEqual(Desktop._network(d)['health']['score'],100)
        d.streams[5]=dict(channel="data", peer="B")
        self.assertEqual(Desktop._network(d)['health']['rated'],1)
        d.streams.clear()
        self.assertIsNone(Desktop._network(d)['health']['score'])
