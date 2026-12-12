import functools
import http.server
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feed


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class FeedChecks(unittest.TestCase):
    def test_build_and_fetch(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            first = base / 'feed'
            reference = feed.build(first, bundle=True)
            self.assertEqual(set(reference), {'sdl','fsr'})
            feed.check(first)
            second = base / 'independent build'
            self.assertEqual(feed.build(second), reference)
            receipt = {file['file']:(first/file['file']).stat().st_mtime_ns for file in reference.values()}
            self.assertEqual(feed.build(first), reference)
            for name, saved in receipt.items():
                self.assertEqual((first/name).stat().st_mtime_ns, saved)
            with zipfile.ZipFile(first/'dependencies-offline.zip') as z:
                z.extractall(base/'unpacked')
            feed.check(base/'unpacked')

            cachedir = base/'client'
            trusted = first/feed.INDEX
            handler = functools.partial(QuietHandler, directory=str(second))
            with http.server.ThreadingHTTPServer(('127.0.0.1',0), handler) as server:
                address = 'http://127.0.0.1:'+str(server.server_port)
                work = threading.Thread(target=server.serve_forever,daemon=True)
                work.start()
                try:
                    asset = feed.fetch('sdl', address, cachedir, trusted)
                finally:
                    server.shutdown()
                    work.join()
            self.assertTrue(feed.verify(asset,reference['sdl']))
            self.assertEqual(feed.fetch('sdl', address, cachedir, trusted),asset)
            self.assertTrue(feed.verify(feed.fetch('fsr',str(base/'unpacked'),cachedir,trusted),reference['fsr']))
            with self.assertRaisesRegex(ValueError,'pinned publisher'):
                feed.fetch('xemfg',str(first),cachedir,trusted)
            asset.unlink()
            damaged = second/reference['sdl']['file']
            data = damaged.read_bytes()
            damaged.write_bytes(data[:-1]+bytes([data[-1]^1]))
            with self.assertRaisesRegex(ValueError,'verification'):
                feed.fetch('sdl',str(second),cachedir,trusted)
            self.assertFalse(asset.exists())
            with self.assertRaisesRegex(ValueError,'corrupted'):
                feed.check(second)
            incomplete = feed.read(trusted)
            incomplete['packages'].pop('fsr')
            feed.write_json(second/feed.INDEX,incomplete)
            with self.assertRaisesRegex(ValueError,'package list'):
                feed.check(second)


if __name__=='__main__':
    unittest.main()
