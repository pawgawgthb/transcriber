import _dependencies

import os
import yt_dlp
from dotenv import load_dotenv
from transcriber import Transcriber
from youtubeMetaDataExtractor import YouTubeMetadataExtractor

load_dotenv()

class YouTubeTranscriber:
    AUDIO_DIR = os.getenv('AUDIO_DIR')

    def transcribeYouTubeVideo(self, video_url, job_id):
        metadata_extractor = YouTubeMetadataExtractor()
        title, categories, tags = metadata_extractor.get_title_categories_and_tags(video_url)

        print("Title:", title)
        print("Categories:", categories)

        output_template = f"{self.AUDIO_DIR}{job_id}.%(ext)s"
        ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': output_template,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])
                # info_dict = ydl.extract_info(video_url, download=False)

            audio_path = f"{self.AUDIO_DIR}{job_id}.mp3"
            transcription_path = f"{self.AUDIO_DIR}{job_id}.txt"
            transcriber = Transcriber()
            transcription_text = transcriber.transcribe(audio_path)
            
            with open(transcription_path, "w") as file:
                file.write(transcription_text)
            if os.path.exists(audio_path):
                os.remove(audio_path)
                print(f"Removed audio file: {audio_path}")
            else:
                print(f"Audio file not found for removal: {audio_path}")
        except Exception as e:
            print(f"Error: {e}")
        


