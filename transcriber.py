import _dependencies

from functools import lru_cache
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv
from openai import OpenAI

from audio_processing import MAX_UPLOAD_BYTES, SUPPORTED_EXTENSIONS, chunk_audio, merge_transcripts

load_dotenv()


@lru_cache(maxsize=1)
def shared_client():
    # Keep connection pools alive across jobs and warm Lambda invocations.
    return OpenAI(timeout=120, max_retries=2)


class Transcriber:
    def __init__(self, client=None, model='gpt-transcribe', max_workers=2,
                 max_upload_bytes=MAX_UPLOAD_BYTES, chunk_seconds=600):
        self.client = client
        self.model = model
        if not isinstance(max_workers, int) or not 1 <= max_workers <= 8:
            raise ValueError('max_workers must be between 1 and 8')
        if not 32768 <= max_upload_bytes <= MAX_UPLOAD_BYTES or chunk_seconds <= 0:
            raise ValueError('Invalid upload limit or chunk duration')
        self.max_workers = max_workers
        self.max_upload_bytes = max_upload_bytes
        self.chunk_seconds = chunk_seconds

    def cache_settings(self):
        return {
            'model': self.model,
            'chunk_seconds': self.chunk_seconds,
            'max_upload_bytes': self.max_upload_bytes,
            'pipeline_version': 1,
        }

    def transcribe(self, audio_file):
        source = Path(audio_file)
        if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError('Unsupported audio format')
        if source.stat().st_size == 0:
            raise ValueError('Audio file is empty')
        if source.stat().st_size <= self.max_upload_bytes:
            return self._transcribe_file(source)
        # Resolve the shared client before starting worker threads.
        if self.client is None:
            self.client = shared_client()
        with TemporaryDirectory(prefix='transcription-', dir=source.parent) as directory:
            chunks = chunk_audio(source, directory, self.max_upload_bytes, self.chunk_seconds)
            texts = self._transcribe_chunks(chunks)
            return merge_transcripts(chunks, texts)

    def _transcribe_chunks(self, chunks):
        texts = [''] * len(chunks)
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            next_index = min(self.max_workers, len(chunks))
            pending = {pool.submit(self._transcribe_file, chunks[index].path): index
                       for index in range(next_index)}
            try:
                while pending:
                    completed, _ = wait(pending, return_when=FIRST_COMPLETED)
                    # Observe failures before submitting any further paid requests.
                    results = [(future, future.result()) for future in completed]
                    for future, text in results:
                        texts[pending.pop(future)] = text
                    for _ in results:
                        if next_index < len(chunks):
                            pending[pool.submit(self._transcribe_file, chunks[next_index].path)] = next_index
                            next_index += 1
            except BaseException:
                for future in pending:
                    future.cancel()
                raise
        return texts

    def _transcribe_file(self, audio_file):
        if not 0 < Path(audio_file).stat().st_size <= self.max_upload_bytes:
            raise ValueError('Audio file is empty or exceeds the upload limit')
        client = self.client if self.client is not None else shared_client()
        with open(audio_file, 'rb') as audio:
            transcription = client.audio.transcriptions.create(
                model=self.model,
                file=audio,
            )
        return transcription.text
