from flask import Flask, request, jsonify
import subprocess
import os
import base64
import time
import re
import tempfile
import shutil
import sys
import json
import logging
from urllib.parse import urlparse

# ============================================================
# SETUP
# ============================================================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)

# ============================================================
# INSTALL REQUESTS (Vercel compatible)
# ============================================================
try:
    import requests
except ImportError:
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'requests', '--target', '/tmp'])
    sys.path.insert(0, '/tmp')
    import requests

# ============================================================
# URL_EXTRACTOR
# ============================================================

def extract_shortcode(url):
    if not url:
        return None
    
    url = url.strip()
    
    patterns = [
        r'(?:instagram\.com|instagr\.am)/(?:reel|p|tv|share)/([A-Za-z0-9_-]+)',
        r'(?:instagram\.com|instagr\.am)/p/([A-Za-z0-9_-]+)',
        r'(?:instagram\.com|instagr\.am)/reel/([A-Za-z0-9_-]+)',
        r'(?:instagram\.com|instagr\.am)/([A-Za-z0-9_-]{8,})',
        r'igshid=([A-Za-z0-9_-]+)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url, re.IGNORECASE)
        if match:
            shortcode = match.group(1)
            if shortcode and len(shortcode) >= 5:
                return shortcode
    
    try:
        parsed = urlparse(url)
        if parsed.path:
            parts = parsed.path.split('/')
            for part in parts:
                if part and len(part) >= 5 and re.match(r'^[A-Za-z0-9_-]+$', part):
                    if part not in ['reel', 'p', 'tv', 'share']:
                        return part
    except:
        pass
    
    return None

def download_instagram_video(url, output_path):
    shortcode = extract_shortcode(url)
    
    # METHOD 1: GraphQL Direct
    if shortcode:
        try:
            api_url = f'https://www.instagram.com/p/{shortcode}/?__a=1&__d=dis'
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'application/json, text/plain, */*',
                'X-Requested-With': 'XMLHttpRequest',
                'Referer': f'https://www.instagram.com/p/{shortcode}/',
            }
            
            response = requests.get(api_url, headers=headers, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                video_url = None
                
                if 'graphql' in data and 'shortcode_media' in data['graphql']:
                    media = data['graphql']['shortcode_media']
                    if 'video_url' in media:
                        video_url = media['video_url']
                    elif 'edge_sidecar_to_children' in media:
                        edges = media['edge_sidecar_to_children']['edges']
                        if edges and 'video_url' in edges[0]['node']:
                            video_url = edges[0]['node']['video_url']
                
                if video_url:
                    return download_direct(video_url, output_path)
        except:
            pass
    
    # METHOD 2: Page Extraction
    if shortcode:
        try:
            page_url = f'https://www.instagram.com/p/{shortcode}/'
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            }
            
            response = requests.get(page_url, headers=headers, timeout=15)
            if response.status_code == 200:
                html = response.text
                
                patterns = [
                    r'"video_url":"([^"]+)"',
                    r'"video_versions":\[\{"url":"([^"]+)"',
                    r'<meta property="og:video" content="([^"]+)"',
                    r'https://[a-zA-Z0-9.-]+\.cdninstagram\.com/[^"\']+\.mp4[^"\']*',
                ]
                
                for pattern in patterns:
                    matches = re.findall(pattern, html)
                    for match in matches:
                        video_url = match.replace('\\/', '/')
                        if video_url.startswith('//'):
                            video_url = 'https:' + video_url
                        if video_url.startswith('http') and ('.mp4' in video_url or 'cdninstagram' in video_url):
                            return download_direct(video_url, output_path)
        except:
            pass
    
    # METHOD 3: yt-dlp (if available)
    try:
        subprocess.run(['yt-dlp', '--version'], capture_output=True, check=True, timeout=5)
        cmd = ['yt-dlp', '-f', 'best[ext=mp4]', '-o', output_path, '--no-playlist', '--quiet', '--no-warnings', '--ignore-errors', '--force-ipv4', '--no-check-certificate', url]
        subprocess.run(cmd, timeout=120, capture_output=True, text=True)
        if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return True, "yt-dlp"
    except:
        pass
    
    return False, "All methods failed"

def download_direct(video_url, output_path):
    for attempt in range(3):
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'video/mp4,video/webm,video/*;q=0.9,*/*;q=0.8',
                'Accept-Encoding': 'identity',
                'Connection': 'keep-alive',
                'Referer': 'https://www.instagram.com/',
            }
            
            response = requests.get(video_url, headers=headers, timeout=60, stream=True)
            
            if response.status_code in [200, 206]:
                with open(output_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                
                if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                    return True, "Download successful"
            
            time.sleep(2 ** attempt)
        except:
            continue
    
    return False, "Download failed"

# ============================================================
# FLASK ROUTES
# ============================================================

@app.route('/', methods=['GET'])
def root():
    return jsonify({
        'service': 'Instagram Downloader API',
        'version': '1.0.0',
        'status': 'online',
        'endpoints': {
            '/download': 'GET - Download video (use ?url=URL)',
            '/': 'GET - This info'
        },
        'example': '/download?url=https://www.instagram.com/reel/ABC123/'
    })

@app.route('/download', methods=['GET'])
def download_file():
    url = request.args.get('url')
    
    if not url:
        return jsonify({'error': 'Missing URL parameter'}), 400
    
    shortcode = extract_shortcode(url)
    if not shortcode:
        return jsonify({'error': 'Invalid Instagram URL'}), 400
    
    temp_dir = tempfile.mkdtemp()
    output_path = os.path.join(temp_dir, f'{shortcode}.mp4')
    
    try:
        success, message = download_instagram_video(url, output_path)
        
        if success and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            with open(output_path, 'rb') as f:
                file_data = f.read()
            
            shutil.rmtree(temp_dir, ignore_errors=True)
            
            return jsonify({
                'success': True,
                'shortcode': shortcode,
                'file_size': os.path.getsize(output_path),
                'base64': base64.b64encode(file_data).decode('utf-8'),
                'filename': f'{shortcode}.mp4'
            })
        
        shutil.rmtree(temp_dir, ignore_errors=True)
        return jsonify({'error': 'Download failed', 'reason': message}), 500
        
    except Exception as e:
        shutil.rmtree(temp_dir, ignore_errors=True)
        return jsonify({'error': str(e)}), 500

# ============================================================
# VERCEL HANDLER
# ============================================================

def handler(request, context):
    """Vercel serverless function handler"""
    return app(request)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port, debug=False)
