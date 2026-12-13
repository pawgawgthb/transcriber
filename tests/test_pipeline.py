import _dependencies

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from youtubeTranscriber import YouTubeTranscriber


class FakeDownloader:
    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def download(self, urls):
        Path(self.options['outtmpl'].replace('%(ext)s', 'mp3')).write_bytes(b'audio')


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
        self.metadata = patch('youtubeTranscriber.YouTubeMetadataExtractor.get_title_categories_and_tags', return_value=('Title', [], []))
        self.metadata.start()
        self.addCleanup(self.metadata.stop)

    def pipeline(self):
        instance = YouTubeTranscriber()
        instance.AUDIO_DIR = str(self.root) + '/'
        return instance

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
