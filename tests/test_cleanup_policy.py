"""Test controller-side cleanup ordering without GUI/native dependencies."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, call, patch


def load_synchronizer():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        '_cleanup_test_synchronizer', root / 'subsync/synchro/synchronizer.py')
    module = importlib.util.module_from_spec(spec)
    gizmo = types.ModuleType('gizmo')
    gizmo.CorrelationStats = Mock()
    subsync = types.ModuleType('subsync')
    subsync.subtitle = Mock()
    synchro = types.ModuleType('subsync.synchro')
    for name in ('pipeline', 'dictionary', 'encdetect', 'wordsdump', 'controller'):
        setattr(synchro, name, Mock())
    with patch.dict(sys.modules, {'gizmo': gizmo, 'subsync': subsync,
                                  'subsync.synchro': synchro}):
        spec.loader.exec_module(module)
    return module.Synchronizer


class CleanupPolicyTest(unittest.TestCase):
    def run_cleanup(self, dump_words):
        sync = load_synchronizer()(None, None)
        events = Mock()
        sync.correlator = events.correlator
        sync.subPipeline = events.sub
        sync.refPipelines = [events.ref1, events.ref2]
        sync.pipelines = [sync.subPipeline] + sync.refPipelines
        sync.wordsDumpers = [events.dumper] if dump_words else []
        sync.destroy()
        return events.mock_calls

    def test_signal_all_reference_workers_before_join(self):
        self.assertEqual(self.run_cleanup(False), [
            call.correlator.stop(force=True),
            call.sub.stop(), call.ref1.stop(), call.ref2.stop(),
            call.ref1.discardPendingWords(), call.ref2.discardPendingWords(),
            call.sub.destroy(), call.ref1.destroy(), call.ref2.destroy(),
            call.correlator.wait(), call.correlator.connectStatsCallback(None),
        ])

    def test_preserve_word_dumps(self):
        self.assertEqual(self.run_cleanup(True), [
            call.correlator.stop(force=True),
            call.sub.stop(), call.ref1.stop(), call.ref2.stop(),
            call.sub.destroy(), call.ref1.destroy(), call.ref2.destroy(),
            call.correlator.wait(), call.correlator.connectStatsCallback(None),
            call.dumper.flush(),
        ])


if __name__ == '__main__':
    unittest.main()
