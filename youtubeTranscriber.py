import _dependencies

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir

import yt_dlp
from dotenv import load_dotenv
from transcriber import Transcriber
from youtubeMetaDataExtractor import YouTubeMetadataExtractor

load_dotenv()


def write_text_atomic(path, text):
    temporary_path = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                prefix='.transcript-', delete=False) as output:
            temporary_path = Path(output.name)
            output.write(text)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


class YouTubeTranscriber:
    def __init__(self, audio_dir=None, transcriber=None):
        self.audio_dir = Path(audio_dir or os.getenv('AUDIO_DIR') or Path(gettempdir()) / 'transcriber')
        self.transcriber = transcriber if transcriber is not None else Transcriber()

    @staticmethod
    def validate_job_id(job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', job_id):
            raise ValueError('job_id must contain 1–128 ASCII letters, digits, underscores or hyphens')

    def transcribeYouTubeVideo(self, video_url, job_id):
        self.validate_job_id(job_id)
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        transcription_path = self.audio_dir / f'{job_id}.txt'
        with TemporaryDirectory(prefix=f'.{job_id}-', dir=self.audio_dir) as directory:
            work_dir = Path(directory)
            metadata_extractor = YouTubeMetadataExtractor()
            metadata_extractor.get_title_categories_and_tags(video_url)
            options = {
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }],
                'outtmpl': str(work_dir / 'audio.%(ext)s'),
            }
            with yt_dlp.YoutubeDL(options) as downloader:
                downloader.download([video_url])
            text = self.transcriber.transcribe(work_dir / 'audio.mp3')
            if not isinstance(text, str):
                raise RuntimeError('Transcription did not return text')
            write_text_atomic(transcription_path, text)
        return transcription_path
