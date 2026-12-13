# Transcriber

Application code lives in the project root, and libraries are stored in `deps/`.
The `_dependencies.py` module adds this directory to Python's import path both
locally and in AWS Lambda. The existing set of dependencies has been preserved.

```text
deps/                         # libraries installed by pip
docker/
_dependencies.py
lambda_function.py
transcriber.py
youtubeTranscriber.py
youtubeMetaDataExtractor.py
requirements.txt
build_lambda.py
dist/code.zip                 # generated deployment package
```

## Installation

Install dependencies in an environment that matches the Lambda function's Python
version and architecture. The existing libraries include CPython 3.10 extensions.

```bash
python -m pip install --no-cache-dir -r requirements.txt --target ./deps
```

For a clean reinstall, move or remove the old `deps/` directory before installing
to avoid leaving files from previous versions behind.
Docker installs dependencies in `/app/deps`. When using Compose, the project
directory is mounted at `/app`, so the container uses the local `deps/` directory.

## AWS Lambda deployment package

```bash
python build_lambda.py
```

The `dist/code.zip` archive contains the five application files listed in the
build script and one copy of the libraries in `deps/`. It excludes `.env`, other
archives, and Python cache files. Paths are resolved relative to the build script.
Lambda handler: `lambda_function.lambda_handler`.

```bash
aws s3 cp dist/code.zip s3://s3-transcriber/code.zip
aws lambda update-function-code \
  --function-name transcriber \
  --s3-bucket s3-transcriber \
  --s3-key code.zip
```

Set environment variables in the Lambda configuration. The current handler only
validates input parameters and returns a response; it does not yet run transcription.
YouTube transcription also requires `ffmpeg`, which Docker installs as a system
package and which must be supplied separately for Lambda.
