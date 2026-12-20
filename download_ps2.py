#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

DESTINATION = Path("/srv/ps2smb/DVD")
PAGE_SIZE = 1000
CHUNK_SIZE = 1024 * 1024


def get_page(data):
    """Handle a plain list or a common paginated response."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("items", [])
    return []


def is_ps2(rom):
    platform = rom.get("platform") or {}

    if isinstance(platform, dict):
        values = [platform.get("name", ""), platform.get("slug", "")]
    else:
        values = [str(platform)]

    values.extend([
        rom.get("platform_name", ""),
        rom.get("platform_slug", ""),
    ])

    return any("ps2" in str(value).lower() for value in values)


def safe_filename(name):
    """Keep only the filename, not any directory components."""
    return Path(str(name)).name


def main():
    load_dotenv()

    base_url = os.getenv("ROMM_URL", "").rstrip("/")
    api_key = os.getenv("ROMM_API_KEY", "")

    if not base_url or not api_key:
        sys.exit("Set ROMM_URL and ROMM_API_KEY in your .env file.")

    api_url = base_url if base_url.endswith("/api") else f"{base_url}/api"
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {api_key}"})

    print(f"Fetching games from {base_url}...")
    roms = []
    offset = 0

    try:
        while True:
            response = session.get(
                f"{api_url}/roms",
                params={"limit": PAGE_SIZE, "offset": offset},
                timeout=30,
            )
            response.raise_for_status()
            page = get_page(response.json())
            roms.extend(page)
            print(f"Retrieved {len(roms)} game records...")

            if len(page) < PAGE_SIZE:
                break
            offset += PAGE_SIZE

    except requests.RequestException as exc:
        sys.exit(f"Could not fetch the RomM game list: {exc}")

    ps2_games = [rom for rom in roms if is_ps2(rom)]

    if not ps2_games:
        if roms:
            sample = roms[0]
            print("No PS2 games matched. Sample platform fields:")
            print({
                key: sample.get(key)
                for key in ("platform", "platform_id", "platform_name", "platform_slug")
            })
        else:
            print("The RomM API returned no ROM records.")
        sys.exit("Check the platform fields and API response in your RomM /api/docs.")

    ps2_games.sort(key=lambda game: str(game.get("name", "")).lower())
    print(f"\nFound {len(ps2_games)} PS2 game(s):")

    for index, game in enumerate(ps2_games, start=1):
        name = game.get("name", "(unnamed)")
        filename = game.get("fs_name") or game.get("file_name") or ""
        suffix = f" — {filename}" if filename else ""
        print(f"{index:3}. {name}{suffix}")

    try:
        choice = int(input("\nSelect a game number to download: "))
        if not 1 <= choice <= len(ps2_games):
            raise ValueError
    except ValueError:
        sys.exit("Please enter a valid number from the list.")

    game = ps2_games[choice - 1]
    rom_id = game.get("id")
    filename = game.get("fs_name") or game.get("file_name") or game.get("name")

    if rom_id is None or not filename:
        sys.exit("This game is missing an ID or filename in the API response.")

    filename = safe_filename(filename)
    if not filename:
        sys.exit("Could not determine a valid filename for this game.")

    DESTINATION.mkdir(parents=True, exist_ok=True)
    destination = DESTINATION / filename

    if destination.exists():
        sys.exit(f"File already exists; not overwriting it: {destination}")

    download_url = (
        f"{api_url}/roms/{rom_id}/content/{quote(filename, safe='')}"
    )

    print(f"\nSelected: {game.get('name', filename)}")
    print(f"Filename: {filename}")
    print(f"Saving to: {destination}")
    print("Starting download...")

    try:
        with session.get(
            download_url,
            stream=True,
            timeout=(30, 300),
        ) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length", 0))
            downloaded = 0
            started_at = time.monotonic()

            with destination.open("wb") as output:
                for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                    if not chunk:
                        continue

                    output.write(chunk)
                    downloaded += len(chunk)

                    elapsed = max(time.monotonic() - started_at, 0.001)
                    speed_mib_s = downloaded / (1024**2) / elapsed

                    if total:
                        percent = downloaded * 100 / total
                        progress = (
                            f"{percent:5.1f}%  "
                            f"{downloaded / 1024**2:.1f} / "
                            f"{total / 1024**2:.1f} MiB  "
                            f"{speed_mib_s:.2f} MiB/s"
                        )
                    else:
                        progress = (
                            f"{downloaded / 1024**2:.1f} MiB  "
                            f"{speed_mib_s:.2f} MiB/s"
                        )

                    print(f"\r{progress}", end="", flush=True)

        print(f"\nDownload complete: {destination}")

    except requests.RequestException as exc:
        destination.unlink(missing_ok=True)
        sys.exit(f"\nDownload failed: {exc}")


if __name__ == "__main__":
    main()

