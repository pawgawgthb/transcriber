import _dependencies

import json
import os
import yt_dlp
from dotenv import load_dotenv

def lambda_handler(event, context):
    print("yt_dlp działa, wersja:", yt_dlp.version.__version__)
    # TODO implement
    if "video_url" not in event or "job_id" not in event:
        return {
            'statusCode': 400,
            'body': json.dumps('Missing video_url or job_id')
        }
    video_url = event['video_url']
    job_id = event['job_id']
   
    return {
        'statusCode': 200,
        'body': json.dumps('Video URL: ' + video_url + ', Job ID: ' + job_id)
    }
