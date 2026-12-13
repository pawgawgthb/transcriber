"""Build a deployment archive containing application code and one copy of deps."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
APPLICATION_FILES = (
    "_dependencies.py",
    "audio_processing.py",
    "transcript_cache.py",
    "lambda_function.py",
    "transcriber.py",
    "youtubeTranscriber.py",
    "youtubeMetaDataExtractor.py",
)


def build():
    dependencies = ROOT / "deps"
    if not (dependencies / "yt_dlp" / "__init__.py").is_file():
        raise SystemExit("Install dependencies first: python -m pip install -r requirements.txt --target deps")

    output = ROOT / "dist" / "code.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name in APPLICATION_FILES:
            archive.write(ROOT / name, name)
        for path in sorted(dependencies.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(dependencies)
            if "__pycache__" in relative.parts or path.suffix in {".pyc", ".pyo", ".zip"}:
                continue
            archive.write(path, path.relative_to(ROOT))
    print(output)


if __name__ == "__main__":
    build()
