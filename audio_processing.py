"""Prepare bounded audio uploads, preferring chunk boundaries in silence."""

import json
import math
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_UPLOAD_BYTES = 24_000_000  # Leave headroom below the API's 25 MB limit.
SUPPORTED_EXTENSIONS = {'.flac', '.mp3', '.mp4', '.mpeg', '.mpga', '.m4a', '.ogg', '.wav', '.webm'}


@dataclass(frozen=True)
class AudioChunk:
    path: Path
    overlaps_previous: bool = False


def run_media_command(arguments, timeout=300):
    try:
        return subprocess.run(arguments, check=True, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as error:
        raise RuntimeError('Install ffmpeg and ffprobe to process large recordings') from error
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f'Audio processing failed or timed out: {arguments[0]}') from error


def silence_boundary(source, target, duration, chunk_seconds):
    window = min(5, chunk_seconds * 0.1)
    offset = max(0, target - window)
    length = min(duration - offset, window * 2)
    result = run_media_command([
        'ffmpeg', '-nostdin', '-hide_banner', '-ss', str(offset), '-i', str(source),
        '-t', str(length), '-vn', '-af', 'silencedetect=noise=-35dB:d=0.3', '-f', 'null', '-',
    ])
    starts = []
    candidates = []
    for kind, value in re.findall(r'silence_(start|end):\s*([0-9.]+)', result.stderr):
        if kind == 'start':
            starts.append(float(value))
        elif starts:
            candidates.append(offset + (starts.pop() + float(value)) / 2)
    if candidates:
        return min(candidates, key=lambda value: abs(value - target)), False
    return target, True


def chunk_audio(source, directory, max_upload_bytes=MAX_UPLOAD_BYTES, chunk_seconds=600):
    probe = run_media_command([
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(source),
    ], timeout=30)
    try:
        duration = float(json.loads(probe.stdout)['format']['duration'])
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError('Cannot determine audio duration') from error
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('Audio must have a finite, positive duration')
    # 64 kb/s output plus a margin for headers, overlap and nearby silence.
    segment_seconds = min(chunk_seconds, max_upload_bytes / 8000 * 0.7)
    start = 0.0
    overlaps_previous = False
    chunks = []
    while start < duration:
        target = min(start + segment_seconds, duration)
        if target < duration:
            end, next_overlap = silence_boundary(source, target, duration, segment_seconds)
        else:
            end, next_overlap = duration, False
        actual_start = max(0, start - min(1.0, segment_seconds * 0.1)) if overlaps_previous else start
        output = Path(directory) / f'{len(chunks):05d}.mp3'
        run_media_command([
            'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
            '-ss', str(actual_start), '-i', str(source), '-t', str(end - actual_start),
            '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'libmp3lame', '-b:a', '64k', str(output),
        ])
        if not output.is_file() or not 0 < output.stat().st_size <= max_upload_bytes:
            raise ValueError('Prepared audio chunk exceeds the upload limit or is empty')
        chunks.append(AudioChunk(output, overlaps_previous))
        start = end
        overlaps_previous = next_overlap
    return chunks


def merge_transcripts(chunks, texts):
    merged = ''
    for chunk, text in zip(chunks, texts):
        incoming = text.split()
        previous = merged.split()
        if chunk.overlaps_previous:
            # Remove exact matching phrases in the deliberately overlapping audio.
            normalize = lambda word: re.sub(r'[^\w]', '', word).casefold()
            for size in range(min(40, len(previous), len(incoming)), 1, -1):
                left = [normalize(word) for word in previous[-size:]]
                right = [normalize(word) for word in incoming[:size]]
                if left == right and all(left):
                    incoming = incoming[size:]
                    break
        merged = ' '.join(filter(None, (merged, ' '.join(incoming))))
    return merged
