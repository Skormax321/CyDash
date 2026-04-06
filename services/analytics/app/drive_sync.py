from __future__ import annotations

import io
import json
from pathlib import Path

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from app.config import Settings


def _creds(settings: Settings):
    raw = settings.google_service_account_json.strip()
    if not raw:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON is not set")
    if raw.startswith("{"):
        info = json.loads(raw)
    else:
        info = json.loads(Path(raw).read_text())
    return service_account.Credentials.from_service_account_info(
        info,
        scopes=["https://www.googleapis.com/auth/drive.readonly"],
    )


def download_drive_file(settings: Settings, dest: Path) -> None:
    creds = _creds(settings)
    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    file_id = settings.drive_file_id.strip()
    if not file_id and settings.drive_folder_id:
        q = f"name = '{settings.drive_filename}' and '{settings.drive_folder_id}' in parents and trashed = false"
        res = (
            service.files()
            .list(q=q, spaces="drive", fields="files(id, name)", pageSize=10)
            .execute()
        )
        files = res.get("files", [])
        if not files:
            raise FileNotFoundError(f"No file named {settings.drive_filename} in folder {settings.drive_folder_id}")
        file_id = files[0]["id"]
    if not file_id:
        raise ValueError("Set DRIVE_FILE_ID or DRIVE_FOLDER_ID + DRIVE_FILENAME")

    request = service.files().get_media(fileId=file_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fh = io.BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    dest.write_bytes(fh.getvalue())
