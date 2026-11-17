"""
Copyleft 2026, Germano Castanho
Licensed under the GNU GPL v3.0
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

import requests

from .mvsep import create_separation, download_stems, wait_for_result
from .youtube import download_audio


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create a Hammond backing track from a YouTube song."
    )
    parser.add_argument("video_url", help="HTTPS URL of the YouTube video")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory for the source MP3 and stems (optional)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    api_token = os.environ.get("MVSEP_API_TOKEN")
    if not api_token:
        parser.error("Set MVSEP_API_TOKEN to a valid MVSEP API key.")

    try:
        audio_path = download_audio(args.video_url, args.output_dir)
        print(f"Downloaded audio: {audio_path}")
        with requests.Session() as session:
            job_hash = create_separation(audio_path, api_token, session)
            print(f"Separation submitted. Job hash: {job_hash}")
            result = wait_for_result(job_hash, session)
            output_paths = download_stems(
                result.get("files"),
                audio_path,
                args.output_dir,
                session,
            )
        for output_path in output_paths:
            print(f"Separated file: {output_path}")
    except (
        OSError,
        requests.RequestException,
        RuntimeError,
        TimeoutError,
        ValueError,
    ) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        details = e.stderr.strip() if e.stderr else str(e)
        print(f"yt-dlp failed: {details}", file=sys.stderr)
        return 1
    return 0
