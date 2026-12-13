import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from transcript_cache import TranscriptCache


class CacheTests(TestCase):
    def test_expired_result_is_not_reused(self):
        with TemporaryDirectory() as directory:
            cache = TranscriptCache(directory, ttl_seconds=60)
            key = cache.key('abcdefghijk', {'model': 'gpt-transcribe'})
            cache.put(key, 'Old result')
            stale = time.time() - 61
            os.utime(Path(directory) / f'{key}.json', (stale, stale))
            self.assertIsNone(cache.get(key))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_cache_evicts_oldest_entries(self):
        with TemporaryDirectory() as directory:
            cache = TranscriptCache(directory, max_entries=2)
            cache.put('first', 'First')
            old = time.time() - 10
            os.utime(Path(directory) / 'first.json', (old, old))
            cache.put('second', 'Second')
            cache.put('third', 'Third')
            self.assertIsNone(cache.get('first'))
            self.assertEqual(cache.get('second'), 'Second')
            self.assertEqual(cache.get('third'), 'Third')
            self.assertEqual(len(list(Path(directory).iterdir())), 2)
