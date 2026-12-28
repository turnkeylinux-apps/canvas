"""Verify Canvas turns real course uploads into scaled previews."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from content_transfers import Canvas, check


def verify_preview(canvas, fid, target, expected, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        url = canvas.api(f"files/{fid}").get("thumbnail_url")
        if url:
            canvas.download(url, target)
            size = subprocess.check_output(
                ["identify", "-format", "%m %wx%h", str(target)], text=True
            )
            # Canvas can serve a valid 1x1 GIF until the worker finishes.
            if size != "GIF 1x1":
                check(size == expected, f"File {fid}: expected {expected}, received {size}")
                print(f"File {fid} preview {size}", flush=True)
                return
        time.sleep(2)
    raise RuntimeError(f"File {fid} did not receive a preview within {timeout}s")


def run(canvas, course):
    with tempfile.TemporaryDirectory() as directory:
        pending = []
        for ext, mime, geometry, expected in (
            ("png", "image/png", "600x400", "PNG 128x85"),
            ("jpg", "image/jpeg", "1920x1080", "JPEG 128x72"),
        ):
            file = Path(directory) / f"thumbnail-{time.time_ns()}.{ext}"
            subprocess.run(["convert", "-size", geometry, "gradient:red-blue", str(file)], check=True)
            pre = canvas.api(f"{course}/files", name=file.name, size=file.stat().st_size,
                             content_type=mime, parent_folder_path="/")
            canvas.upload(pre, file)
            files = canvas.api(f"{course}/files?search_term={file.name}")
            [uploaded] = [item for item in files if item["display_name"] == file.name]
            check(canvas.request(uploaded["url"]) == file.read_bytes(), "Original image changed")
            pending.append((uploaded["id"], expected))
        for fid, expected in pending:
            verify_preview(canvas, fid, Path(directory) / "preview", expected)


if __name__ == "__main__":
    run(Canvas(sys.argv[1], sys.stdin.readline().strip()), "courses/" + sys.argv[2])
