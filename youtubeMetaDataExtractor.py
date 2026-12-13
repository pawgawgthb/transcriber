import _dependencies

import yt_dlp

class YouTubeMetadataExtractor:
    def get_video_metadata(self, video_url):
        ydl_opts = {
            'quiet': True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(video_url, download=False)
            return info_dict

    def get_title_categories_and_tags(self, video_url):
        try:
            metadata = self.get_video_metadata(video_url)
            title = metadata.get('title', 'Unknown Title')
            categories = metadata.get('categories', [])
            tags = metadata.get('tags', [])
            return title, categories, tags
        except Exception as e:
            print(f"Error retrieving metadata: {e}")
            return 'Unknown Title', [], []

