from pathlib import Path


class FakeDownloader:
    requests = []

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def download(self, urls):
        Path(self.options['outtmpl'].replace('%(ext)s', 'm4a')).write_bytes(b'audio')

    def extract_info(self, url, download=True):
        self.requests.append(url)
        self.download([url])
        return {'id': 'abcdefghijk', 'title': 'Title', 'ext': 'm4a'}

    def prepare_filename(self, info):
        return self.options['outtmpl'].replace('%(ext)s', info['ext'])


