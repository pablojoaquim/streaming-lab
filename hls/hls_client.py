# hls_client.py
import time
import subprocess
import requests
import m3u8
from urllib.parse import urljoin

PLAYLIST_URL = "http://localhost:8080/stream.m3u8"
SEEN = set()

def download_segment(url):
    # we stream to stdout and pipe into ffplay for playback
    # but simplest: call ffplay directly on the URL (or download then play)
    # We'll just call ffplay for each segment here:
    subprocess.Popen(["ffplay", "-autoexit", "-i", url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def poll_playlist():
    r = requests.get(PLAYLIST_URL, timeout=5)
    r.raise_for_status()
    playlist = m3u8.loads(r.text)
    base = PLAYLIST_URL.rsplit('/', 1)[0] + '/'
    segments = playlist.segments
    return [urljoin(base, seg.uri) for seg in segments]

def main():
    print("Starting HLS poller. Press Ctrl+C to quit.")
    try:
        while True:
            try:
                seg_urls = poll_playlist()
            except Exception as e:
                print("Playlist fetch error:", e)
                time.sleep(1)
                continue

            for url in seg_urls:
                if url not in SEEN:
                    SEEN.add(url)
                    print("Playing", url)
                    # spawn ffplay so it plays asynchronously
                    download_segment(url)
            time.sleep(0.8)  # poll interval (tune to target segment duration)
    except KeyboardInterrupt:
        print("Client stopped")

if __name__ == "__main__":
    main()
