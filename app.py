from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
import os
import uuid
import re
import threading
import time
from pathlib import Path

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

# ========== تحميل cookies وإصلاح صيغتها ==========
COOKIES_FILE = Path("cookies.txt")

def fix_cookies(text: str) -> str:
    """إصلاح cookies إذا فسدت التابات أو الأسطر أثناء النسخ"""
    text = text.replace('\\n', '\n').replace('\\t', '\t')
    out = []
    for line in text.splitlines():
        line = line.rstrip()
        if not line or line.startswith('#'):
            out.append(line)
            continue
        if len(line.split('\t')) == 7:
            out.append(line)
            continue
        parts = line.split()
        if len(parts) == 7:
            out.append('\t'.join(parts))
        else:
            out.append(line)
    return '\n'.join(out)

_env_cookies = os.environ.get("YOUTUBE_COOKIES", "").strip()
if _env_cookies:
    COOKIES_FILE.write_text(fix_cookies(_env_cookies))

def cookie_lines():
    if not COOKIES_FILE.exists():
        return 0
    return len([l for l in COOKIES_FILE.read_text().splitlines()
                if l.strip() and not l.startswith('#')])

def base_opts():
    opts = {'quiet': True, 'no_warnings': True}
    if COOKIES_FILE.exists() and cookie_lines() > 0:
        opts['cookiefile'] = str(COOKIES_FILE)
    else:
        opts['extractor_args'] = {
            'youtube': {'player_client': ['android_vr', 'tv', 'ios', 'mweb']}
        }
    return opts

def cleanup():
    while True:
        time.sleep(1800)
        now = time.time()
        for f in DOWNLOAD_DIR.iterdir():
            if f.is_file() and now - f.stat().st_mtime > 3600:
                try: f.unlink()
                except: pass

threading.Thread(target=cleanup, daemon=True).start()

def is_youtube(url):
    return bool(re.match(r'^(https?:\/\/)?(www\.)?(youtube\.com\/(watch\?v=|embed\/|shorts\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})', url))

@app.after_request
def add_cors(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return response

@app.route('/')
def home():
    return jsonify({
        'name': 'Yumi Download API',
        'status': 'online',
        'cookies_loaded': COOKIES_FILE.exists() and cookie_lines() > 0,
        'cookie_lines': cookie_lines()
    })

@app.route('/api/info')
def info():
    url = request.args.get('url', '')
    if not is_youtube(url):
        return jsonify({'error': 'رابط غير صالح'}), 400
    try:
        with yt_dlp.YoutubeDL(base_opts()) as ydl:
            inf = ydl.extract_info(url, download=False)
        return jsonify({
            'title': inf.get('title'),
            'duration': inf.get('duration'),
            'thumbnail': inf.get('thumbnail'),
            'uploader': inf.get('uploader')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/download', methods=['POST', 'OPTIONS'])
def download():
    if request.method == 'OPTIONS':
        return '', 204
    data = request.json or {}
    url = data.get('url', '')
    fmt = data.get('format', 'video')
    if not is_youtube(url):
        return jsonify({'error': 'رابط غير صالح'}), 400
    file_id = str(uuid.uuid4())
    is_audio = fmt == 'audio'
    out_path = DOWNLOAD_DIR / f"{file_id}.%(ext)s"

    opts = base_opts()
    opts['outtmpl'] = str(out_path)
    if is_audio:
        opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
        })
    else:
        opts['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
        opts['merge_output_format'] = 'mp4'

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            inf = ydl.extract_info(url, download=True)
        actual = None
        for f in DOWNLOAD_DIR.iterdir():
            if f.stem == file_id:
                actual = f
                break
        if not actual:
            return jsonify({'error': 'الملف غير موجود'}), 404
        return jsonify({
            'success': True,
            'title': inf.get('title', 'فيديو'),
            'downloadUrl': f'/download/{actual.name}'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/download/<filename>')
def serve(filename):
    path = DOWNLOAD_DIR / filename
    if not path.exists():
        return 'غير موجود', 404
    return send_file(path, as_attachment=True)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
