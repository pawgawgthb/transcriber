import _dependencies

from openai import OpenAI
import os
from dotenv import load_dotenv

load_dotenv()
class Transcriber:
    def transcribe(self, audio_file):
        
        try:
            client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
            with open(audio_file, "rb") as audio:
                transcription = client.audio.transcriptions.create(
                    model="gpt-transcribe",
                    file=audio,
                )
     
            return transcription.text
            
        except Exception as e:
            print(f"An error occurred during transcription: {e}")
            return None
