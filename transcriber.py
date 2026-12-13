import _dependencies

import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()


class Transcriber:
    def transcribe(self, audio_file):
        with OpenAI(api_key=os.getenv('OPENAI_API_KEY')) as client:
            with open(audio_file, 'rb') as audio:
                transcription = client.audio.transcriptions.create(
                    model='gpt-transcribe',
                    file=audio,
                )
        return transcription.text
