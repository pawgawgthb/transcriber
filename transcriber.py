import _dependencies

from functools import lru_cache

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


@lru_cache(maxsize=1)
def shared_client():
    # Keep connection pools alive across jobs and warm Lambda invocations.
    return OpenAI(timeout=120, max_retries=2)


class Transcriber:
    def __init__(self, client=None, model='gpt-transcribe'):
        self.client = client
        self.model = model

    def transcribe(self, audio_file):
        client = self.client if self.client is not None else shared_client()
        with open(audio_file, 'rb') as audio:
            transcription = client.audio.transcriptions.create(
                model=self.model,
                file=audio,
            )
        return transcription.text
