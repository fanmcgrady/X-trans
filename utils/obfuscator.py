"""
JavaScript 代码混淆模块
"""
import re
import random
import string


class JSObfuscator:
    """JavaScript 代码混淆器"""
    
    def __init__(self):
        self.var_counter = 0
    
    def _generate_var_name(self) -> str:
        prefixes = ['_0x', '_$', '__']
        prefix = random.choice(prefixes)
        suffix = ''.join(random.choices('abcdef0123456789', k=4))
        self.var_counter += 1
        return f"{prefix}{suffix}{self.var_counter:x}"
    
    def _minify(self, code: str) -> str:
        code = re.sub(r'//.*?$', '', code, flags=re.MULTILINE)
        code = re.sub(r'/\*.*?\*/', '', code, flags=re.DOTALL)
        code = re.sub(r'\n\s*\n', '\n', code)
        code = re.sub(r'^\s+', '', code, flags=re.MULTILINE)
        lines = [line.strip() for line in code.split('\n') if line.strip()]
        return ''.join(lines)
    
    def _add_dead_code(self) -> str:
        v = self._generate_var_name()
        dead_codes = [
            f"var {v}=![];",
            f"var {v}=!![];",
            f"var {v}=null;",
        ]
        return random.choice(dead_codes)
    
    def _encode_strings(self, code: str) -> str:
        def encode_match(match):
            s = match.group(1)
            if len(s) < 2 or '\\u' in s or '\\x' in s:
                return match.group(0)
            encoded = ''.join(f"\\x{ord(c):02x}" if ord(c) < 128 and c.isalpha() else c for c in s)
            return f"'{encoded}'"
        code = re.sub(r"'([^']*)'", encode_match, code)
        return code
    
    def obfuscate(self, js_code: str, level: str = 'medium') -> str:
        code = self._minify(js_code)
        
        if level in ['medium', 'heavy']:
            code = self._encode_strings(code)
            dead = ''.join(self._add_dead_code() for _ in range(3))
            code = dead + code
        
        if level == 'heavy':
            more_dead = ''.join(self._add_dead_code() for _ in range(5))
            code = more_dead + code
        
        wrapper = self._generate_var_name()
        code = f"(function({wrapper}){{{code}}})();"
        
        return code
    
    def obfuscate_html(self, html_content: str, level: str = 'medium') -> str:
        def obfuscate_script(match):
            script_content = match.group(1)
            if script_content.strip():
                try:
                    obfuscated = self.obfuscate(script_content, level)
                    return f"<script>{obfuscated}</script>"
                except Exception:
                    return match.group(0)
            return match.group(0)
        
        result = re.sub(
            r'<script[^>]*>(.*?)</script>',
            obfuscate_script,
            html_content,
            flags=re.DOTALL | re.IGNORECASE
        )
        
        result = re.sub(r'<!--.*?-->', '', result, flags=re.DOTALL)
        
        return result


obfuscator = JSObfuscator()
