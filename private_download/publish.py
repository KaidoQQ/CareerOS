"""Publish only verified beta builds to an isolated, unshared Drive folder."""
import base64
import json
import os
from pathlib import Path

from job_studio import update_package as package


def verify(feed, key):
    info = package.signed_manifest(base64.b64decode(feed["manifest"], validate=True),
                                   feed["signature"], key)
    if not package.is_beta(info["version"]):
        raise ValueError("Beta required")
    return info


def publish(folder, version, key, drive, parent):
    feed = dict(manifest=base64.b64encode((folder / "update.json").read_bytes()).decode(),
                signature=(folder / "update.sig").read_text("ascii").strip())
    info = verify(feed, key)
    path = folder / info["file"]
    if info["version"] != version or path.stat().st_size != info["size"] or package.digest(path) != info["sha256"]:
        raise ValueError("Unexpected installer")
    acl = drive.permissions().list(fileId=parent, fields="nextPageToken,permissions(role)").execute()
    if acl.get("nextPageToken") or acl["permissions"] != [{"role": "owner"}]:
        raise ValueError("Require owner-only folder")
    files = drive.files()
    result = files.list(q=f"'{parent}' in parents and trashed=false and name='release.json'",
                        fields="nextPageToken,files(id)").execute()
    pointers = result["files"]
    if len(pointers) > 1 or result.get("nextPageToken"):
        raise ValueError("Ambiguous pointer")
    if pointers:
        pointer = pointers[0]["id"]
        old = verify(json.loads(files.get_media(fileId=pointer).execute()), key)
        if package.version(old["version"]) >= package.version(version) and old != info:
            raise ValueError("Refuse rollback or replacement")
    from googleapiclient.http import MediaFileUpload, MediaInMemoryUpload
    upload = files.create(body={"name": path.name, "parents": [parent]}, keepRevisionForever=True,
                          media_body=MediaFileUpload(str(path), mimetype="application/octet-stream", resumable=True),
                          fields="id,size,sha256Checksum").execute()
    if int(upload["size"]) != info["size"] or upload["sha256Checksum"] != info["sha256"]:
        raise ValueError("Drive integrity check failed")
    data = MediaInMemoryUpload(json.dumps(dict(feed, id=upload["id"])).encode(), mimetype="application/json")
    if pointers:
        files.update(fileId=pointer, media_body=data).execute()
    else:
        files.create(body={"name": "release.json", "parents": [parent]}, media_body=data).execute()


if __name__ == "__main__":
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"], client_id=os.environ["CLIENT_ID"],
                        client_secret=os.environ["CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token")
    publish(Path("dist"), os.environ["VERSION"], Path("desktop/update.pub").read_text().strip(),
            build("drive", "v3", credentials=creds), os.environ["FOLDER"])
