import _dependencies

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import yt_dlp
from dotenv import load_dotenv
from transcriber import Transcriber
from youtubeMetaDataExtractor import YouTubeMetadataExtractor

load_dotenv()


class YouTubeTranscriber:
    AUDIO_DIR = os.getenv('AUDIO_DIR')

    def transcribeYouTubeVideo(self, video_url, job_id):
        metadata_extractor = YouTubeMetadataExtractor()
        metadata_extractor.get_title_categories_and_tags(video_url)
        audio_path = Path(f'{self.AUDIO_DIR}{job_id}.mp3')
        transcription_path = Path(f'{self.AUDIO_DIR}{job_id}.txt')
        temporary_path = None
        options = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': f'{self.AUDIO_DIR}{job_id}.%(ext)s',
        }
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                downloader.download([video_url])
            text = Transcriber().transcribe(audio_path)
            if not isinstance(text, str):
                raise RuntimeError('Transcription did not return text')
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=transcription_path.parent,
                                    prefix='.transcript-', delete=False) as output:
                temporary_path = Path(output.name)
                output.write(text)
            os.replace(temporary_path, transcription_path)
            return transcription_path
        finally:
            audio_path.unlink(missing_ok=True)
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
