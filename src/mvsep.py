"""
Copyleft 2026, Germano Castanho
Licensed under the GNU GPL v3.0
"""

import re
import time
from collections.abc import Iterator
from pathlib import Path

import requests
from dotenv import find_dotenv, load_dotenv

_ = load_dotenv(find_dotenv())


API_BASE = "https://mvsep.com/api"
SEPARATION_TYPE = "58"
HAMMOND_MODEL = "3"
OUTPUT_FORMAT = "0"
WAIT_TIMEOUT = 7200
POLL_INTERVAL = 30
RETRY_INTERVAL = 5


def create_separation(
    audio_path: Path,
    api_token: str,
    session: requests.Session,
) -> str:
    endpoint = f"{API_BASE}/separation/create"
    form_data = {
        "api_token": api_token,
        "sep_type": SEPARATION_TYPE,
        "add_opt1": HAMMOND_MODEL,
        "output_format": OUTPUT_FORMAT,
    }
    with audio_path.open("rb") as audio_file:
        response = session.post(
            endpoint,
            data=form_data,
            files={"audiofile": (audio_path.name, audio_file)},
            timeout=180,
        )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        message = payload.get("data", {}).get("message", "no details provided")
        raise RuntimeError(f"MVSEP rejected the separation request: {message}")

    job_hash = payload.get("data", {}).get("hash")
    if not job_hash:
        raise RuntimeError("The MVSEP response does not contain a job hash.")
    return job_hash


def wait_for_result(
    job_hash: str,
    session: requests.Session,
) -> dict[str, object]:
    endpoint = f"{API_BASE}/separation/get"
    deadline = time.monotonic() + WAIT_TIMEOUT
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out while waiting for job {job_hash}.")

        try:
            response = session.get(endpoint, params={"hash": job_hash}, timeout=30)
            response.raise_for_status()
        except requests.RequestException as e:
            is_network_error = isinstance(
                e, (requests.ConnectionError, requests.Timeout)
            )
            is_server_error = (
                isinstance(e, requests.HTTPError)
                and e.response is not None
                and e.response.status_code >= 500
            )
            if not (is_network_error or is_server_error):
                raise

            if is_server_error:
                status_code = e.response.status_code
                reason = e.response.reason or "Server Error"
                error_details = f"HTTP {status_code} {reason}"
            else:
                error_details = f"{type(e).__name__}: {e}"

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Timed out while checking job {job_hash}.") from e

            delay = min(RETRY_INTERVAL, remaining)
            print(
                "Temporary error while checking separation "
                f"({error_details}); "
                f"retrying in {delay:.0f} seconds.",
                flush=True,
            )
            time.sleep(delay)
            continue

        payload = response.json()
        status = payload.get("status")
        data = payload.get("data") or {}

        if status == "done":
            return data
        if status in {"failed", "not_found"}:
            message = data.get("message", status)
            raise RuntimeError(f"Separation failed: {message}")
        if status not in {"waiting", "processing", "distributing", "merging"}:
            raise RuntimeError(f"Unexpected status returned by MVSEP: {status!r}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out while waiting for job {job_hash}.")

        queue = data.get("current_order")
        queue_message = f" (queue position {queue})" if queue is not None else ""
        print(f"Separation status: {status}{queue_message}", flush=True)
        time.sleep(min(POLL_INTERVAL, max(0, deadline - time.monotonic())))


def _file_entries(files: object) -> list[tuple[str, object]]:
    if isinstance(files, list):
        return [("", item) for item in files]
    if isinstance(files, dict):
        if any(key in files for key in ("url", "link", "download_url", "file_url")):
            return [("", files)]
        entries = []
        for label, item in files.items():
            if isinstance(item, str):
                entries.append((str(label), {"url": item}))
            else:
                entries.append((str(label), item))
        return entries
    return []


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


def _download_url(value: object) -> str | None:
    if isinstance(value, dict):
        for key, item in value.items():
            if (
                key in {"url", "link", "download_url", "file_url"}
                and isinstance(item, str)
                and item.startswith("https://")
            ):
                return item
        for item in value.values():
            found = _download_url(item)
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _download_url(item)
            if found:
                return found
    elif isinstance(value, str) and value.startswith("https://"):
        return value
    return None


def select_stems(files: object) -> dict[str, str]:
    selected = {}
    for label, item in _file_entries(files):
        description = " ".join([label, *_strings(item)]).casefold()
        stem = None
        if re.search(r"\borgan\b", description):
            stem = "organ"
        elif re.search(r"\bother\b", description):
            stem = "other"

        url = _download_url(item)
        if stem and url:
            selected[stem] = url

    missing = {"organ", "other"} - selected.keys()
    if missing:
        raise RuntimeError(
            "Could not identify download links for these stems: "
            + ", ".join(sorted(missing))
        )
    return selected


def download_stems(
    files: object,
    audio_path: Path,
    output_dir: Path,
    session: requests.Session,
) -> list[Path]:
    stems = select_stems(files)
    downloaded = []
    for stem, url in stems.items():
        destination = output_dir / f"{audio_path.stem}_{stem}.mp3"
        partial_path = destination.with_suffix(destination.suffix + ".part")
        try:
            response = session.get(url, stream=True, timeout=60)
            response.raise_for_status()
            with partial_path.open("wb") as output_file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output_file.write(chunk)
            partial_path.replace(destination)
        finally:
            partial_path.unlink(missing_ok=True)
        downloaded.append(destination)
    return downloaded
