#!/usr/bin/env python3
"""Native subtitle decoding smoke test; no GUI, models or network needed."""
import os
from pathlib import Path
import sys
import tempfile

# Run from a clean release checkout with the just-built extension at its root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if sys.platform == 'win32':
    dll_search = os.add_dll_directory(os.environ['SUBSYNC_WINDOWS_DLL_DIR'])
import gizmo


def check(encoding, payload):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'sample.srt'
        path.write_bytes(b'1\n00:00:01,000 --> 00:00:03,000\n' + payload + b'\n\n')
        demux = gizmo.Demux(str(path))
        decoder = gizmo.SubtitleDec()
        decoder.setEncoding(encoding)
        results = []
        decoder.addSubsListener(lambda begin, end, text: results.append((begin, end, text)))
        demux.connectDec(decoder, 0)
        demux.start()
        try:
            for _ in range(100):
                if not demux.step():
                    break
            else:
                raise RuntimeError('Unexpected number of packets')
            assert any(abs(begin - 1.0) < 0.01 and 'caf\u00e9' in text
                       for begin, end, text in results), results
        finally:
            demux.stop()
            decoder.removeSubsListener()
            # Release FFmpeg's file handle before removing the temporary file.
            del demux, decoder
    print(f'Native subtitle decoder passed: {encoding}')


if __name__ == '__main__':
    check('UTF-8', 'caf\u00e9'.encode('utf-8'))
    check('WINDOWS-1252', 'caf\u00e9'.encode('cp1252'))
