"""启动整库检查。真实合成、缓存和播放总线，两个 Android 池使用替身。"""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from audio_gates import B, BUS, FakeOut, ROOT, S, V, fake_backend
from danzhu.audio import bank


class FailFirstLaunch(FakeOut):
    failed = False

    def prime(self, name, path):
        if name == 'launch' and not self.failed:
            self.failed = True
            raise RuntimeError('first load rejected')
        super().prime(name, path)


class StartupSound(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix='danzhu_audio_')
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        cache = patch.object(B, '_sfx_cache_dir', return_value=d.name)
        cache.start()
        self.addCleanup(cache.stop)
        self.addCleanup(S.shared_rng().setstate, S.shared_rng().getstate())

    def launch(self, out):
        with fake_backend(out):
            s = BUS.Sfx(sync=True)
        self.addCleanup(s.close)
        self.assertEqual(s._ready_winner, '闸门')
        self.assertEqual(out.probe_calls, 0)
        self.assertEqual(out.loaded_count(), 101)
        self.assertEqual(out.gate_expected(), 101)
        self.assertEqual(out.gate_ready_count(), 101)
        self.assertEqual(s.named, set(bank.NAMES) | set(V._voice_files()))
        return s

    def test_waves_and_variants(self):
        reference = json.loads((Path(ROOT)/'tests/golden/bank.json').read_text(encoding='utf8'))
        full = S.bake_bank()
        full.pop('flight')
        rng = S.shared_rng().getstate()
        sequence = [S.pick_peg_variant(.5) for _ in range(128)]
        pcm, _ = bank.load(pcm=True)
        self.assertEqual(tuple(pcm), tuple(full))
        self.assertEqual(len(pcm), 40)
        for name, data in pcm.items():
            self.assertEqual(data, full[name], name)
            self.assertEqual(hashlib.sha1(data).hexdigest(), reference[name]['sha1'], name)
        self.assertEqual(S.shared_rng().getstate(), rng)
        self.assertEqual([S.pick_peg_variant(.5) for _ in range(128)], sequence)
        S.shared_rng().seed(S.SFX_SEED)
        with patch.object(BUS, 'iter_bank', side_effect=AssertionError('unexpected synthesis')):
            cold = self.launch(FakeOut())
            self.assertTrue(cold.bundled and not cold.cached)
            self.assertEqual(S.shared_rng().getstate(), rng)
            S.shared_rng().seed(S.SFX_SEED)
            warm_rng = S.shared_rng().getstate()
            warm = self.launch(FakeOut())
            self.assertTrue(warm.bundled and warm.cached)
            self.assertEqual(S.shared_rng().getstate(), warm_rng)

    def test_first_shot_and_overlap(self):
        out = FailFirstLaunch()
        s = self.launch(out)
        self.assertTrue(out.failed and s.bundled)
        for name in ('launch', 'peg0', 'voice_bet_1', 'win0'):
            self.assertTrue(s.play(name, .7))
        self.assertEqual([n for n, gain in out._sp.audible],
                         ['launch.wav', 'peg0.wav', 'win0.wav'])
        self.assertEqual(out._sp2.audible, [('voice_bet_1.wav', .7)])
        self.assertEqual(out._play_missed, 0)
        self.launch(FakeOut())

    def test_early_latched_callback(self):
        out = FakeOut()
        with fake_backend(out):
            s = BUS.Sfx(start_now=False)
        self.addCleanup(s.close)
        s._bake_named()
        out._gate2.ready.remove(61)
        # 模拟旧 Java 代码已经锁存真值。最后一条回调在第三次轮询才到。
        checks = []
        def latched():
            checks.append(out.gate_ready_count())
            self.assertFalse(s.audio_ready())
            if len(checks) == 3:
                out._gate2.ready.add(61)
            return True
        out.gate_all_ready = latched
        s._await_ready()
        self.assertEqual(checks, [100, 100, 100])
        self.assertEqual(s._ready_winner, '闸门')
        self.assertTrue(s.audio_ready())

    def test_no_gate_does_not_accept_partial_probe(self):
        out = FailFirstLaunch()
        out.no_gate()
        original = out.probe_all
        seen = []
        def probe():
            seen.append(out.loaded_count())
            return original()
        out.probe_all = probe
        with fake_backend(out):
            s = BUS.Sfx(sync=True)
        self.addCleanup(s.close)
        self.assertEqual(seen, [101])
        self.assertEqual(s._ready_winner, '探针')

    def test_fallback_and_incomplete_stamp(self):
        # 同大小损坏。后端首次拒绝 launch，也不能让落盘清单永久少一项。
        broken = self.tmp / 'bad'
        shutil.copytree(bank.DIRECTORY, broken)
        path = broken / 'launch.wav'
        path.write_bytes(b'\0' * path.stat().st_size)
        with patch.object(bank, 'DIRECTORY', str(broken)):
            s = self.launch(FailFirstLaunch())
            self.assertFalse(s.bundled or s.cached)
            stamp = self.tmp / 'stamp'
            lines = stamp.read_text().splitlines()
            self.assertEqual(len(lines), 41)
            self.assertEqual((self.tmp/'launch.wav').read_bytes(),
                             (Path(__file__).resolve().parents[1]/'assets/sfx/launch.wav').read_bytes())
            self.assertTrue(self.launch(FakeOut()).cached)
            for invalid in (lines[:-1], lines[:-1] + [lines[-2]]):
                stamp.write_text('\n'.join(invalid))
                self.assertIsNone(s._cached_paths(str(self.tmp), str(stamp), lines[0]))
            path.unlink()
            recovered = self.launch(FakeOut())
            self.assertFalse(recovered.cached)
            self.assertEqual(len(stamp.read_text().splitlines()), 41)


if __name__ == '__main__':
    unittest.main()
