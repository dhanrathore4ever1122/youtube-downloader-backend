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


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "ok",
        "message": "YouTube downloader backend is running"
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


def is_youtube_url(url):
    return bool(
        re.match(
            r"^https?://(www\.)?(youtube\.com|youtu\.be)/",
            url,
            re.I
        )
    )


@app.route("/download", methods=["POST"])
def download():

    if not YTDLP:
        return jsonify({
            "error": "yt-dlp is not installed on the server."
        }), 500

    data = request.get_json(silent=True) or {}

    url = (data.get("url") or "").strip()
    mode = data.get("mode", "video")
    quality = str(data.get("quality", "720"))

    if not url or not is_youtube_url(url):
        return jsonify({
            "error": "Please provide a valid YouTube URL."
        }), 400

    temp_dir = Path(
        tempfile.mkdtemp(prefix="youtube_download_")
    )

    output_template = str(
        temp_dir / "%(title).120s [%(id)s].%(ext)s"
    )

    try:

        if mode == "audio":

            cmd = [
                YTDLP,
                "--no-playlist",
                "-x",
                "--audio-format",
                "mp3",
                "--audio-quality",
                "0",
                "-o",
                output_template,
                url
            ]

        else:

            if quality == "best":

                format_string = "bv*+ba/b"

            else:

                try:
                    height = int(quality)
                except:
                    height = 720

                format_string = (
                    f"bv*[height<={height}]+ba/"
                    f"b[height<={height}]"
                )

            cmd = [
                YTDLP,
                "--no-playlist",
                "-f",
                format_string,
                "--merge-output-format",
                "mp4",
                "-o",
                output_template,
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

            error_lines = (
                result.stderr.strip().splitlines()
            )

            error_message = (
                error_lines[-1]
                if error_lines
                else "Download failed."
            )

            shutil.rmtree(
                temp_dir,
                ignore_errors=True
            )

            return jsonify({
                "error": error_message
            }), 500


        files = [
            file
            for file in temp_dir.iterdir()
            if file.is_file()
            and not file.name.endswith(
                (".part", ".ytdl")
            )
        ]


        if not files:

            shutil.rmtree(
                temp_dir,
                ignore_errors=True
            )

            return jsonify({
                "error": "No downloaded file was created."
            }), 500


        file_path = max(
            files,
            key=lambda p: p.stat().st_size
        )


        response = send_file(
            file_path,
            as_attachment=True,
            download_name=file_path.name
        )


        @response.call_on_close
        def cleanup():
            shutil.rmtree(
                temp_dir,
                ignore_errors=True
            )


        return response


    except subprocess.TimeoutExpired:

        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )

        return jsonify({
            "error": "Download timed out."
        }), 504


    except Exception as e:

        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )

        return jsonify({
            "error": str(e)
        }), 500


if __name__ == "__main__":

    port = int(
        os.environ.get("PORT", 10000)
    )

    app.run(
        host="0.0.0.0",
        port=port
    )
