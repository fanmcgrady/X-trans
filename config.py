"""
X-Trans 配置文件
"""
import os
from pathlib import Path

# 基础路径
BASE_DIR = Path(__file__).parent.absolute()

# 上传配置
UPLOAD_FOLDER = BASE_DIR / "uploads"
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB
ALLOWED_EXTENSIONS = {'zip', 'rar', '7z', 'tar.gz', 'tar'}

# 链接配置
LINK_EXPIRE_HOURS = 12  # 链接有效期（小时）
MAX_DOWNLOADS = 1  # 最大下载次数（下载后失效）

# 安全配置
SECRET_KEY = os.environ.get('SECRET_KEY', os.urandom(32).hex())

# 清理配置
CLEANUP_INTERVAL_MINUTES = 30  # 清理过期文件的间隔

# 数据库配置
DATABASE_PATH = BASE_DIR / "xtrans.db"

# 网店文件目录（管理员预置 ZIP 文件）
STORE_FOLDER = BASE_DIR / "store"

# 确保目录存在
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
STORE_FOLDER.mkdir(parents=True, exist_ok=True)

