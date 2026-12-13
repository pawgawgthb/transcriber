import _dependencies

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from youtubeTranscriber import YouTubeTranscriber


class FakeDownloader:
    requests = []

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def download(self, urls):
        Path(self.options['outtmpl'].replace('%(ext)s', 'm4a')).write_bytes(b'audio')

    def extract_info(self, url, download=True):
        self.requests.append(url)
        self.download([url])
        return {'id': 'abcdefghijk', 'title': 'Title', 'ext': 'm4a'}

    def prepare_filename(self, info):
        return self.options['outtmpl'].replace('%(ext)s', info['ext'])


class PipelineTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.transcriber = Mock()
        self.transcriber.transcribe.return_value = 'A complete transcript.'
        factory = patch('youtubeTranscriber.Transcriber', return_value=self.transcriber)
        factory.start()
        self.addCleanup(factory.stop)
        self.downloader = patch('youtubeTranscriber.yt_dlp.YoutubeDL', FakeDownloader)
        self.downloader.start()
        self.addCleanup(self.downloader.stop)
        FakeDownloader.requests = []

    def pipeline(self):
        return YouTubeTranscriber(audio_dir=self.root, transcriber=self.transcriber)

    def test_api_failure_preserves_existing_transcript_and_removes_audio(self):
        previous = self.root / 'job.txt'
        previous.write_text('Previous successful transcript', encoding='utf-8')
        self.transcriber.transcribe.side_effect = RuntimeError('API unavailable')
        with self.assertRaisesRegex(RuntimeError, 'API unavailable'):
            self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk', 'job')
        self.assertEqual(previous.read_text(), 'Previous successful transcript')
        self.assertEqual([p.name for p in self.root.iterdir()], ['job.txt'])

    def test_success_returns_complete_utf8_transcript_and_removes_audio(self):
        self.transcriber.transcribe.return_value = 'Zażółć gęślą jaźń.'
        result = self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk', 'job')
        self.assertEqual(Path(result).read_text(encoding='utf-8'), 'Zażółć gęślą jaźń.')
        self.assertEqual([p.name for p in self.root.iterdir()], ['job.txt'])

    def test_failed_publication_preserves_previous_transcript(self):
        previous = self.root / 'job.txt'
        previous.write_text('Previous result')
        with patch('youtubeTranscriber.os.replace', side_effect=OSError('Disk failure')):
            with self.assertRaisesRegex(OSError, 'Disk failure'):
                self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk', 'job')
        self.assertEqual(previous.read_text(), 'Previous result')
        self.assertEqual([p.name for p in self.root.iterdir()], ['job.txt'])

    def test_job_identifier_cannot_escape_output_directory(self):
        for job_id in ('../outside', '/tmp/outside', 'a/b', '', '..', 'a\\b', 'x' * 129):
            with self.subTest(job_id=job_id), self.assertRaises(ValueError):
                self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk', job_id)
        self.transcriber.transcribe.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_output_directory_is_created_without_needing_trailing_slash(self):
        output_dir = self.root / 'new' / 'audio'
        pipeline = YouTubeTranscriber(audio_dir=output_dir, transcriber=self.transcriber)
        result = pipeline.transcribeYouTubeVideo('https://youtu.be/abcdefghijk', 'job')
        self.assertEqual(Path(result), output_dir / 'job.txt')
        self.assertTrue(Path(result).is_file())

    def test_partial_download_is_removed_after_failure(self):
        def fail(downloader, urls):
            Path(downloader.options['outtmpl'].replace('%(ext)s', 'mp3.part')).write_bytes(b'partial')
            raise RuntimeError('Download failed')
        with patch.object(FakeDownloader, 'download', fail):
            with self.assertRaisesRegex(RuntimeError, 'Download failed'):
                self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk', 'job')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_native_audio_is_downloaded_once_without_conversion(self):
        def transcribe(path):
            self.assertEqual(path.suffix, '.m4a')
            self.assertEqual(path.read_bytes(), b'audio')
            return 'Transcript'
        self.transcriber.transcribe.side_effect = transcribe
        with patch('subprocess.run') as ffmpeg:
            self.pipeline().transcribeYouTubeVideo('https://youtu.be/abcdefghijk?list=other', 'job')
            ffmpeg.assert_not_called()
        self.assertEqual(FakeDownloader.requests, ['https://www.youtube.com/watch?v=abcdefghijk'])

    def test_playlist_and_non_youtube_urls_are_rejected_before_download(self):
        for url in ('https://youtube.com/playlist?list=test', 'file:///tmp/audio', 'https://example.com/watch?v=abcdefghijk', None):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.pipeline().transcribeYouTubeVideo(url, 'job')
        self.assertEqual(FakeDownloader.requests, [])
