import _dependencies

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from openai import OpenAI

import lambda_function
from fakes import FakeDownloader


class LambdaTests(TestCase):
    def test_handler_runs_full_pipeline_and_reuses_warm_cache(self):
        requests = []
        def respond(request):
            requests.append(request.read())
            return httpx.Response(200, json={'text': 'Zażółć gęślą jaźń.'})

        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / 'cache'
            with OpenAI(api_key='test-key', http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
                with patch('lambda_function.TMP_DIR', root), patch('lambda_function.CACHE_DIR', cache), patch('youtubeTranscriber.yt_dlp.YoutubeDL', FakeDownloader), patch('transcriber.shared_client', return_value=client):
                    for job in ('first', 'second'):
                        result = lambda_function.lambda_handler({'video_url': 'https://youtu.be/abcdefghijk', 'job_id': job}, None)
                        self.assertEqual(result['statusCode'], 200)
                        self.assertEqual(json.loads(result['body']), {'job_id': job, 'transcription': 'Zażółć gęślą jaźń.'})
            self.assertEqual(len(requests), 1)
            self.assertEqual(list(root.iterdir()), [cache])

    def test_bad_input_is_rejected_without_processing(self):
        for event in (None, {}, {'job_id': '../outside', 'video_url': 'https://youtu.be/abcdefghijk'},
                      {'job_id': 'job', 'video_url': 'https://example.com'}, {'job_id': 123, 'video_url': []}):
            with self.subTest(event=event), patch('youtubeTranscriber.yt_dlp.YoutubeDL') as downloader:
                self.assertEqual(lambda_function.lambda_handler(event, None)['statusCode'], 400)
                downloader.assert_not_called()

    def test_download_failure_returns_error_and_removes_working_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            def fail(downloader, urls):
                Path(downloader.options['outtmpl'].replace('%(ext)s', 'm4a.part')).write_bytes(b'partial')
                raise RuntimeError('Download unavailable')
            with patch('lambda_function.TMP_DIR', root), patch('lambda_function.CACHE_DIR', root / 'cache'), patch('youtubeTranscriber.yt_dlp.YoutubeDL', FakeDownloader), patch.object(FakeDownloader, 'download', fail), self.assertLogs('lambda_function', level='ERROR'):
                result = lambda_function.lambda_handler({'video_url': 'https://youtu.be/abcdefghijk', 'job_id': 'job'}, None)
            self.assertEqual(result['statusCode'], 502)
            self.assertNotIn('Download unavailable', result['body'])
            self.assertEqual(list(root.iterdir()), [])
