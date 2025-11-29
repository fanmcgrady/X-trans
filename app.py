"""
X-Trans 安全文件传输系统
主应用
"""
import atexit
from functools import wraps
from flask import Flask, request, jsonify, render_template, send_file, session, redirect
from apscheduler.schedulers.background import BackgroundScheduler
import io

import config
from utils.storage import storage
from utils.database import db
from utils.obfuscator import obfuscator


app = Flask(__name__)
app.config['SECRET_KEY'] = config.SECRET_KEY
app.config['MAX_CONTENT_LENGTH'] = config.MAX_FILE_SIZE


def get_client_ip():
    """获取客户端真实IP"""
    if request.headers.get('X-Forwarded-For'):
        return request.headers['X-Forwarded-For'].split(',')[0].strip()
    if request.headers.get('X-Real-IP'):
        return request.headers['X-Real-IP']
    return request.remote_addr


def login_required(f):
    """登录验证装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'error': '未授权访问'}), 401
            return redirect('login')
        return f(*args, **kwargs)
    return decorated_function


def cleanup_expired_files():
    """定期清理过期文件"""
    count = storage.cleanup_expired()
    if count > 0:
        print(f"[Cleanup] 清理了 {count} 个过期文件")


# 设置定时清理任务
scheduler = BackgroundScheduler()
scheduler.add_job(
    func=cleanup_expired_files,
    trigger="interval",
    minutes=config.CLEANUP_INTERVAL_MINUTES
)
scheduler.start()

atexit.register(lambda: scheduler.shutdown())


# ==================== 页面路由 ====================

@app.route('/u')
def index():
    """上传页面（隐藏入口）"""
    return render_template('upload.html', max_size_mb=config.MAX_FILE_SIZE // (1024 * 1024))


@app.route('/f/<link_id>')
def download_page(link_id: str):
    """下载页面"""
    file_info = storage.get_file_info(link_id)
    if not file_info:
        return render_template('expired.html', base_path='../'), 404
    
    html_content = render_template(
        'download.html',
        link_id=link_id,
        filename=file_info['filename'],
        size=file_info['size'],
        expire_time=file_info['expire_time']
    )
    
    obfuscated_html = obfuscator.obfuscate_html(html_content, level='heavy')
    
    return obfuscated_html


@app.route('/login')
def login_page():
    """登录页面"""
    if session.get('logged_in'):
        return redirect('logs')
    return render_template('login.html')


@app.route('/logs')
@login_required
def logs_page():
    """日志页面"""
    return render_template('logs.html')


@app.route('/logout')
def logout():
    """登出"""
    session.clear()
    return redirect('u')


# ==================== API 路由 ====================

@app.route('/api/login', methods=['POST'])
def api_login():
    """登录验证 API"""
    data = request.get_json()
    password = data.get('password', '')
    
    if db.verify_password(password):
        session['logged_in'] = True
        session.permanent = True
        return jsonify({'success': True})
    
    return jsonify({'error': '口令错误'}), 401


@app.route('/api/upload', methods=['POST'])
def api_upload():
    """文件上传 API"""
    if 'file' not in request.files:
        return jsonify({'error': '没有文件'}), 400
    
    file = request.files['file']
    original_filename = request.form.get('filename', 'unknown.zip')
    
    if file.filename == '':
        return jsonify({'error': '文件名为空'}), 400
    
    file_data = file.read()
    
    if len(file_data) == 0:
        return jsonify({'error': '文件为空'}), 400
    
    if len(file_data) > config.MAX_FILE_SIZE:
        return jsonify({'error': f'文件太大，最大 {config.MAX_FILE_SIZE // (1024*1024)}MB'}), 400
    
    client_ip = get_client_ip()
    result = storage.save_file(file_data, original_filename, upload_ip=client_ip)
    
    # 下载链接使用 /f/ 路径（与上传页面同级）
    download_url = f"f/{result['link_id']}"
    
    return jsonify({
        'success': True,
        'link_id': result['link_id'],
        'download_url': download_url,
        'filename': result['filename'],
        'size': result['size'],
        'expire_time': result['expire_time']
    })


@app.route('/api/file-info/<link_id>')
def api_file_info(link_id: str):
    """获取文件信息 API"""
    file_info = storage.get_file_info(link_id)
    if not file_info:
        return jsonify({'error': '链接无效或已过期'}), 404
    
    return jsonify({
        'filename': file_info['filename'],
        'size': file_info['size'],
        'expire_time': file_info['expire_time']
    })


@app.route('/api/download/<link_id>')
def api_download(link_id: str):
    """文件下载 API"""
    file_info = storage.get_file_info(link_id)
    if not file_info:
        return jsonify({'error': '链接无效或已过期'}), 404
    
    file_data = storage.get_file_data(link_id)
    if not file_data:
        return jsonify({'error': '文件不存在'}), 404
    
    client_ip = get_client_ip()
    should_delete = storage.increment_download(link_id, download_ip=client_ip)
    
    response = send_file(
        io.BytesIO(file_data),
        mimetype='application/octet-stream',
        as_attachment=True,
        download_name='encrypted.bin'
    )
    
    if should_delete:
        storage.delete_file(link_id)
    
    return response


@app.route('/api/logs/stats')
@login_required
def api_logs_stats():
    """获取统计信息"""
    stats = db.get_statistics()
    return jsonify(stats)


@app.route('/api/logs/files')
@login_required
def api_logs_files():
    """获取文件列表"""
    page = request.args.get('page', 1, type=int)
    limit = 20
    offset = (page - 1) * limit
    
    files = db.get_all_files(limit=limit, offset=offset)
    return jsonify(files)


@app.route('/api/logs/delete/<link_id>', methods=['POST'])
@login_required
def api_logs_delete(link_id: str):
    """删除文件记录"""
    storage.delete_file(link_id)
    return jsonify({'success': True})


# ==================== 错误处理 ====================

@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': f'文件太大，最大 {config.MAX_FILE_SIZE // (1024*1024)}MB'}), 413


@app.errorhandler(404)
def not_found(e):
    # 根据请求路径深度计算 base_path
    path = request.path.strip('/')
    depth = path.count('/') if path else 0
    base_path = '../' * depth if depth > 0 else ''
    return render_template('expired.html', base_path=base_path), 404


# ==================== 启动 ====================

if __name__ == '__main__':
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                    X-Trans 安全文件传输系统                    ║
╠══════════════════════════════════════════════════════════════╣
║  📤 上传页面: /u                                              ║
║  📥 下载链接: /f/{{id}}                                        ║
║  📊 日志页面: /logs                                           ║
╚══════════════════════════════════════════════════════════════╝
    """)
    app.run(host='0.0.0.0', port=5000, debug=True)
