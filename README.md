# RomM PS2 Downloader

Lists PS2 games from RomM and downloads the selected game to `/srv/ps2smb/DVD/`.

1. Copy `.env.example` to `.env` and add your RomM URL and read-only API token.
2. Install dependencies: `python3 -m pip install -r requirements.txt`
3. Run: `python3 download_ps2.py`

The user running the script needs write permission to the destination folder.

