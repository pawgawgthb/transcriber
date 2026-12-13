import _dependencies

import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from youtubeTranscriber import YouTubeTranscriber

logger = logging.getLogger(__name__)
TMP_DIR = Path(gettempdir())
CACHE_DIR = TMP_DIR / 'transcriber-cache'


def response(status, body):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json; charset=utf-8'},
        'body': json.dumps(body, ensure_ascii=False),
    }


def lambda_handler(event, context):
    try:
        if not isinstance(event, dict):
            raise ValueError('Expected an object with video_url and job_id')
        video_url, job_id = event.get('video_url'), event.get('job_id')
        YouTubeTranscriber.validate_job_id(job_id)
        YouTubeTranscriber.video_id(video_url)
    except ValueError as error:
        return response(400, {'error': str(error)})

    try:
        with TemporaryDirectory(prefix='lambda-transcriber-', dir=TMP_DIR) as directory:
            pipeline = YouTubeTranscriber(audio_dir=directory, cache_dir=CACHE_DIR)
            result = pipeline.transcribeYouTubeVideo(video_url, job_id)
            text = result.read_text(encoding='utf-8')
        return response(200, {'job_id': job_id, 'transcription': text})
    except Exception:
        logger.exception('Transcription job failed: %s', job_id)
        return response(502, {'job_id': job_id, 'error': 'Video processing or transcription failed'})
