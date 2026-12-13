import _dependencies

import math
import shutil
import struct
import threading
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import httpx
from openai import APIStatusError, OpenAI

from transcriber import Transcriber


@skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg and ffprobe are required')
class LargeRecordingTests(TestCase):
    def make_audio(self, path):
        with wave.open(str(path), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b''.join(struct.pack('<h', int(5000 * math.sin(i / 10))) for i in range(51200)))

    def test_large_audio_is_split_transcribed_in_parallel_and_merged_in_order(self):
        requests = []
        lock = threading.Lock()
        barrier = threading.Barrier(2, timeout=10)
        def respond(request):
            body = request.read()
            self.assertLess(len(body), 100_000)
            index = next(i for i in range(4) if f'{i:05d}.mp3'.encode() in body)
            with lock:
                requests.append(index)
            if index < 2:
                barrier.wait()
            phrases = ['Beginning shared phrase', 'shared phrase middle shared words',
                       'shared words end final words', 'final words done']
            return httpx.Response(200, json={'text': phrases[index]})

        with TemporaryDirectory() as directory:
            audio = Path(directory) / 'large.wav'
            self.make_audio(audio)
            with OpenAI(api_key='test-key', http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
                result = Transcriber(client=client, max_upload_bytes=100_000, chunk_seconds=1).transcribe(audio)
            self.assertEqual(result, 'Beginning shared phrase middle shared words end final words done')
            self.assertEqual(sorted(requests), [0, 1, 2, 3])
            self.assertEqual(list(Path(directory).iterdir()), [audio])

    def test_chunk_failure_propagates_and_removes_all_temporary_chunks(self):
        requests = []
        def respond(request):
            requests.append(request.read())
            return httpx.Response(503, json={'error': {'message': 'Unavailable'}})
        with TemporaryDirectory() as directory:
            audio = Path(directory) / 'large.wav'
            self.make_audio(audio)
            with OpenAI(api_key='test-key', max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
                with self.assertRaises(APIStatusError):
                    Transcriber(client=client, max_upload_bytes=100_000, chunk_seconds=1).transcribe(audio)
            self.assertEqual(list(Path(directory).iterdir()), [audio])
            self.assertLessEqual(len(requests), 2)

    def test_silence_boundaries_preserve_repeated_speech_without_deduplication(self):
        def respond(request):
            body = request.read()
            index = next(i for i in range(3) if f'{i:05d}.mp3'.encode() in body)
            return httpx.Response(200, json={'text': ['A shared phrase', 'shared phrase', 'finish'][index]})

        with TemporaryDirectory() as directory:
            source = Path(directory) / 'silences.wav'
            with wave.open(str(source), 'wb') as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                samples = (0 if 1.65 < i / 16000 < 2.35 or 3.65 < i / 16000 < 4.35
                           else int(5000 * math.sin(i / 10)) for i in range(96000))
                audio.writeframes(b''.join(struct.pack('<h', sample) for sample in samples))
            with OpenAI(api_key='test-key', http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
                text = Transcriber(client=client, max_upload_bytes=100_000, chunk_seconds=2).transcribe(source)
            self.assertEqual(text, 'A shared phrase shared phrase finish')
