/**
 * X-Trans 前端加密模块
 * 使用 AES-128-GCM + HKDF 密钥派生
 */

const XCrypto = (function() {
    'use strict';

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

    // 从种子派生密钥和 IV（使用 HKDF）
    async function deriveKeyAndIV(seed) {
        // 导入种子作为 HKDF 输入
        const keyMaterial = await crypto.subtle.importKey(
            'raw', seed, 'HKDF', false, ['deriveBits']
        );
        
        // 派生 28 字节：16 字节密钥 + 12 字节 IV
        const derived = await crypto.subtle.deriveBits(
            {
                name: 'HKDF',
                hash: 'SHA-256',
                salt: new Uint8Array([88, 84, 82, 65, 78, 83]), // "XTRANS"
                info: new Uint8Array([49]) // "1"
            },
            keyMaterial,
            224 // 28 * 8 bits
        );
        
        const derivedBytes = new Uint8Array(derived);
        const keyBytes = derivedBytes.slice(0, 16);  // AES-128
        const iv = derivedBytes.slice(16, 28);       // 12 bytes IV
        
        // 导入 AES 密钥
        const key = await crypto.subtle.importKey(
            'raw', keyBytes, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt']
        );
        
        return { key, iv };
    }

    // 加密文件
    async function encryptFile(fileData, onProgress) {
        try {
            // 生成 15 字节随机种子 (= 20 字符 Base64URL)
            const seed = crypto.getRandomValues(new Uint8Array(15));
            
            if (onProgress) onProgress(10, '生成加密密钥...');

            // 派生密钥和 IV
            const { key, iv } = await deriveKeyAndIV(seed);

            // 加密
            const encryptedData = await crypto.subtle.encrypt(
                { name: 'AES-GCM', iv: iv },
                key,
                fileData
            );

            if (onProgress) onProgress(80, '加密完成...');

            // 编码种子 (20 字符)
            const keyString = base64UrlEncode(seed);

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

    return {
        encryptFile: encryptFile,
        deriveKeyAndIV: deriveKeyAndIV
    };
})();
