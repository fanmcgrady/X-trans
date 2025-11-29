/**
 * X-Trans 上传页面逻辑
 */

(function() {
    'use strict';

    // DOM 元素
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const fileInfo = document.getElementById('fileInfo');
    const fileName = document.getElementById('fileName');
    const fileSize = document.getElementById('fileSize');
    const removeFile = document.getElementById('removeFile');
    const uploadBtn = document.getElementById('uploadBtn');
    const progressSection = document.getElementById('progressSection');
    const progressFill = document.getElementById('progressFill');
    const progressStatus = document.getElementById('progressStatus');
    const progressPercent = document.getElementById('progressPercent');
    const resultSection = document.getElementById('resultSection');
    const downloadLink = document.getElementById('downloadLink');
    const copyBtn = document.getElementById('copyBtn');
    const newUploadBtn = document.getElementById('newUploadBtn');

    // 当前选择的文件
    let selectedFile = null;

    // 格式化文件大小
    function formatSize(bytes) {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    // 显示文件信息
    function showFileInfo(file) {
        selectedFile = file;
        fileName.textContent = file.name;
        fileSize.textContent = formatSize(file.size);
        fileInfo.style.display = 'block';
        dropZone.classList.add('has-file');
        uploadBtn.disabled = false;
    }

    // 清除文件
    function clearFile() {
        selectedFile = null;
        fileInput.value = '';
        fileInfo.style.display = 'none';
        dropZone.classList.remove('has-file');
        uploadBtn.disabled = true;
    }

    // 重置页面
    function resetPage() {
        clearFile();
        progressSection.style.display = 'none';
        resultSection.style.display = 'none';
        dropZone.style.display = 'block';
        uploadBtn.style.display = 'flex';
        progressFill.style.width = '0%';
    }

    // 更新进度
    function updateProgress(percent, status) {
        progressFill.style.width = percent + '%';
        progressPercent.textContent = percent + '%';
        if (status) {
            progressStatus.textContent = status;
        }
    }

    // 上传文件
    async function uploadFile() {
        if (!selectedFile) return;

        try {
            // 显示进度
            dropZone.style.display = 'none';
            fileInfo.style.display = 'none';
            uploadBtn.style.display = 'none';
            progressSection.style.display = 'block';

            updateProgress(5, '读取文件...');

            // 读取文件
            const fileData = await readFileAsArrayBuffer(selectedFile);
            updateProgress(15, '正在加密文件...');

            // 加密文件
            const { encryptedData, keyString } = await XCrypto.encryptFile(
                fileData,
                (percent, status) => {
                    updateProgress(15 + Math.floor(percent * 0.4), status);
                }
            );

            updateProgress(60, '上传加密数据...');

            // 创建 FormData
            const formData = new FormData();
            const encryptedBlob = new Blob([encryptedData], { type: 'application/octet-stream' });
            formData.append('file', encryptedBlob, 'encrypted.bin');
            formData.append('filename', selectedFile.name);

            // 上传
            const response = await uploadWithProgress(formData, (percent) => {
                updateProgress(60 + Math.floor(percent * 0.35), '上传中...');
            });

            if (!response.success) {
                throw new Error(response.error || '上传失败');
            }

            updateProgress(100, '上传完成！');

            // 构建完整下载链接（包含密钥）
            // 获取当前页面的基础路径（去掉最后的 /u）
            const basePath = window.location.href.replace(/\/u(\?.*)?$/, '/');
            const fullUrl = basePath + response.download_url + '#' + keyString;
            
            // 显示结果
            setTimeout(() => {
                progressSection.style.display = 'none';
                resultSection.style.display = 'block';
                downloadLink.value = fullUrl;
            }, 500);

        } catch (e) {
            console.error('Upload error:', e);
            alert('上传失败：' + e.message);
            resetPage();
        }
    }

    // 读取文件为 ArrayBuffer
    function readFileAsArrayBuffer(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = () => reject(new Error('读取文件失败'));
            reader.readAsArrayBuffer(file);
        });
    }

    // 带进度的上传
    function uploadWithProgress(formData, onProgress) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            
            xhr.upload.addEventListener('progress', (e) => {
                if (e.lengthComputable) {
                    const percent = Math.round((e.loaded / e.total) * 100);
                    onProgress(percent);
                }
            });

            xhr.addEventListener('load', () => {
                try {
                    const response = JSON.parse(xhr.responseText);
                    resolve(response);
                } catch (e) {
                    reject(new Error('服务器响应无效'));
                }
            });

            xhr.addEventListener('error', () => {
                reject(new Error('网络错误'));
            });

            xhr.open('POST', 'api/upload');
            xhr.send(formData);
        });
    }

    // 复制链接（带说明信息）
    async function copyLink() {
        const copyText = `链接有效期：12小时
下载次数：仅限1次，下载后自动失效
下载链接：${downloadLink.value}`;
        
        try {
            await navigator.clipboard.writeText(copyText);
            copyBtn.textContent = '✅ 已复制';
            setTimeout(() => {
                copyBtn.textContent = '📋 复制';
            }, 2000);
        } catch (e) {
            // 降级方案：创建临时文本区域
            const textarea = document.createElement('textarea');
            textarea.value = copyText;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
            copyBtn.textContent = '✅ 已复制';
            setTimeout(() => {
                copyBtn.textContent = '📋 复制';
            }, 2000);
        }
    }

    // 事件绑定

    // 点击上传区域
    dropZone.addEventListener('click', () => {
        if (!selectedFile) {
            fileInput.click();
        }
    });

    // 文件选择
    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            showFileInfo(e.target.files[0]);
        }
    });

    // 拖拽事件
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        
        if (e.dataTransfer.files.length > 0) {
            showFileInfo(e.dataTransfer.files[0]);
        }
    });

    // 移除文件
    removeFile.addEventListener('click', (e) => {
        e.stopPropagation();
        clearFile();
    });

    // 上传按钮
    uploadBtn.addEventListener('click', uploadFile);

    // 复制按钮
    copyBtn.addEventListener('click', copyLink);

    // 新上传按钮
    newUploadBtn.addEventListener('click', resetPage);

})();

