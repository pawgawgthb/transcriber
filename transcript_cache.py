"""Bounded, expiring cache of successful transcripts."""

import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile


class TranscriptCache:
    def __init__(self, directory, ttl_seconds=86400, max_entries=100):
        self.directory = Path(directory)
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries

    def key(self, video_id, settings):
        identity = json.dumps({'video_id': video_id, 'settings': settings}, sort_keys=True)
        return hashlib.sha256(identity.encode()).hexdigest()

    def get(self, key):
        path = self.directory / f'{key}.json'
        try:
            if time.time() - path.stat().st_mtime >= self.ttl_seconds:
                path.unlink(missing_ok=True)
                return None
            record = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(record, dict) and record.get('key') == key and isinstance(record.get('text'), str):
                return record['text']
        except (OSError, ValueError):
            pass
        return None

    def put(self, key, text):
        self.directory.mkdir(parents=True, exist_ok=True)
        files = sorted(self.directory.glob('*.json'), key=lambda path: path.stat().st_mtime)
        now = time.time()
        for index, path in enumerate(files):
            if now - path.stat().st_mtime >= self.ttl_seconds or index <= len(files) - self.max_entries:
                path.unlink(missing_ok=True)
        temporary_path = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.directory, delete=False) as output:
                temporary_path = Path(output.name)
                json.dump({'key': key, 'text': text}, output, ensure_ascii=False)
            os.replace(temporary_path, self.directory / f'{key}.json')
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
