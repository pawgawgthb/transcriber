# Transcriber

Download audio from a single YouTube video and transcribe it with OpenAI's
`gpt-transcribe` model. Application code lives in the project root; Python
libraries are stored in `deps/` and loaded by `_dependencies.py`.

## Installation

Install dependencies using the same Python version, operating system and CPU
architecture as the deployment environment. The existing local dependencies
contain CPython 3.10 extensions.

```bash
python -m pip install --no-cache-dir -r requirements.txt --target ./deps
```

For a clean reinstall, move the existing `deps/` directory elsewhere before
installing. Installing over an old directory can retain removed dependencies.
The direct dependencies are `yt-dlp`, `openai`, and `python-dotenv`.

Set `OPENAI_API_KEY` in the environment or a local `.env` file. Never commit
`.env`; it is excluded from Git, Docker builds and the Lambda ZIP.

Small recordings in supported formats are uploaded directly. Large recordings
also require `ffmpeg` and `ffprobe` on `PATH`. The Docker image includes both:

```bash
docker build -f docker/Dockerfile -t transcriber .
```

Compose mounts the project directory at `/app`, including its local `deps/`.
This mount hides dependencies installed in the image, so populate the local
`deps/` before running the application through Compose.

## Local usage

```python
from transcriber import Transcriber
from youtubeTranscriber import YouTubeTranscriber

pipeline = YouTubeTranscriber(
    audio_dir="output",
    transcriber=Transcriber(max_workers=2),
)
result_path = pipeline.transcribeYouTubeVideo(
    "https://www.youtube.com/watch?v=VIDEO_ID_HERE",
    "job-001",
)
print(result_path.read_text(encoding="utf-8"))
```

Replace `VIDEO_ID_HERE` with an actual 11-character YouTube video ID. Watch,
short, live, embed and `youtu.be` video URLs are accepted. Playlist-only URLs
are rejected; playlist parameters on individual video URLs are ignored.
`job_id` must start with an ASCII letter or digit and contain at most 128
letters, digits, underscores or hyphens.

`audio_dir` defaults to `AUDIO_DIR`, or the system temporary directory's
`transcriber/` subdirectory when that variable is unset. Directories are created
automatically; trailing slashes are not required. Each invocation gets its own
temporary workspace. A successful call returns the path to `<job_id>.txt`.
Failures propagate to the caller, temporary downloads are removed, and an
existing transcript is replaced atomically only after successful processing.
Concurrent jobs should use different job IDs when distinct output files are needed.

## Processing and performance

- Audio and metadata are retrieved with one `yt-dlp` extraction. Native M4A,
  WebM or MP3 audio is preferred; compatible files are not transcoded to MP3.
- Files of up to 24,000,000 bytes are uploaded directly, leaving headroom below
  the API's 25 MB file limit. Larger recordings are split into bounded MP3
  chunks using mono, 16 kHz, 64 kb/s audio. Every chunk's size is checked.
- Chunk boundaries prefer nearby silence. Where no silence is found, adjacent
  chunks overlap by up to one second. Matching phrases are deduplicated when
  merging overlapping transcripts. This heuristic does not guarantee seamless
  wording at every boundary; validate transcript quality for your recordings.
- Two chunks are transcribed concurrently by default. Configure `max_workers`
  between 1 and 8 to match your API limits. Results retain recording order.
  A failure stops submission of further chunks; requests already in flight may
  finish. Failed chunks use the SDK's retry policy.
- A shared OpenAI client reuses connections across jobs and warm Lambda
  invocations, with a 120-second request timeout and up to two retries.
- Successful transcripts are cached for 24 hours, with at most 100 cache files
  under normal sequential use. Keys include the video ID, model and chunking
  settings. Failed results are not cached. Concurrent requests for an uncached
  video can still perform duplicate work.

The local cache defaults to `<audio_dir>/.cache`. Supply `cache_dir` to share a
cache across output directories, or `cache_dir=False` to disable reuse and force
fresh transcription. The cache is temporary storage, not a durable result store.
Reducing upload size saves transfer and conversion work; it does not by itself
reduce duration-based transcription charges. Overlap adds a small amount of
billable audio. Actual throughput depends on the network, recording and API.

## AWS Lambda

Handler: `lambda_function.lambda_handler`. Invoke it with a JSON object:

```json
{"video_url": "https://youtu.be/VIDEO_ID_HERE", "job_id": "job-001"}
```

The handler runs the full pipeline and returns an HTTP-style response. Its JSON
`body` contains `job_id` and `transcription` on success (`200`), an input error
(`400`), or a generic processing error (`502`). It accepts direct invocation
payloads; API Gateway request bodies must be decoded by an adapter first.

Working files are created in `/tmp` and removed after the response text is read.
The cache lives at `/tmp/transcriber-cache` and can be reused by warm invocations;
it is not shared across Lambda execution environments. Persist the response
outside Lambda when durable storage is needed.

Build the deployment ZIP:

```bash
python build_lambda.py
```

`dist/code.zip` includes the application modules listed in `build_lambda.py`
and one copy of `deps/`. It excludes `.env`, tests outside `deps/`, other archives
and Python bytecode. The build works regardless of the current working directory.

```bash
aws s3 cp dist/code.zip s3://s3-transcriber/code.zip
aws lambda update-function-code \
  --function-name transcriber \
  --s3-bucket s3-transcriber \
  --s3-key code.zip
```

Set `OPENAI_API_KEY` in Lambda's configuration. For large recordings, attach a
compatible layer providing **both `ffmpeg` and `ffprobe` on `PATH`**; these system
binaries are not included in the ZIP. Configure function timeout, memory and
`/tmp` storage for the largest expected job. This is a synchronous handler, so
long jobs can still exceed the function or caller timeout; use a job queue and
separate workers when the workload requires it.

## Verification

```bash
python3.10 -B -S -m unittest discover -s tests -v
```

Tests use temporary files and simulated YouTube/OpenAI responses. They do not
make external requests or incur API charges. FFmpeg integration tests require
both media tools and otherwise report a skip. To run all tests in Docker:

```bash
docker run --rm --network none transcriber \
  python3 -B -S -m unittest discover -s tests -v
```
