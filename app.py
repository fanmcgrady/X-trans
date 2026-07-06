"""
X-Trans 安全文件传输系统
主应用
"""
import atexit
import os
import uuid
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_file, session, redirect
from apscheduler.schedulers.background import BackgroundScheduler
import io

import config
from utils.storage import storage, get_ip_location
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
    """定期清理过期文件（闪传 + 网店链接）"""
    count = storage.cleanup_expired()
    if count > 0:
        print(f"[Cleanup] 清理了 {count} 个过期闪传文件")
    shop_count = db.mark_expired_shop_links()
    if shop_count > 0:
        print(f"[Cleanup] 标记了 {shop_count} 个过期网店链接")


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


@app.route('/shop')
@login_required
def shop_page():
    """网店管理页面"""
    return render_template('shop.html')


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


# ==================== 网店页面路由 ====================

@app.route('/d/<link_id>')
def shop_download_page(link_id: str):
    """网店文件下载页面（公开）"""
    link = db.get_shop_link(link_id)
    if not link:
        return render_template('expired.html', base_path='../'), 404

    if link['status'] != 'active':
        return render_template('expired.html', base_path='../'), 404

    expire_time = datetime.fromisoformat(link['expire_time'])
    if datetime.now() > expire_time:
        db.update_shop_link_status(link_id, 'expired')
        return render_template('expired.html', base_path='../'), 404

    if link['download_count'] >= link['max_downloads']:
        db.update_shop_link_status(link_id, 'exhausted')
        return render_template('expired.html', base_path='../'), 404

    return render_template(
        'shop_download.html',
        link_id=link_id,
        product_name=link['product_name'],
        file_size=link['file_size'],
        expire_time=link['expire_time'],
        download_count=link['download_count'],
        max_downloads=link['max_downloads'],
    )


# ==================== 网店 API ====================

@app.route('/api/shop/stats')
@login_required
def api_shop_stats():
    """网店统计"""
    return jsonify(db.get_shop_statistics())


@app.route('/api/shop/products', methods=['GET'])
@login_required
def api_shop_products():
    """获取商品列表"""
    return jsonify(db.get_all_shop_products())


@app.route('/api/shop/products/scan', methods=['POST'])
@login_required
def api_shop_scan():
    """扫描 store 目录，自动注册新 ZIP 文件为商品"""
    store_folder = config.STORE_FOLDER
    added = []
    skipped = []

    for root, dirs, files in os.walk(store_folder):
        for filename in files:
            if not filename.lower().endswith(('.zip', '.rar', '.7z', '.tar.gz', '.tar')):
                continue
            full_path = Path(root) / filename
            rel_path = str(full_path.relative_to(store_folder))
            existing = db.get_shop_product_by_path(rel_path)
            if existing:
                skipped.append(rel_path)
                continue
            file_size = full_path.stat().st_size
            name = full_path.stem
            db.create_shop_product(name=name, file_path=rel_path, file_size=file_size)
            added.append(rel_path)

    return jsonify({'added': added, 'skipped': skipped})


@app.route('/api/shop/products/<int:product_id>', methods=['DELETE'])
@login_required
def api_shop_delete_product(product_id: int):
    """删除商品"""
    db.delete_shop_product(product_id)
    return jsonify({'success': True})


@app.route('/api/shop/links', methods=['GET'])
@login_required
def api_shop_links():
    """获取链接列表"""
    page = request.args.get('page', 1, type=int)
    limit = 20
    offset = (page - 1) * limit
    links = db.get_all_shop_links(limit=limit, offset=offset)
    return jsonify(links)


@app.route('/api/shop/links', methods=['POST'])
@login_required
def api_shop_create_link():
    """创建下载链接"""
    data = request.get_json()
    product_id = data.get('product_id')
    expire_hours = int(data.get('expire_hours', 24))
    max_downloads = int(data.get('max_downloads', 1))
    note = data.get('note', '').strip() or None

    if not product_id:
        return jsonify({'error': '缺少商品ID'}), 400

    product = db.get_shop_product(product_id)
    if not product or product['status'] != 'active':
        return jsonify({'error': '商品不存在'}), 404

    link_id = uuid.uuid4().hex[:12]
    expire_time = (datetime.now() + timedelta(hours=expire_hours)).isoformat()
    db.create_shop_link(
        link_id=link_id,
        product_id=product_id,
        expire_time=expire_time,
        max_downloads=max_downloads,
        note=note,
    )
    download_url = f"d/{link_id}"
    return jsonify({'success': True, 'link_id': link_id, 'download_url': download_url,
                    'expire_time': expire_time})


@app.route('/api/shop/links/<link_id>', methods=['DELETE'])
@login_required
def api_shop_delete_link(link_id: str):
    """删除链接"""
    db.delete_shop_link(link_id)
    return jsonify({'success': True})


@app.route('/api/shop/logs', methods=['GET'])
@login_required
def api_shop_logs():
    """获取下载日志"""
    page = request.args.get('page', 1, type=int)
    limit = 20
    offset = (page - 1) * limit
    logs = db.get_shop_download_logs(limit=limit, offset=offset)
    return jsonify(logs)


@app.route('/api/shop/download/<link_id>')
def api_shop_download(link_id: str):
    """网店文件下载（公开）"""
    link = db.get_shop_link(link_id)
    if not link:
        return jsonify({'error': '链接无效或已过期'}), 404

    if link['status'] != 'active':
        return jsonify({'error': '链接无效或已过期'}), 404

    expire_time = datetime.fromisoformat(link['expire_time'])
    if datetime.now() > expire_time:
        db.update_shop_link_status(link_id, 'expired')
        return jsonify({'error': '链接已过期'}), 404

    if link['download_count'] >= link['max_downloads']:
        db.update_shop_link_status(link_id, 'exhausted')
        return jsonify({'error': '下载次数已用完'}), 404

    file_path = config.STORE_FOLDER / link['file_path']
    if not file_path.exists():
        return jsonify({'error': '文件不存在，请联系管理员'}), 404

    client_ip = get_client_ip()
    download_location = get_ip_location(client_ip)

    db.update_shop_link_download(link_id)
    db.add_shop_download_log(
        link_id=link_id,
        product_id=link['product_id'],
        product_name=link['product_name'],
        download_ip=client_ip,
        download_location=download_location,
    )

    return send_file(
        file_path,
        mimetype='application/octet-stream',
        as_attachment=True,
        download_name=file_path.name,
    )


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
║  📤 闪传上传: /u                                              ║
║  📥 闪传下载: /f/{{id}}                                        ║
║  📊 闪传日志: /logs                                           ║
╠══════════════════════════════════════════════════════════════╣
║  🛒 网店管理: /shop                                           ║
║  📦 文件目录: store/                                          ║
║  🔗 网店下载: /d/{{id}}                                        ║
╚══════════════════════════════════════════════════════════════╝
    """)
    app.run(host='0.0.0.0', port=5000, debug=True)
