"""
Copyleft 2026, Germano Castanho
Licensed under the GNU GPL v3.0
"""

import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}


def download_audio(video_url: str, output_dir: Path) -> Path:
    parsed_url = urlparse(video_url)
    if parsed_url.scheme != "https" or parsed_url.hostname not in YOUTUBE_HOSTS:
        raise ValueError("Provide a valid YouTube HTTPS URL.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_template = output_dir / "%(title).150B [%(id)s].%(ext)s"
    command = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-playlist",
        "--extract-audio",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "0",
        "--output",
        str(output_template),
        "--print",
        "after_move:filepath",
        video_url,
    ]
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    output_lines = result.stdout.strip().splitlines()
    if not output_lines:
        raise RuntimeError("yt-dlp did not report the downloaded MP3 path.")

    audio_path = Path(output_lines[-1])
    if not audio_path.is_file():
        raise RuntimeError("yt-dlp finished, but the MP3 file was not found.")
    return audio_path
