/**
 * X-Trans 前端加密模块
 * 使用 Web Crypto API 实现 AES-256-GCM 加密
 */

const XCrypto = (function() {
    'use strict';

    // 生成随机密钥
    async function generateKey() {
        return await crypto.subtle.generateKey(
            {
                name: 'AES-GCM',
                length: 256
            },
            true,  // 可导出
            ['encrypt', 'decrypt']
        );
    }

    // 生成随机 IV
    function generateIV() {
        return crypto.getRandomValues(new Uint8Array(12));
    }

    // 导出密钥为 Base64 URL 安全格式
    async function exportKey(key) {
        const exported = await crypto.subtle.exportKey('raw', key);
        return base64UrlEncode(new Uint8Array(exported));
    }

    // Base64 URL 编码
    function base64UrlEncode(uint8Array) {
        let binary = '';
        for (let i = 0; i < uint8Array.length; i++) {
            binary += String.fromCharCode(uint8Array[i]);
        }
        return btoa(binary)
            .replace(/\+/g, '-')
            .replace(/\//g, '_')
            .replace(/=+$/, '');
    }

    // 加密文件
    async function encryptFile(fileData, onProgress) {
        try {
            // 生成密钥和 IV
            const key = await generateKey();
            const iv = generateIV();

            if (onProgress) onProgress(10, '生成加密密钥...');

            // 加密
            const encryptedData = await crypto.subtle.encrypt(
                {
                    name: 'AES-GCM',
                    iv: iv
                },
                key,
                fileData
            );

            if (onProgress) onProgress(80, '加密完成...');

            // 导出密钥
            const exportedKey = await exportKey(key);
            const exportedIV = base64UrlEncode(iv);

            // 构建密钥字符串（用于 URL fragment）
            const keyData = {
                k: exportedKey,
                iv: exportedIV
            };
            const keyString = btoa(JSON.stringify(keyData));

            if (onProgress) onProgress(100, '准备上传...');

            return {
                encryptedData: new Uint8Array(encryptedData),
                keyString: keyString
            };
        } catch (e) {
            console.error('Encryption error:', e);
            throw new Error('加密失败：' + e.message);
        }
    }

    // 解密文件（用于测试）
    async function decryptFile(encryptedData, keyString) {
        try {
            // 解析密钥数据
            const keyData = JSON.parse(atob(keyString));
            
            // 导入密钥
            const key = await crypto.subtle.importKey(
                'raw',
                base64UrlDecode(keyData.k),
                { name: 'AES-GCM' },
                false,
                ['decrypt']
            );
            
            // 解析 IV
            const iv = base64UrlDecode(keyData.iv);
            
            // 解密
            const decrypted = await crypto.subtle.decrypt(
                { name: 'AES-GCM', iv: iv },
                key,
                encryptedData
            );
            
            return new Uint8Array(decrypted);
        } catch (e) {
            console.error('Decryption error:', e);
            throw new Error('解密失败');
        }
    }

    // Base64 URL 解码
    function base64UrlDecode(str) {
        str = str.replace(/-/g, '+').replace(/_/g, '/');
        while (str.length % 4) str += '=';
        return Uint8Array.from(atob(str), c => c.charCodeAt(0));
    }

    // 公开 API
    return {
        encryptFile: encryptFile,
        decryptFile: decryptFile,
        generateKey: generateKey
    };
})();

