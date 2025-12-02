"""
文件存储管理模块（使用SQLite）
"""
import os
import uuid
import shutil
import urllib.request
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any

import config
from utils.database import db


def get_ip_location(ip: str) -> str:
    """查询IP归属地"""
    if not ip or ip in ('127.0.0.1', 'localhost', '::1'):
        return '本地'
    
    try:
        # 使用免费的IP查询API
        url = f'http://ip-api.com/json/{ip}?lang=zh-CN&fields=status,country,regionName,city'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=3) as response:
            data = json.loads(response.read().decode('utf-8'))
            if data.get('status') == 'success':
                parts = [data.get('country', ''), data.get('regionName', ''), data.get('city', '')]
                return ' '.join(filter(None, parts)) or '未知'
    except Exception:
        pass
    
    return '未知'


class FileStorage:
    """文件存储管理器"""
    
    def __init__(self):
        self.upload_folder = config.UPLOAD_FOLDER
    
    def generate_link_id(self) -> str:
        """生成唯一链接ID（12字符）"""
        return uuid.uuid4().hex[:12]
    
    def save_file(self, file_data: bytes, original_filename: str, 
                  upload_ip: str = None) -> Dict[str, str]:
        """
        保存上传的文件
        
        返回:
            {
                'link_id': 链接ID,
                'filename': 原始文件名,
                'size': 文件大小,
                'upload_time': 上传时间,
                'expire_time': 过期时间
            }
        """
        link_id = self.generate_link_id()
        
        # 创建文件专属目录
        file_dir = self.upload_folder / link_id
        file_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存加密后的文件
        encrypted_path = file_dir / "encrypted.bin"
        with open(encrypted_path, 'wb') as f:
            f.write(file_data)
        
        # 记录到数据库
        now = datetime.now()
        expire_time = now + timedelta(hours=config.LINK_EXPIRE_HOURS)
        
        # 查询IP归属地
        upload_location = get_ip_location(upload_ip) if upload_ip else None
        
        result = db.create_file(
            link_id=link_id,
            filename=original_filename,
            size=len(file_data),
            upload_time=now.isoformat(),
            expire_time=expire_time.isoformat(),
            upload_ip=upload_ip,
            upload_location=upload_location,
            max_downloads=config.MAX_DOWNLOADS
        )
        
        return result
    
    def get_file_info(self, link_id: str) -> Optional[Dict[str, Any]]:
        """获取文件信息"""
        info = db.get_file(link_id)
        
        if not info:
            return None
        
        # 检查状态
        if info['status'] != 'active':
            return None
        
        # 检查是否过期
        expire_time = datetime.fromisoformat(info['expire_time'])
        if datetime.now() > expire_time:
            db.update_file_status(link_id, 'expired')
            self._delete_file_data(link_id)
            return None
        
        # 检查下载次数
        if info['download_count'] >= info['max_downloads']:
            db.update_file_status(link_id, 'downloaded')
            self._delete_file_data(link_id)
            return None
        
        return info
    
    def get_file_data(self, link_id: str) -> Optional[bytes]:
        """获取文件数据"""
        file_path = self.upload_folder / link_id / "encrypted.bin"
        if not file_path.exists():
            return None
        
        with open(file_path, 'rb') as f:
            return f.read()
    
    def increment_download(self, link_id: str, download_ip: str = None) -> bool:
        """
        增加下载计数并记录
        
        返回: 是否应该删除文件
        """
        # 查询下载IP归属地
        download_location = get_ip_location(download_ip) if download_ip else None
        
        # 更新文件下载信息
        should_delete = db.update_file_download(
            link_id=link_id,
            download_ip=download_ip,
            download_location=download_location
        )
        
        return should_delete
    
    def _delete_file_data(self, link_id: str):
        """删除文件数据（保留数据库记录）"""
        file_dir = self.upload_folder / link_id
        if file_dir.exists():
            shutil.rmtree(file_dir)
    
    def delete_file(self, link_id: str):
        """删除文件及更新状态"""
        self._delete_file_data(link_id)
        db.update_file_status(link_id, 'deleted')
    
    def cleanup_expired(self) -> int:
        """清理过期文件，返回清理数量"""
        # 标记过期文件
        count = db.mark_expired_files()
        
        # 删除过期文件的实际数据
        expired_files = db.get_files_by_status('expired')
        for f in expired_files:
            file_dir = self.upload_folder / f['link_id']
            if file_dir.exists():
                shutil.rmtree(file_dir)
        
        return count


# 全局存储实例
storage = FileStorage()
