from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from pathlib import Path
import tempfile
import subprocess
import shutil
import os
import re

app = Flask(__name__)
CORS(app)

YTDLP = shutil.which("yt-dlp")

@app.get("/")
def health():
    return jsonify(status="ok")

def is_youtube_url(url: str) -> bool:
    return bool(re.match(r"^https?://(www\.)?(youtube\.com|youtu\.be)/", url, re.I))

@app.post("/download")
def download():
    if not YTDLP:
        return jsonify(error="yt-dlp is not installed on the server."), 500

    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    mode = data.get("mode", "video")
    quality = str(data.get("quality", "720"))

    if not url or not is_youtube_url(url):
        return jsonify(error="Please provide a valid YouTube URL."), 400

    temp_dir = Path(tempfile.mkdtemp(prefix="personal_downloader_"))
    output_template = str(temp_dir / "%(title).120s [%(id)s].%(ext)s")

    try:
        if mode == "audio":
            cmd = [
                YTDLP,
                "--no-playlist",
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", "0",
                "-o", output_template,
                url
            ]
        else:
            if quality == "best":
                fmt = "bv*+ba/b"
            else:
                try:
                    height = int(quality)
                except ValueError:
                    height = 720
                fmt = f"bv*[height<={height}]+ba/b[height<={height}]"

            cmd = [
                YTDLP,
                "--no-playlist",
                "-f", fmt,
                "--merge-output-format", "mp4",
                "-o", output_template,
                url
            ]

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=900
        )

        if result.returncode != 0:
            err = result.stderr.strip().splitlines()
            message = err[-1] if err else "yt-dlp could not download this video."
            return jsonify(error=message), 500

        files = [p for p in temp_dir.iterdir() if p.is_file() and not p.name.endswith((".part", ".ytdl"))]
        if not files:
            return jsonify(error="No output file was created."), 500

        file_path = max(files, key=lambda p: p.stat().st_size)

        response = send_file(
            file_path,
            as_attachment=True,
            download_name=file_path.name
        )

        @response.call_on_close
        def cleanup():
            shutil.rmtree(temp_dir, ignore_errors=True)

        return response

    except subprocess.TimeoutExpired:
        shutil.rmtree(temp_dir, ignore_errors=True)
        return jsonify(error="Download timed out."), 504
    except Exception as e:
        shutil.rmtree(temp_dir, ignore_errors=True)
        return jsonify(error=f"Server error: {e}"), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
