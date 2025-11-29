"""
SQLite 数据库管理模块
"""
import sqlite3
import hashlib
from datetime import datetime
from typing import Optional, Dict, Any, List
from contextlib import contextmanager

import config


class Database:
    """SQLite 数据库管理器"""
    
    # 默认管理密码
    DEFAULT_PASSWORD = 'L@vecici6803'
    
    def __init__(self):
        self.db_path = config.DATABASE_PATH
        self._init_db()
    
    @contextmanager
    def get_connection(self):
        """获取数据库连接的上下文管理器"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def _hash_password(self, password: str) -> str:
        """密码哈希"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def _init_db(self):
        """初始化数据库表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 文件记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    link_id TEXT UNIQUE NOT NULL,
                    filename TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    upload_time TEXT NOT NULL,
                    expire_time TEXT NOT NULL,
                    upload_ip TEXT,
                    upload_location TEXT,
                    download_count INTEGER DEFAULT 0,
                    max_downloads INTEGER DEFAULT 1,
                    download_time TEXT,
                    download_ip TEXT,
                    download_location TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 系统设置表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            ''')
            
            # 创建索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_files_link_id ON files(link_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_files_status ON files(status)')
            
            # 初始化默认密码
            cursor.execute('SELECT value FROM settings WHERE key = ?', ('admin_password',))
            if not cursor.fetchone():
                hashed = self._hash_password(self.DEFAULT_PASSWORD)
                cursor.execute(
                    'INSERT INTO settings (key, value) VALUES (?, ?)',
                    ('admin_password', hashed)
                )
    
    # ==================== 认证相关 ====================
    
    def verify_password(self, password: str) -> bool:
        """验证管理密码"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT value FROM settings WHERE key = ?', ('admin_password',))
            row = cursor.fetchone()
            if row:
                return row['value'] == self._hash_password(password)
            return False
    
    # ==================== 文件操作 ====================
    
    def create_file(self, link_id: str, filename: str, size: int, 
                    upload_time: str, expire_time: str, 
                    upload_ip: str = None, upload_location: str = None,
                    max_downloads: int = 1) -> Dict[str, Any]:
        """创建文件记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO files (link_id, filename, size, upload_time, expire_time, 
                                   upload_ip, upload_location, max_downloads)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (link_id, filename, size, upload_time, expire_time, 
                  upload_ip, upload_location, max_downloads))
            
            return {
                'link_id': link_id,
                'filename': filename,
                'size': size,
                'upload_time': upload_time,
                'expire_time': expire_time
            }
    
    def get_file(self, link_id: str) -> Optional[Dict[str, Any]]:
        """获取文件记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM files WHERE link_id = ?', (link_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            return None
    
    def update_file_status(self, link_id: str, status: str):
        """更新文件状态"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE files SET status = ? WHERE link_id = ?
            ''', (status, link_id))
    
    def update_file_download(self, link_id: str, download_ip: str = None, 
                             download_location: str = None):
        """更新文件下载信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE files SET 
                    download_count = download_count + 1,
                    download_time = ?,
                    download_ip = ?,
                    download_location = ?
                WHERE link_id = ?
            ''', (datetime.now().isoformat(), download_ip, download_location, link_id))
            
            # 获取更新后的下载计数
            cursor.execute('SELECT download_count, max_downloads FROM files WHERE link_id = ?', (link_id,))
            row = cursor.fetchone()
            if row and row['download_count'] >= row['max_downloads']:
                cursor.execute("UPDATE files SET status = 'downloaded' WHERE link_id = ?", (link_id,))
                return True
            return False
    
    def delete_file(self, link_id: str):
        """删除文件记录（软删除，标记为deleted）"""
        self.update_file_status(link_id, 'deleted')
    
    # ==================== 统计查询 ====================
    
    def get_all_files(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        """获取所有文件记录（分页）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM files 
                ORDER BY created_at DESC 
                LIMIT ? OFFSET ?
            ''', (limit, offset))
            return [dict(row) for row in cursor.fetchall()]
    
    def get_files_by_status(self, status: str) -> List[Dict[str, Any]]:
        """按状态获取文件列表"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM files WHERE status = ? 
                ORDER BY created_at DESC
            ''', (status,))
            return [dict(row) for row in cursor.fetchall()]
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 总上传数
            cursor.execute('SELECT COUNT(*) as count FROM files')
            total_uploads = cursor.fetchone()['count']
            
            # 活跃链接数
            cursor.execute("SELECT COUNT(*) as count FROM files WHERE status = 'active'")
            active_count = cursor.fetchone()['count']
            
            # 已下载数
            cursor.execute("SELECT COUNT(*) as count FROM files WHERE status = 'downloaded'")
            downloaded_count = cursor.fetchone()['count']
            
            # 已过期数
            cursor.execute("SELECT COUNT(*) as count FROM files WHERE status = 'expired'")
            expired_count = cursor.fetchone()['count']
            
            return {
                'total_uploads': total_uploads,
                'active_count': active_count,
                'downloaded_count': downloaded_count,
                'expired_count': expired_count
            }
    
    def mark_expired_files(self) -> int:
        """标记过期文件，返回标记数量"""
        now = datetime.now().isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE files SET status = 'expired' 
                WHERE status = 'active' AND expire_time < ?
            ''', (now,))
            return cursor.rowcount


# 全局数据库实例
db = Database()
