from flask import Flask, request, jsonify, send_file
import yt_dlp
import os
import uuid
import re
import threading
import time
from pathlib import Path

app = Flask(__name__)
DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

# تنظيف تلقائي كل 30 دقيقة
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
    return bool(re.match(r'^(https?:\/\/)?(www\.)?(youtube\.com\/(watch\?v=|embed\/|shorts\/)|youtu\.be\/)[a-zA-Z0-9_-]{11}', url))

@app.route('/')
def home():
    return jsonify({
        'name': 'Yumi Download API',
        'status': 'online',
        'endpoints': {
            'info': 'GET /api/info?url=...',
            'download': 'POST /api/download'
        }
    })

@app.route('/api/info')
def info():
    url = request.args.get('url', '')
    if not is_youtube(url):
        return jsonify({'error': 'رابط غير صالح'}), 400
    try:
        with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
            info = ydl.extract_info(url, download=False)
        return jsonify({
            'title': info.get('title'),
            'duration': info.get('duration'),
            'thumbnail': info.get('thumbnail'),
            'uploader': info.get('uploader')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/download', methods=['POST'])
def download():
    data = request.json or {}
    url = data.get('url', '')
    fmt = data.get('format', 'video')
    
    if not is_youtube(url):
        return jsonify({'error': 'رابط غير صالح'}), 400
    
    file_id = str(uuid.uuid4())
    is_audio = fmt == 'audio'
    ext = 'mp3' if is_audio else 'mp4'
    out_path = DOWNLOAD_DIR / f"{file_id}.%(ext)s"
    
    ydl_opts = {
        'outtmpl': str(out_path),
        'quiet': True,
        'no_warnings': True,
    }
    
    if is_audio:
        ydl_opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }]
        })
    else:
        ydl_opts['format'] = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'
        ydl_opts['merge_output_format'] = 'mp4'
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
        
        # البحث عن الملف الفعلي (قد يكون بامتداد مختلف)
        actual_file = None
        for f in DOWNLOAD_DIR.iterdir():
            if f.stem == file_id:
                actual_file = f
                break
        
        if not actual_file:
            return jsonify({'error': 'الملف غير موجود'}), 404
        
        return jsonify({
            'success': True,
            'title': info.get('title', 'فيديو'),
            'downloadUrl': f'/download/{actual_file.name}'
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
