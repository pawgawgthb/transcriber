import _dependencies

import os
import logging
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir
from urllib.parse import parse_qs, urlparse

import yt_dlp
from dotenv import load_dotenv
from transcriber import Transcriber
from transcript_cache import TranscriptCache

load_dotenv()
logger = logging.getLogger(__name__)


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
    def __init__(self, audio_dir=None, transcriber=None, cache_dir=None):
        self.audio_dir = Path(audio_dir or os.getenv('AUDIO_DIR') or Path(gettempdir()) / 'transcriber')
        self.transcriber = transcriber if transcriber is not None else Transcriber()
        self.cache = None if cache_dir is False else TranscriptCache(cache_dir or self.audio_dir / '.cache')

    @staticmethod
    def validate_job_id(job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', job_id):
            raise ValueError('job_id must contain 1–128 ASCII letters, digits, underscores or hyphens')

    @staticmethod
    def video_id(video_url):
        if not isinstance(video_url, str):
            raise ValueError('video_url must be a YouTube video URL')
        try:
            parsed = urlparse(video_url)
            host = parsed.hostname
        except ValueError as error:
            raise ValueError('Invalid video URL') from error
        if parsed.scheme not in {'http', 'https'}:
            raise ValueError('video_url must be a YouTube video URL')
        parts = parsed.path.strip('/').split('/')
        if host == 'youtu.be':
            identifier = parts[0]
        elif host in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'}:
            if parsed.path == '/watch':
                identifier = parse_qs(parsed.query).get('v', [''])[0]
            elif len(parts) == 2 and parts[0] in {'shorts', 'live', 'embed'}:
                identifier = parts[1]
            else:
                identifier = ''
        else:
            identifier = ''
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', identifier):
            raise ValueError('video_url must identify one YouTube video, not a playlist')
        return identifier

    def transcribeYouTubeVideo(self, video_url, job_id):
        self.validate_job_id(job_id)
        identifier = self.video_id(video_url)
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        transcription_path = self.audio_dir / f'{job_id}.txt'
        cache_key = self.cache.key(identifier, self.transcriber.cache_settings()) if self.cache else None
        if self.cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                write_text_atomic(transcription_path, cached)
                return transcription_path
        with TemporaryDirectory(prefix=f'.{job_id}-', dir=self.audio_dir) as directory:
            work_dir = Path(directory)
            options = {
                'format': 'bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio[ext=mp3]/best[ext=mp4]',
                'outtmpl': str(work_dir / 'audio.%(ext)s'),
                'noplaylist': True,
                'quiet': True,
                'socket_timeout': 30,
                'retries': 3,
                'fragment_retries': 3,
            }
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(f'https://www.youtube.com/watch?v={identifier}', download=True)
                if not info or info.get('_type') in {'playlist', 'multi_video'} or 'entries' in info:
                    raise ValueError('Expected one downloadable video')
                audio_path = Path(downloader.prepare_filename(info))
            if not audio_path.resolve().is_relative_to(work_dir.resolve()) or not audio_path.is_file():
                raise RuntimeError('Downloader did not produce the expected audio file')
            text = self.transcriber.transcribe(audio_path)
            if not isinstance(text, str):
                raise RuntimeError('Transcription did not return text')
            write_text_atomic(transcription_path, text)
        if self.cache:
            try:
                self.cache.put(cache_key, text)
            except OSError:
                logger.warning('Could not cache successful transcription', exc_info=True)
        return transcription_path
