import _dependencies

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from openai import APIStatusError, OpenAI

from transcriber import Transcriber


class TranscriberTests(TestCase):
    def test_api_errors_propagate_instead_of_returning_none(self):
        def respond(request):
            return httpx.Response(503, json={'error': {'message': 'Unavailable'}})

        with TemporaryDirectory() as directory:
            audio = Path(directory) / 'test.mp3'
            audio.write_bytes(b'audio')
            client = OpenAI(api_key='test-key', max_retries=0,
                            http_client=httpx.Client(transport=httpx.MockTransport(respond)))
            with patch('transcriber.OpenAI', return_value=client):
                with self.assertRaises(APIStatusError):
                    Transcriber().transcribe(audio)
