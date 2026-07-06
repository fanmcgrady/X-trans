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
            
            # 文件记录表（闪传功能）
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
            
            # 网店商品表（预置ZIP文件）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS shop_products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    file_path TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    status TEXT DEFAULT 'active',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 网店下载链接表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS shop_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    link_id TEXT UNIQUE NOT NULL,
                    product_id INTEGER NOT NULL,
                    note TEXT,
                    expire_time TEXT NOT NULL,
                    max_downloads INTEGER NOT NULL DEFAULT 1,
                    download_count INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'active',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (product_id) REFERENCES shop_products(id)
                )
            ''')
            
            # 网店下载日志表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS shop_download_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    link_id TEXT NOT NULL,
                    product_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    download_time TEXT NOT NULL,
                    download_ip TEXT,
                    download_location TEXT
                )
            ''')
            
            # 创建索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_files_link_id ON files(link_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_files_status ON files(status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_links_link_id ON shop_links(link_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_links_product_id ON shop_links(product_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_logs_link_id ON shop_download_logs(link_id)')
            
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

    # ==================== 网店商品操作 ====================

    def create_shop_product(self, name: str, file_path: str, file_size: int,
                            description: str = None) -> Dict[str, Any]:
        """创建商品记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO shop_products (name, description, file_path, file_size)
                VALUES (?, ?, ?, ?)
            ''', (name, description, file_path, file_size))
            product_id = cursor.lastrowid
            return {'id': product_id, 'name': name, 'file_path': file_path, 'file_size': file_size}

    def get_shop_product(self, product_id: int) -> Optional[Dict[str, Any]]:
        """获取商品记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM shop_products WHERE id = ?', (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_shop_products(self) -> List[Dict[str, Any]]:
        """获取所有商品"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT p.*, COUNT(l.id) as link_count
                FROM shop_products p
                LEFT JOIN shop_links l ON l.product_id = p.id
                WHERE p.status = 'active'
                GROUP BY p.id
                ORDER BY p.created_at DESC
            ''')
            return [dict(row) for row in cursor.fetchall()]

    def delete_shop_product(self, product_id: int):
        """删除商品（软删除）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE shop_products SET status = 'deleted' WHERE id = ?", (product_id,))

    def get_shop_product_by_path(self, file_path: str) -> Optional[Dict[str, Any]]:
        """按文件路径查找商品"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM shop_products WHERE file_path = ? AND status = 'active'", (file_path,))
            row = cursor.fetchone()
            return dict(row) if row else None

    # ==================== 网店链接操作 ====================

    def create_shop_link(self, link_id: str, product_id: int, expire_time: str,
                         max_downloads: int, note: str = None) -> Dict[str, Any]:
        """创建下载链接"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO shop_links (link_id, product_id, note, expire_time, max_downloads)
                VALUES (?, ?, ?, ?, ?)
            ''', (link_id, product_id, note, expire_time, max_downloads))
            return {'link_id': link_id, 'product_id': product_id, 'expire_time': expire_time}

    def get_shop_link(self, link_id: str) -> Optional[Dict[str, Any]]:
        """获取链接记录"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT l.*, p.name as product_name, p.file_path, p.file_size
                FROM shop_links l
                JOIN shop_products p ON p.id = l.product_id
                WHERE l.link_id = ?
            ''', (link_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_shop_links(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """获取所有链接（分页）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT l.*, p.name as product_name
                FROM shop_links l
                JOIN shop_products p ON p.id = l.product_id
                ORDER BY l.created_at DESC
                LIMIT ? OFFSET ?
            ''', (limit, offset))
            return [dict(row) for row in cursor.fetchall()]

    def update_shop_link_download(self, link_id: str) -> bool:
        """更新链接下载计数，返回是否已达上限"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE shop_links SET download_count = download_count + 1
                WHERE link_id = ?
            ''', (link_id,))
            cursor.execute('SELECT download_count, max_downloads FROM shop_links WHERE link_id = ?', (link_id,))
            row = cursor.fetchone()
            if row and row['download_count'] >= row['max_downloads']:
                cursor.execute("UPDATE shop_links SET status = 'exhausted' WHERE link_id = ?", (link_id,))
                return True
            return False

    def update_shop_link_status(self, link_id: str, status: str):
        """更新链接状态"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE shop_links SET status = ? WHERE link_id = ?', (status, link_id))

    def delete_shop_link(self, link_id: str):
        """删除链接"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE shop_links SET status = 'deleted' WHERE link_id = ?", (link_id,))

    def mark_expired_shop_links(self) -> int:
        """标记过期链接"""
        now = datetime.now().isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE shop_links SET status = 'expired'
                WHERE status = 'active' AND expire_time < ?
            ''', (now,))
            return cursor.rowcount

    # ==================== 网店下载日志 ====================

    def add_shop_download_log(self, link_id: str, product_id: int, product_name: str,
                               download_ip: str = None, download_location: str = None):
        """添加下载日志"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO shop_download_logs
                    (link_id, product_id, product_name, download_time, download_ip, download_location)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (link_id, product_id, product_name, datetime.now().isoformat(),
                  download_ip, download_location))

    def get_shop_download_logs(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """获取下载日志（分页）"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM shop_download_logs
                ORDER BY download_time DESC
                LIMIT ? OFFSET ?
            ''', (limit, offset))
            return [dict(row) for row in cursor.fetchall()]

    def get_shop_statistics(self) -> Dict[str, Any]:
        """获取网店统计"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as c FROM shop_products WHERE status = 'active'")
            product_count = cursor.fetchone()['c']
            cursor.execute("SELECT COUNT(*) as c FROM shop_links WHERE status = 'active'")
            active_links = cursor.fetchone()['c']
            cursor.execute("SELECT COUNT(*) as c FROM shop_links WHERE status IN ('exhausted','expired','deleted')")
            inactive_links = cursor.fetchone()['c']
            cursor.execute("SELECT COUNT(*) as c FROM shop_download_logs")
            total_downloads = cursor.fetchone()['c']
            return {
                'product_count': product_count,
                'active_links': active_links,
                'inactive_links': inactive_links,
                'total_downloads': total_downloads,
            }


# 全局数据库实例
db = Database()
