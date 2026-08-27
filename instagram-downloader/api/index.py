from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route('/', methods=['GET'])
def home():
    return jsonify({
        'status': 'online',
        'message': 'API is working'
    })

@app.route('/download', methods=['GET'])
def download():
    url = request.args.get('url')
    if not url:
        return jsonify({'error': 'No URL provided'}), 400
    return jsonify({
        'success': True,
        'message': 'Download will work soon',
        'url': url
    })

# CRITICAL: This must exist for Vercel
def handler(request, context):
    return app(request)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
