import _dependencies

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from openai import APIStatusError, OpenAI

from transcriber import Transcriber, shared_client


class TranscriberTests(TestCase):
    def test_api_errors_propagate_instead_of_returning_none(self):
        def respond(request):
            return httpx.Response(503, json={'error': {'message': 'Unavailable'}})

        with TemporaryDirectory() as directory:
            audio = Path(directory) / 'test.mp3'
            audio.write_bytes(b'audio')
            client = OpenAI(api_key='test-key', max_retries=0,
                            http_client=httpx.Client(transport=httpx.MockTransport(respond)))
            with client:
                with self.assertRaises(APIStatusError):
                    Transcriber(client=client).transcribe(audio)

    def test_multiple_jobs_reuse_client_and_close_uploaded_files(self):
        requests = []
        def respond(request):
            body = request.read()
            self.assertIn(b'gpt-transcribe', body)
            self.assertNotIn(b'name="response_format"', body)
            requests.append(body)
            return httpx.Response(200, json={'text': 'Test transcript'})

        shared_client.cache_clear()
        self.addCleanup(shared_client.cache_clear)
        with TemporaryDirectory() as directory:
            audio = Path(directory) / 'test.m4a'
            audio.write_bytes(b'audio')
            with OpenAI(api_key='test-key', http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
                with patch('transcriber.OpenAI', return_value=client) as factory:
                    self.assertEqual(Transcriber().transcribe(audio), 'Test transcript')
                    self.assertEqual(Transcriber().transcribe(audio), 'Test transcript')
                    self.assertEqual(factory.call_count, 1)
                    self.assertFalse(client.is_closed())
        self.assertEqual(len(requests), 2)
