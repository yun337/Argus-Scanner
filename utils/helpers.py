"""
工具函数模块
"""

import os
import hashlib
from pathlib import Path
from typing import List, Dict, Optional

# 支持的文件扩展名映射
LANGUAGE_EXTENSIONS = {
    'python': ['.py', '.pyw', '.pyx', '.pxd', '.pyi', '.pyd'],
    'java': ['.java', '.class', '.jar', '.jav'],
    'go': ['.go'],
    'c': ['.c', '.h', '.i', '.s', '.S'],
    'cpp': ['.cpp', '.cc', '.cxx', '.hpp', '.hh', '.hxx', '.c++', '.h++', '.tpp', '.ipp'],
    'javascript': ['.js', '.jsx'],
    'typescript': ['.ts', '.tsx'],
    'html': ['.html', '.htm'],
    'css': ['.css'],
    'json': ['.json'],
    'yaml': ['.yaml', '.yml'],
    'xml': ['.xml'],
    'markdown': ['.md', '.markdown']
}

# 反向映射：扩展名 -> 语言
EXTENSION_TO_LANGUAGE = {}
for lang, exts in LANGUAGE_EXTENSIONS.items():
    for ext in exts:
        EXTENSION_TO_LANGUAGE[ext] = lang

# 语言内容特征
LANGUAGE_FEATURES = {
    'python': ['import ', 'def ', 'class ', 'self.', 'pass', 'print(', 'lambda'],
    'java': ['public class ', 'public static void main', 'import java.', 'extends ', 'implements ', '@Override'],
    'go': ['package main', 'import (', 'func ', 'var ', 'type ', 'struct ', 'interface '],
    'c': ['#include <stdio.h>', '#include <stdlib.h>', 'int main(', 'void ', 'printf('],
    'cpp': ['#include <iostream>', 'using namespace std;', 'cout <<', 'endl;', 'class ', 'public:']
}

def detect_language(file_path: str) -> Optional[str]:
    """根据文件扩展名和内容检测编程语言"""
    # 首先尝试基于扩展名检测
    ext = Path(file_path).suffix.lower()
    lang_by_ext = EXTENSION_TO_LANGUAGE.get(ext)
    
    # 如果扩展名匹配且不是通用扩展名，则直接返回
    if lang_by_ext and lang_by_ext not in ['json', 'yaml', 'xml', 'markdown', 'html', 'css']:
        return lang_by_ext
    
    # 如果是通用扩展名或无扩展名，则尝试基于内容检测
    try:
        # 检查是否为二进制文件
        if is_binary_file(file_path):
            return None
            
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            # 读取前几行内容用于检测
            content = ''
            for i, line in enumerate(f):
                content += line
                if i >= 20:  # 最多读取20行
                    break
                    
            # 检查内容特征
            scores = {}
            for lang, features in LANGUAGE_FEATURES.items():
                score = 0
                for feature in features:
                    if feature in content:
                        score += 1
                scores[lang] = score
                
            # 返回得分最高的语言
            if scores:
                best_lang = max(scores, key=scores.get)
                if scores[best_lang] > 0:  # 至少有一个特征匹配
                    return best_lang
                    
    except Exception as e:
        pass  # 内容检测失败时，回退到扩展名检测
    
    return lang_by_ext

def get_files_by_language(directory: str, language: str = 'auto') -> List[str]:
    """获取指定语言的所有源代码文件和依赖文件"""
    files = []
    directory = Path(directory)
    
    # 定义依赖文件
    dependency_files = {
        # Python
        'requirements.txt', 'Pipfile', 'pyproject.toml', 'setup.py', 'setup.cfg',
        # Java
        'pom.xml', 'build.gradle', 'build.gradle.kts', 'gradle.properties',
        # Go
        'go.mod', 'go.sum', 'Gopkg.toml', 'Gopkg.lock',
        # JavaScript/TypeScript
        'package.json', 'package-lock.json', 'yarn.lock', 'tsconfig.json', 'npm-shrinkwrap.json',
        # C/C++
        'Makefile', 'CMakeLists.txt', 'configure.ac', 'configure.in', 'autogen.sh',
        # 通用配置文件
        'config.yaml', 'config.yml', 'settings.json', 'environment.yml',
        # 安全相关文件
        'SECURITY.md', 'CONTRIBUTING.md', 'README.md'
    }
    
    if language == 'auto':
        # 获取所有支持的扩展名
        extensions = set()
        for exts in LANGUAGE_EXTENSIONS.values():
            extensions.update(exts)
    else:
        extensions = set(LANGUAGE_EXTENSIONS.get(language, []))
    
    # 处理单个文件情况
    if directory.is_file():
        # 如果是依赖文件，直接返回
        if directory.name in dependency_files or (directory.name.startswith('requirements') and directory.suffix == '.txt'):
             return [str(directory)]
             
        if directory.suffix.lower() in extensions:
            return [str(directory)]
        return []
    
    for root, dirs, filenames in os.walk(directory):
        # 跳过隐藏目录和常见的非源码目录
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in 
                   ['node_modules', 'venv', 'env', '__pycache__', 'build', 'dist', 'target']]
        
        for filename in filenames:
            # 检查依赖文件
            if filename in dependency_files or (filename.startswith('requirements') and filename.endswith('.txt')):
                files.append(os.path.join(root, filename))
                continue
                
            ext = Path(filename).suffix.lower()
            if ext in extensions:
                files.append(os.path.join(root, filename))
    
    return files

def calculate_file_hash(file_path: str) -> str:
    """计算文件的SHA256哈希值"""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def read_file_content(file_path: str, encoding: str = 'utf-8') -> str:
    """读取文件内容"""
    try:
        with open(file_path, 'r', encoding=encoding) as f:
            return f.read()
    except UnicodeDecodeError:
        # 尝试其他编码
        for enc in ['latin-1', 'gbk', 'gb2312']:
            try:
                with open(file_path, 'r', encoding=enc) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        return ""

def get_line_content(file_path: str, line_number: int, context_lines: int = 3) -> Dict:
    """获取指定行及其上下文"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except:
        return {'line': '', 'context': []}
    
    if line_number < 1 or line_number > len(lines):
        return {'line': '', 'context': []}
    
    start = max(0, line_number - context_lines - 1)
    end = min(len(lines), line_number + context_lines)
    
    context = []
    for i in range(start, end):
        context.append({
            'line_number': i + 1,
            'content': lines[i].rstrip(),
            'is_target': i + 1 == line_number
        })
    
    return {
        'line': lines[line_number - 1].rstrip(),
        'context': context
    }

def normalize_path(path: str) -> str:
    """规范化路径"""
    return str(Path(path).resolve())

def is_binary_file(file_path: str) -> bool:
    """检查是否为二进制文件"""
    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(8192)
            if b'\x00' in chunk:
                return True
            # 检查非文本字符的比例
            text_chars = bytearray({7,8,9,10,12,13,27} | set(range(0x20, 0x100)) - {0x7f})
            non_text = sum(1 for byte in chunk if byte not in text_chars)
            return non_text / len(chunk) > 0.30 if chunk else False
    except:
        return True
