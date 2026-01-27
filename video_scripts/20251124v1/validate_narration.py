#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
解说内容字数验证和自动改写脚本
用于检查指定数据目录下所有章节的narration.txt文件中分镜1的第一个和第二个图片特写的解说内容字数
确保字数控制在30-32字，并检查总解说内容字数在1100-1300字之间，自动调用模型API改写不符合要求的内容

使用方法:
python video_scripts/20251124v1/validate_narration.py data/xxx
python video_scripts/20251124v1/validate_narration.py data/xxx --auto-fix
"""

import os
import sys
import re
import json
from pathlib import Path

# 添加项目根目录到Python路径
# 当前文件路径: video_scripts/20251124v1/validate_narration.py
# 项目根目录: video_scripts/20251124v1/validate_narration.py -> ../../
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(current_dir))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 尝试导入 Ark，如果失败则设为 None（只在需要 LLM 功能时才会报错）
try:
    from volcenginesdkarkruntime import Ark
except ImportError:
    Ark = None
    print("警告: 未安装 volcenginesdkarkruntime 模块，LLM 自动修复功能将不可用")

# 导入配置
try:
    from config.config import ARK_CONFIG
except ImportError:
    ARK_CONFIG = None
    print("警告: 无法导入配置文件，LLM 自动修复功能将不可用")

def extract_narration_content(line):
    """
    从解说行中提取解说内容 (兼容JSON和XML)
    
    Args:
        line (str): 包含解说标签的行或JSON字符串
        
    Returns:
        str: 提取的解说内容，如果没有找到则返回空字符串
    """
    # 尝试作为JSON解析
    try:
        # 如果line是完整的JSON对象字符串
        data = json.loads(line)
        if isinstance(data, dict):
            if 'narration' in data:
                return data['narration'].strip()
            # 或者是closeup对象
            if 'narration' in data.get('closeups', [{}])[0]:
                 return data['closeups'][0]['narration'].strip()
    except json.JSONDecodeError:
        pass

    # XML回退
    match = re.search(r'<解说内容>(.*?)</解说内容>', line)
    if match:
        return match.group(1).strip()
    return ""

def count_chinese_characters(text):
    """
    计算文本中的中文字符数量
    
    Args:
        text (str): 要计算的文本
        
    Returns:
        int: 中文字符数量
    """
    # 匹配中文字符（包括中文标点符号）
    chinese_chars = re.findall(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]', text)
    return len(chinese_chars)

def clean_llm_output(text):
    """
    清理LLM输出，移除<think>标签和可能的Markdown代码块
    """
    # 移除 <think>...</think>
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
    
    # 移除 ```xml ... ``` 或 ``` ... ```
    text = re.sub(r'```\w*\n', '', text)
    text = re.sub(r'```', '', text)
    
    return text.strip()

def rewrite_narration_with_llm(client, original_text, max_retries=5):
    """
    使用LLM改写解说内容，将字数精准控制在30-32字，支持重试直到满足标准
    如果所有重试都无法达到30-32字要求，选择字数最少的那次结果保存
    
    Args:
        client: Ark客户端实例
        original_text (str): 原始解说内容
        max_retries (int): 最大重试次数，默认5次
        
    Returns:
        str: 改写后的解说内容，如果所有重试都失败则返回字数最少的结果
    """
    original_char_count = count_chinese_characters(original_text)
    print(f"  原文字数: {original_char_count}字")
    
    # 记录所有尝试的结果
    attempts_results = []
    
    for attempt in range(max_retries):
        # 根据重试次数调整提示词的严格程度
        if attempt == 0:
            emphasis = "字数必须精准控制在30-32字"
        elif attempt == 1:
            emphasis = "字数必须严格控制在30-32字，不能多一字也不能少一字"
        elif attempt == 2:
            emphasis = "字数必须恰好在30-32字之间，这是硬性要求"
        else:
            emphasis = f"字数必须在30-32字之间，当前是第{attempt+1}次尝试，请务必满足字数要求"
            
        prompt = f"""请将以下解说内容改写，要求：
1. {emphasis}（中文字符）
2. 保持原文的核心意思和情感色彩
3. 删除冗余词汇，保留关键情节
4. 语言要流畅自然，适合旁白解说
5. 只返回改写后的内容，不要任何解释

原文：{original_text}

改写后："""
        
        try:
            resp = client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[
                    {
                        "content": prompt,
                        "role": "user"
                    }
                ],
            )
            
            rewritten_text = resp.choices[0].message.content.strip()
            rewritten_text = clean_llm_output(rewritten_text)
            
            # 验证改写后的字数
            char_count = count_chinese_characters(rewritten_text)
            print(f"  第{attempt+1}次尝试: {char_count}字 - {rewritten_text}")
            
            # 记录这次尝试的结果
            attempts_results.append({
                'text': rewritten_text,
                'char_count': char_count,
                'attempt': attempt + 1
            })
            
            if 30 <= char_count <= 32:
                print(f"  改写成功: 满足30-32字要求")
                return rewritten_text
            else:
                print(f"  字数不符合要求({char_count}字)，继续重试...")
                
        except Exception as e:
            print(f"  第{attempt+1}次改写失败: {e}")
            
    # 如果所有重试都失败，选择最接近30-32字范围的结果
    if attempts_results:
        # 选择最接近30-32字范围的结果
        def distance_to_target(char_count):
            if char_count < 30:
                return 30 - char_count
            elif char_count > 32:
                return char_count - 32
            else:
                return 0  # 在范围内，距离为0
        
        best_result = min(attempts_results, key=lambda x: distance_to_target(x['char_count']))
        print(f"  所有{max_retries}次重试都未达到30-32字要求")
        print(f"  选择最接近30-32字的第{best_result['attempt']}次结果: {best_result['char_count']}字")
        print(f"  最终选择: {best_result['text']}")
        return best_result['text']
    else:
        print(f"  所有{max_retries}次重试都失败，保持原文")
        return original_text

def extract_all_narration_content(content):
    """
    提取narration.txt文件中所有的解说内容 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        list: 所有解说内容的列表
    """
    # 尝试解析JSON
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_content = json_match.group(1)
        else:
            json_content = content
            
        data = json.loads(json_content)
        narration_contents = []
        
        if isinstance(data, dict):
            scenes = data.get('scenes', [])
            for scene in scenes:
                closeups = scene.get('closeups', [])
                for closeup in closeups:
                    narration = closeup.get('narration', '').strip()
                    if narration:
                        narration_contents.append(narration)
        
        if narration_contents:
            return narration_contents
            
    except json.JSONDecodeError:
        pass

    # XML回退
    # 查找所有解说内容
    narration_pattern = r'<解说内容>(.*?)</解说内容>'
    narration_matches = re.findall(narration_pattern, content, re.DOTALL)
    
    # 清理并返回解说内容
    return [match.strip() for match in narration_matches if match.strip()]

def rewrite_entire_narration_with_llm(client, all_narrations, max_retries=3):
    """
    使用LLM重写整个narration文件的解说内容，将总字数控制在1100-1300字之间
    
    Args:
        client: Ark客户端实例
        all_narrations (list): 所有解说内容的列表
        max_retries (int): 最大重试次数，默认3次
        
    Returns:
        list: 重写后的解说内容列表，如果失败则返回原列表
    """
    total_chars = sum(count_chinese_characters(narration) for narration in all_narrations)
    print(f"  原总字数: {total_chars}字")
    
    # 将所有解说内容合并为一个文本进行重写
    combined_text = "\n\n".join([f"解说{i+1}: {narration}" for i, narration in enumerate(all_narrations)])
    
    for attempt in range(max_retries):
        if attempt == 0:
            emphasis = "总字数必须控制在1100-1300字之间"
        elif attempt == 1:
            emphasis = "总字数必须严格控制在1100-1300字之间，这是硬性要求"
        else:
            emphasis = f"总字数必须在1100-1300字之间，当前是第{attempt+1}次尝试，请务必满足字数要求"
            
        prompt = f"""请重写以下解说内容，要求：
1. {emphasis}（中文字符）
2. 保持原文的核心意思和情感色彩
3. 删除冗余词汇，保留关键情节
4. 语言要流畅自然，适合旁白解说
5. 保持解说的数量和顺序不变
6. 每个解说用"解说X: "开头，解说之间用两个换行符分隔
7. 只返回重写后的内容，不要任何解释

原文：
{combined_text}

重写后："""
        
        try:
            resp = client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[
                    {
                        "content": prompt,
                        "role": "user"
                    }
                ],
            )
            
            rewritten_text = resp.choices[0].message.content.strip()
            rewritten_text = clean_llm_output(rewritten_text)
            
            # 解析重写后的内容
            rewritten_narrations = []
            lines = rewritten_text.split('\n\n')
            for line in lines:
                if line.strip() and '解说' in line and ':' in line:
                    # 提取解说内容（去掉"解说X: "前缀）
                    content = line.split(':', 1)[1].strip()
                    if content:
                        rewritten_narrations.append(content)
            
            # 如果解析失败，尝试直接按换行分割
            if len(rewritten_narrations) != len(all_narrations):
                rewritten_narrations = [line.strip() for line in rewritten_text.split('\n') if line.strip()]
            
            # 验证重写后的总字数
            if len(rewritten_narrations) == len(all_narrations):
                total_chars = sum(count_chinese_characters(narration) for narration in rewritten_narrations)
                print(f"  第{attempt+1}次尝试: {total_chars}字")
                
                if 1100 <= total_chars <= 1300:
                    print(f"  重写成功: 满足1100-1300字要求")
                    return rewritten_narrations
                else:
                    print(f"  字数不符合要求({total_chars}字)，需要在1100-1300字之间，继续重试...")
            else:
                print(f"  解说数量不匹配(原{len(all_narrations)}个，重写后{len(rewritten_narrations)}个)，继续重试...")
                
        except Exception as e:
            print(f"  第{attempt+1}次重写失败: {e}")
            
    print(f"  所有{max_retries}次重试都失败，保持原文")
    return all_narrations

def extract_character_names(content):
    """
    提取出镜人物列表中的所有角色姓名 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        set: 出镜人物的姓名集合
    """
    character_names = set()
    
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_content = json_match.group(1)
        else:
            json_content = content
            
        data = json.loads(json_content)
        if isinstance(data, dict):
            characters = data.get('characters', [])
            for char in characters:
                name = char.get('name', '').strip()
                if name:
                    character_names.add(name)
            
            # 如果成功解析了JSON，直接返回
            if character_names:
                return character_names
    except json.JSONDecodeError:
        pass

    # XML回退
    # 查找所有角色姓名（支持嵌套的<角色姓名>标签）
    name_pattern = r'<姓名>(.*?)</姓名>'
    names = re.findall(name_pattern, content, re.DOTALL)
    for name in names:
        name_content = name.strip()
        # 检查是否有嵌套的<角色姓名>标签
        role_name_match = re.search(r'<角色姓名>([^<]+)</角色姓名>', name_content)
        if role_name_match:
            character_names.add(role_name_match.group(1).strip())
        else:
            character_names.add(name_content)
    return character_names

def extract_closeup_characters(content):
    """
    从narration.txt内容中提取所有特写人物的姓名 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件内容
        
    Returns:
        list: 特写人物姓名列表
    """
    closeup_characters = []
    
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_content = json_match.group(1)
        else:
            json_content = content
            
        data = json.loads(json_content)
        if isinstance(data, dict):
            scenes = data.get('scenes', [])
            for scene in scenes:
                closeups = scene.get('closeups', [])
                for closeup in closeups:
                    char_name = closeup.get('character_name', '').strip()
                    if char_name:
                        closeup_characters.append(char_name)
            
            # 如果成功解析了JSON，直接返回
            if closeup_characters:
                return closeup_characters
    except json.JSONDecodeError:
        pass

    # XML回退
    # 查找所有特写人物
    closeup_pattern = r'<特写人物>(.*?)</特写人物>'
    matches = re.findall(closeup_pattern, content, re.DOTALL)
    
    for match in matches:
        character_name = match.strip()
        if character_name:
            closeup_characters.append(character_name)
    
    return closeup_characters

def generate_character_definition(character_name, context_content=""):
    """
    为缺失的角色生成默认的角色定义，根据角色名称和上下文内容智能推断性别和外貌特征
    
    Args:
        character_name (str): 角色姓名
        context_content (str): 相关的解说内容和图片描述，用于推断角色特征
        
    Returns:
        str: 角色定义的XML格式字符串
    """
    # 根据角色名称和上下文推断性别
    def infer_gender(name, context):
        # 女性相关关键词
        female_keywords = ['天女', '仙女', '公主', '娘娘', '夫人', '小姐', '姑娘', '妃', '后', '嫔', 
                          '美人', '佳人', '女', '妹', '姐', '母', '婆', '奶', '嫂', '媳', '姨', '姑',
                          '她', '女子', '女人', '女性', '少女', '女童', '女孩', '女儿', '女士']
        # 男性相关关键词
        male_keywords = ['王', '帝', '君', '公', '侯', '爷', '老爷', '少爷', '大人', '先生', 
                        '将军', '元帅', '统领', '长老', '掌门', '宗主', '祖师', '真人', '道长',
                        '他', '男子', '男人', '男性', '少年', '男童', '男孩', '儿子', '男士']
        
        # 首先检查角色名称
        for keyword in female_keywords:
            if keyword in name:
                return 'Female'
        
        for keyword in male_keywords:
            if keyword in name:
                return 'Male'
        
        # 然后检查上下文内容
        context_lower = context.lower()
        female_context_score = 0
        male_context_score = 0
        
        # 在上下文中查找与该角色相关的性别线索
        for keyword in female_keywords:
            if keyword in context and name in context:
                # 检查关键词和角色名是否在相近位置
                name_pos = context.find(name)
                keyword_pos = context.find(keyword)
                if abs(name_pos - keyword_pos) < 50:  # 在50个字符范围内
                    female_context_score += 1
        
        for keyword in male_keywords:
            if keyword in context and name in context:
                name_pos = context.find(name)
                keyword_pos = context.find(keyword)
                if abs(name_pos - keyword_pos) < 50:
                    male_context_score += 1
        
        # 根据上下文评分决定性别
        if female_context_score > male_context_score:
            return 'Female'
        elif male_context_score > female_context_score:
            return 'Male'
        
        # 默认返回Male
        return 'Male'
    
    # 根据性别生成对应的外貌和服装
    gender = infer_gender(character_name, context_content)
    
    if gender == 'Female':
        # 女性角色的外貌和服装 (返回JSON结构字符串)
        character_def = {
            "name": character_name,
            "gender": "Female",
            "age_group": "21-30_YoungAdult",
            "appearance": {
                "hair_style": "长发，发髻",
                "hair_color": "黑色",
                "facial_features": "容貌秀美，眼神温婉",
                "body_features": "身材窈窕，体态优雅",
                "special_marks": "无"
            },
            "clothing_style": {
                "top": "古代女装，仙裙或宫装，色彩淡雅",
                "bottom": "长裙，飘逸",
                "accessories": "发饰，玉佩等精美饰品"
            }
        }
    else:
        # 男性角色的外貌和服装 (返回JSON结构字符串)
        character_def = {
            "name": character_name,
            "gender": "Male",
            "age_group": "31-45_MiddleAged",
            "appearance": {
                "hair_style": "束发",
                "hair_color": "黑色",
                "facial_features": "面容威武，眼神坚毅",
                "body_features": "中等身材，体态端正",
                "special_marks": "无"
            },
            "clothing_style": {
                "top": "宋朝圆领袍，深色，丝质，领口高立",
                "bottom": "同色系长裤，束脚",
                "accessories": "腰带，无其他饰品"
            }
        }
    
    # 为了兼容性，返回JSON字符串
    return json.dumps(character_def, ensure_ascii=False, indent=2)

def validate_and_fix_xml_tags(content):
    """
    检验和修复narration.txt文件中的JSON语法或XML标签闭合问题
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        tuple: (修复后的内容, 是否有修复, 错误列表)
    """
    errors = []
    fixed_content = content
    has_fixes = False
    
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
            json.loads(json_str) # 验证JSON语法
            return content, False, [] # JSON语法正确
        else:
            json.loads(content) # 验证JSON语法
            return content, False, [] # JSON语法正确
    except json.JSONDecodeError as e:
        # 如果看起来像JSON但解析失败
        if content.strip().startswith('{') or '```json' in content:
            errors.append(f"JSON语法错误: {e}")
            # 这里可以添加一些简单的JSON修复逻辑，例如补全括号，但这很复杂
            # 目前仅报告错误
            return content, False, errors
            
    # 如果不是JSON，尝试XML修复逻辑 (保留原有逻辑)
    
    # 检查常见的标签闭合问题
    tag_patterns = [
        (r'<特写人物>', r'</特写人物>'),
        (r'<角色姓名>', r'</角色姓名>'),
        (r'<时代背景>', r'</时代背景>'),
        (r'<角色形象>', r'</角色形象>'),
        (r'<解说内容>', r'</解说内容>'),
        (r'<图片prompt>', r'</图片prompt>'),
        (r'<图片特写\d+>', r'</图片特写\d+>'),
        (r'<分镜\d+>', r'</分镜\d+>')
    ]
    
    # 检查每种标签的开始和结束标签是否匹配
    for open_pattern, close_pattern in tag_patterns:
        open_tags = re.findall(open_pattern, fixed_content)
        close_tags = re.findall(close_pattern, fixed_content)
        
        if len(open_tags) != len(close_tags):
            errors.append(f"标签不匹配: {open_pattern} 开始标签{len(open_tags)}个，结束标签{len(close_tags)}个")
    
    # 特殊处理<特写人物>标签的闭合问题
    # 查找所有<特写人物>块，检查是否正确闭合
    closeup_blocks = re.finditer(r'<特写人物>(.*?)(?=<解说内容>|<图片prompt>|</图片特写\d+>|<图片特写\d+>|$)', fixed_content, re.DOTALL)
    
    for match in closeup_blocks:
        block_content = match.group(1)
        block_start = match.start()
        block_end = match.end()
        
        # 检查这个块是否有正确的</特写人物>标签
        if '</特写人物>' not in block_content:
            # 查找块内最后一个有效内容的位置
            last_tag_match = None
            for tag in ['</角色形象>', '</时代背景>', '</角色姓名>']:
                matches = list(re.finditer(re.escape(tag), block_content))
                if matches:
                    if last_tag_match is None or matches[-1].end() > last_tag_match.end():
                        last_tag_match = matches[-1]
            
            if last_tag_match:
                # 在最后一个标签后添加</特写人物>
                insert_pos = block_start + 1 + last_tag_match.end()  # +1 for '<特写人物>'
                fixed_content = (fixed_content[:insert_pos] + 
                               '\n</特写人物>' + 
                               fixed_content[insert_pos:])
                has_fixes = True
                errors.append(f"修复了缺失的</特写人物>标签")
    
    # 检查并修复多余的闭合标签
    # 使用栈来匹配开始和结束标签
    
    # 找到所有<特写人物>和</特写人物>标签的位置
    all_tags = []
    for match in re.finditer(r'<特写人物>', fixed_content):
        all_tags.append((match.start(), match.end(), 'open'))
    for match in re.finditer(r'</特写人物>', fixed_content):
        all_tags.append((match.start(), match.end(), 'close'))
    
    # 按位置排序
    all_tags.sort(key=lambda x: x[0])
    
    # 使用栈匹配标签，找出多余的闭合标签
    stack = []
    redundant_closes = []
    
    for start_pos, end_pos, tag_type in all_tags:
        if tag_type == 'open':
            stack.append((start_pos, end_pos))
        else:  # close
            if stack:
                stack.pop()  # 匹配成功
            else:
                # 没有对应的开始标签，这是多余的闭合标签
                redundant_closes.append((start_pos, end_pos))
    
    # 删除多余的闭合标签（从后往前删除，避免位置偏移）
    if redundant_closes:
        redundant_closes.sort(key=lambda x: x[0], reverse=True)
        for start_pos, end_pos in redundant_closes:
            # 删除多余的标签及其前后的空白字符
            before_tag = fixed_content[:start_pos].rstrip()
            after_tag = fixed_content[end_pos:].lstrip()
            fixed_content = before_tag + after_tag
            has_fixes = True
            errors.append(f"删除了多余的</特写人物>标签")
    
    return fixed_content, has_fixes, errors


def extract_scene_closeup_numbers(scene_content):
    """
    提取场景内容中的场景编号和特写编号 (兼容JSON和XML)
    
    Args:
        scene_content (str): 场景内容或JSON对象
        
    Returns:
        tuple: (场景编号, 特写编号列表)
    """
    # 尝试作为字典处理 (JSON对象)
    if isinstance(scene_content, dict):
        scene_number = scene_content.get('scene_id')
        closeup_numbers = []
        closeups = scene_content.get('closeups', [])
        for i, _ in enumerate(closeups, 1):
            closeup_numbers.append(i)
        return scene_number, closeup_numbers

    # XML回退
    # 提取场景编号
    scene_pattern = r'<scene_(\d+)>'
    scene_match = re.search(scene_pattern, scene_content)
    scene_number = int(scene_match.group(1)) if scene_match else None
    
    # 提取特写编号
    closeup_pattern = r'<closeup_(\d+)>'
    closeup_matches = re.findall(closeup_pattern, scene_content)
    closeup_numbers = [int(num) for num in closeup_matches]
    
    return scene_number, closeup_numbers


def validate_structure_integrity(content):
    """
    检测结构完整性，包括JSON结构或中文标签的场景和特写的编号连续性 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        list: 问题列表，每个问题是一个字典，包含scene_number, issue_type, details等字段
    """
    issues = []
    
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        json_str = json_match.group(1) if json_match else content
        
        # 尝试清理非JSON内容（如<think>标签等）
        json_str = clean_llm_output(json_str)
            
        data = json.loads(json_str)
        
        if isinstance(data, dict):
            scenes = data.get('scenes', [])
            if not scenes:
                issues.append({
                    'scene_number': None,
                    'issue_type': 'no_scenes',
                    'details': ['JSON中未找到scenes列表或列表为空']
                })
                return issues
                
            # 检查场景编号连续性
            for i, scene in enumerate(scenes, 1):
                scene_num = scene.get('scene_id', i)
                closeups = scene.get('closeups', [])
                
                if not closeups:
                    issues.append({
                        'scene_number': scene_num,
                        'issue_type': 'no_closeups',
                        'details': [f"场景{scene_num}: closeups列表为空"]
                    })
                    continue
                
                for j, closeup in enumerate(closeups, 1):
                    # 检查必要字段
                    required_fields = ['character_name', 'narration', 'video_prompt']
                    missing_fields = [field for field in required_fields if field not in closeup]
                    
                    if missing_fields:
                        issues.append({
                            'scene_number': scene_num,
                            'issue_type': 'missing_fields',
                            'details': [f"场景{scene_num}特写{j}: 缺少必要字段 {missing_fields}"]
                        })
            
            return issues
            
    except json.JSONDecodeError:
        pass

    # XML回退
    # 提取所有分镜（中文标签）
    scene_pattern = r'<分镜(\d+)>(.*?)(?=</分镜\1>|<分镜\d+>|$)'
    scene_matches = re.findall(scene_pattern, content, re.DOTALL)
    
    if not scene_matches:
        issues.append({
            'scene_number': None,
            'issue_type': 'no_scenes',
            'details': ['未找到任何分镜标签']
        })
        return issues
    
    # 检查分镜编号连续性
    scene_numbers = [int(num) for num, _ in scene_matches]
    expected_scene_numbers = list(range(1, len(scene_numbers) + 1))
    
    if scene_numbers != expected_scene_numbers:
        issues.append({
            'scene_number': None,
            'issue_type': 'discontinuous_scenes',
            'details': [f"分镜编号不连续: 期望 {expected_scene_numbers}, 实际 {scene_numbers}"]
        })
    
    # 检查每个分镜内的图片特写编号连续性和结构完整性
    for scene_num, scene_content in scene_matches:
        scene_num = int(scene_num)
        
        # 提取图片特写编号
        closeup_pattern = r'<图片特写(\d+)>'
        closeup_numbers = [int(num) for num in re.findall(closeup_pattern, scene_content)]
        
        if not closeup_numbers:
            issues.append({
                'scene_number': scene_num,
                'issue_type': 'no_closeups',
                'details': [f"分镜{scene_num}: 未找到任何图片特写"]
            })
            continue
        
        # 检查特写编号是否从1开始连续
        expected_closeup_numbers = list(range(1, len(closeup_numbers) + 1))
        
        if closeup_numbers != expected_closeup_numbers:
            issues.append({
                'scene_number': scene_num,
                'issue_type': 'discontinuous_closeups',
                'details': [f"分镜{scene_num}: 图片特写编号不连续，期望 {expected_closeup_numbers}, 实际 {closeup_numbers}"]
            })
        
        # 检查每个图片特写的结构完整性
        for closeup_num in closeup_numbers:
            # 检查是否有对应的结束标签
            closeup_start_pattern = f'<图片特写{closeup_num}>'
            closeup_end_pattern = f'</图片特写{closeup_num}>'
            
            start_matches = len(re.findall(closeup_start_pattern, scene_content))
            end_matches = len(re.findall(closeup_end_pattern, scene_content))
            
            if start_matches != end_matches:
                issues.append({
                    'scene_number': scene_num,
                    'issue_type': 'unmatched_tags',
                    'details': [f"分镜{scene_num}图片特写{closeup_num}: 开始标签({start_matches})和结束标签({end_matches})数量不匹配"]
                })
            
            # 检查图片特写内容的完整性
            closeup_content_pattern = f'<图片特写{closeup_num}>(.*?)(?=</图片特写{closeup_num}>|<图片特写\d+>|</分镜{scene_num}>|$)'
            closeup_match = re.search(closeup_content_pattern, scene_content, re.DOTALL)
            
            if closeup_match:
                closeup_content = closeup_match.group(1)
                required_tags = ['<特写人物>', '<解说内容>', '<图片prompt>']
                missing_tags = []
                
                for tag in required_tags:
                    if tag not in closeup_content:
                        missing_tags.append(tag)
                
                if missing_tags:
                    issues.append({
                        'scene_number': scene_num,
                        'issue_type': 'missing_tags',
                        'details': [f"分镜{scene_num}图片特写{closeup_num}: 缺少必要标签 {missing_tags}"]
                    })
    
    return issues

# 保持向后兼容
validate_xml_structure_integrity = validate_structure_integrity


def fix_scene_structure_with_llm(client, scene_content, scene_number, issue_info, max_retries=3):
    """
    使用LLM修复分镜的结构问题 (兼容JSON和XML)
    
    Args:
        client: Ark客户端实例
        scene_content (str or dict): 有问题的分镜内容
        scene_number (int): 分镜编号
        issue_info (dict): 问题信息，包含issue_type和details
        max_retries (int): 最大重试次数
        
    Returns:
        str or dict: 修复后的内容（如果修复失败则返回原内容）
    """
    issue_type = issue_info.get('issue_type', 'unknown')
    details = issue_info.get('details', '')
    
    is_json = isinstance(scene_content, dict)
    
    if is_json:
        # JSON处理逻辑
        if issue_type == 'discontinuous_closeups':
            problem_desc = f"特写编号不连续或缺失: {details}"
        elif issue_type == 'no_closeups':
            problem_desc = "缺少closeups列表或为空"
        elif issue_type == 'missing_fields':
            problem_desc = f"缺少必要字段: {details}"
        else:
            problem_desc = f"结构问题: {details}"
            
        for attempt in range(max_retries):
            prompt = f"""请修复以下分镜{scene_number}的JSON结构问题。

问题描述: {problem_desc}

要求:
1. 确保包含完整的closeups列表
2. 每个closeup必须包含 character_name, narration, video_prompt
3. 保持原有内容的语义
4. 只返回修复后的JSON对象，不要markdown代码块

原始分镜内容:
{json.dumps(scene_content, ensure_ascii=False, indent=2)}

修复后的JSON:"""

            try:
                resp = client.chat.completions.create(
                    model="doubao-seed-1-6-flash-250715",
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    temperature=0.3
                )
                
                fixed_content = resp.choices[0].message.content.strip()
                fixed_content = clean_llm_output(fixed_content)
                
                try:
                    fixed_json = json.loads(fixed_content)
                    # 验证基本结构
                    if isinstance(fixed_json, dict) and 'closeups' in fixed_json:
                         print(f"  ✓ 场景{scene_number}结构修复成功（第{attempt+1}次尝试）")
                         return fixed_json
                    else:
                        print(f"  ⚠ 场景{scene_number}修复后格式仍不正确（第{attempt+1}次尝试）")
                except json.JSONDecodeError:
                    print(f"  ⚠ 场景{scene_number}修复后JSON解析失败（第{attempt+1}次尝试）")
                    
            except Exception as e:
                print(f"  ✗ 场景{scene_number}修复时发生错误（第{attempt+1}次尝试）: {str(e)}")
        
        return scene_content

    # XML处理逻辑
    # 构建问题描述
    if issue_type == 'discontinuous_closeups':
        problem_desc = f"特写编号不连续: {details}"
    elif issue_type == 'no_closeups':
        problem_desc = "缺少特写内容"
    elif issue_type == 'missing_tags':
        problem_desc = f"缺少必要的XML标签: {details}"
    else:
        problem_desc = f"XML结构问题: {details}"
    
    for attempt in range(max_retries):
        prompt = f"""请修复以下分镜{scene_number}的XML结构问题。

问题描述: {problem_desc}

要求:
1. 确保图片特写编号从1开始连续递增（<图片特写1>, <图片特写2>, <图片特写3>...）
2. 每个图片特写必须包含以下标签：
   - <特写人物>（包含<角色姓名>）
   - <解说内容>
   - <图片prompt>
3. 保持原有内容的语义和风格
4. 确保XML标签正确闭合
5. 只返回修复后的分镜内容，不要包含<分镜{scene_number}>和</分镜{scene_number}>标签

原始分镜内容:
{scene_content}

修复后的分镜内容:"""

        try:
            resp = client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,
                max_tokens=4000
            )
            
            fixed_content = resp.choices[0].message.content.strip()
            fixed_content = clean_llm_output(fixed_content)
            
            # 验证修复后的内容
            test_content = f"<分镜{scene_number}>\n{fixed_content}\n</分镜{scene_number}>"
            test_issues = validate_xml_structure_integrity(test_content)
            
            if len(test_issues) == 0:
                print(f"  ✓ 场景{scene_number}结构修复成功（第{attempt+1}次尝试）")
                return fixed_content
            else:
                print(f"  ⚠ 场景{scene_number}修复后仍有{len(test_issues)}个问题（第{attempt+1}次尝试）")
                if attempt == max_retries - 1:
                    print(f"  ✗ 场景{scene_number}修复失败，已达到最大重试次数")
                    
        except Exception as e:
            print(f"  ✗ 场景{scene_number}修复时发生错误（第{attempt+1}次尝试）: {str(e)}")
            if attempt == max_retries - 1:
                print(f"  ✗ 场景{scene_number}修复失败，已达到最大重试次数")
    
    return scene_content

def clean_duplicate_tags(content):
    """
    清理重复的XML结束标签
    """
    import re
    
    # 清理重复的结束标签，使用更简单直接的方法
    # 匹配连续的相同结束标签
    pattern = r'(</[^>]+>)\1+'
    
    def replace_duplicates(match):
        return match.group(1)  # 只保留第一个标签
    
    # 重复执行直到没有更多重复标签
    prev_content = ""
    iterations = 0
    max_iterations = 10  # 防止无限循环
    
    while prev_content != content and iterations < max_iterations:
        prev_content = content
        content = re.sub(pattern, replace_duplicates, content)
        iterations += 1
        
        # 调试信息
        if iterations > 1:
            print(f"  清理重复标签第{iterations}轮")
    
    return content


def fix_closeup_structure_with_llm(client, closeup_content, scene_number, closeup_number, max_retries=3):
    """
    使用LLM修复单个图片特写的结构问题 (兼容JSON和XML)
    
    Args:
        client: LLM客户端
        closeup_content: 图片特写的原始内容 (str 或 dict)
        scene_number: 分镜编号
        closeup_number: 图片特写编号
        max_retries: 最大重试次数
    
    Returns:
        修复后的图片特写内容
    """
    if not client:
        print(f"    警告: 未提供LLM客户端，跳过分镜{scene_number}图片特写{closeup_number}的修复")
        return closeup_content
    
    print(f"    使用LLM修复分镜{scene_number}图片特写{closeup_number}的结构问题...")
    
    is_json = isinstance(closeup_content, dict)
    
    if is_json:
        prompt = f"""请修复以下特写的JSON结构，确保包含所有必要的字段。

要求：
1. 必须包含以下字段：
   - character_name: 角色姓名
   - era: 现代/古代
   - appearance: 角色形象
   - narration: 约55字左右的解说内容
   - video_prompt: 详细的视频/图片描述
2. 保持原有内容的语义不变
3. 如果缺少某些信息，请根据上下文合理推断
4. 只返回修复后的JSON对象，不要markdown代码块

原始内容：
{json.dumps(closeup_content, ensure_ascii=False, indent=2)}

修复后的JSON："""
    else:
        prompt = f"""请修复以下图片特写的XML结构，确保包含所有必要的标签。

要求：
1. 必须包含以下标签结构：
   <图片特写{closeup_number}>
   <特写人物>
   <角色姓名>角色的姓名</角色姓名>
   <时代背景>现代/古代</时代背景>
   <角色形象>现代形象/古代形象</角色形象>
   </特写人物>
   <解说内容>约55字左右的解说内容</解说内容>
   <图片prompt>详细的图片描述</图片prompt>
   </图片特写{closeup_number}>

2. 保持原有内容的语义不变
3. 如果缺少某些信息，请根据上下文合理推断
4. 确保XML标签正确闭合
5. 只返回修复后的图片特写内容，不要任何解释

原始内容：
{closeup_content}

修复后的内容："""

    for attempt in range(max_retries):
        try:
            resp = client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[
                    {
                        "content": prompt,
                        "role": "user"
                    }
                ],
            )
            
            fixed_content = resp.choices[0].message.content.strip()
            fixed_content = clean_llm_output(fixed_content)
            
            if is_json:
                try:
                    json_obj = json.loads(fixed_content)
                    print(f"    分镜{scene_number}图片特写{closeup_number}修复成功 (JSON)")
                    return json_obj
                except json.JSONDecodeError:
                    print(f"    第{attempt+1}次JSON解析失败")
            else:
                # 后处理：清理重复的结束标签
                fixed_content = clean_duplicate_tags(fixed_content)
                
                # 验证修复后的内容是否包含必要标签
                required_tags = [
                    f'<图片特写{closeup_number}>',
                    f'</图片特写{closeup_number}>',
                    '<特写人物>',
                    '</特写人物>',
                    '<角色姓名>',
                    '</角色姓名>',
                    '<解说内容>',
                    '</解说内容>',
                    '<图片prompt>',
                    '</图片prompt>'
                ]
                
                missing_tags = [tag for tag in required_tags if tag not in fixed_content]
                
                if not missing_tags:
                    print(f"    分镜{scene_number}图片特写{closeup_number}修复成功")
                    return fixed_content
                else:
                    print(f"    第{attempt+1}次尝试失败，缺少标签: {missing_tags}")
                
        except Exception as e:
            print(f"    第{attempt+1}次LLM调用失败: {str(e)}")
    
    print(f"    分镜{scene_number}图片特写{closeup_number}修复失败，返回原内容")
    return closeup_content


def fix_all_closeups_with_llm(content, client):
    """
    逐个修复所有分镜中的图片特写结构问题 (兼容JSON和XML)
    
    Args:
        content: narration.txt的完整内容
        client: LLM客户端
    
    Returns:
        修复后的完整内容
    """
    if not client:
        print("警告: 未提供LLM客户端，跳过图片特写修复")
        return content
    
    print("开始逐个修复所有图片特写的结构问题...")
    
    # 首先检测所有结构问题
    issues = validate_xml_structure_integrity(content)
    if not issues:
        print("未发现结构问题，无需修复")
        return content
    
    modified_content = content
    is_json = False
    
    # 尝试检测JSON
    try:
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        json_str = json_match.group(1) if json_match else content
        data = json.loads(json_str)
        if isinstance(data, dict):
            is_json = True
            modified_data = data
    except json.JSONDecodeError:
        pass
        
    if is_json:
        # JSON处理逻辑
        # 按分镜编号分组处理问题
        scene_issues = {}
        for issue in issues:
            scene_num = issue['scene_number']
            if scene_num not in scene_issues:
                scene_issues[scene_num] = []
            scene_issues[scene_num].append(issue)
            
        scenes = modified_data.get('scenes', [])
        
        for i, scene in enumerate(scenes):
            scene_num = scene.get('scene_id', i+1)
            if scene_num in scene_issues:
                print(f"\n处理分镜{scene_num}的问题...")
                closeups = scene.get('closeups', [])
                
                for j, closeup in enumerate(closeups):
                    closeup_num = j + 1
                    
                    # 检查这个图片特写是否有问题
                    has_issues = any(
                        f"特写{closeup_num}" in str(issue.get('details', [])) or
                        f"closeups列表为空" in str(issue.get('details', []))
                        for issue in scene_issues[scene_num]
                    )
                    
                    if has_issues:
                        print(f"  修复图片特写{closeup_num}...")
                        fixed_closeup = fix_closeup_structure_with_llm(
                            client, closeup, scene_num, closeup_num
                        )
                        if fixed_closeup != closeup:
                            closeups[j] = fixed_closeup
                            print(f"  图片特写{closeup_num}修复完成")
                        else:
                            print(f"  图片特写{closeup_num}修复失败")
                            
        return json.dumps(modified_data, ensure_ascii=False, indent=2)

    # XML处理逻辑
    # 按分镜编号分组处理问题
    scene_issues = {}
    for issue in issues:
        scene_num = issue['scene_number']
        if scene_num not in scene_issues:
            scene_issues[scene_num] = []
        scene_issues[scene_num].append(issue)
    
    # 逐个分镜处理
    for scene_num in sorted(scene_issues.keys()):
        print(f"\n处理分镜{scene_num}的问题...")
        
        # 提取分镜内容
        scene_pattern = f'<分镜{scene_num}>(.*?)</分镜{scene_num}>'
        scene_match = re.search(scene_pattern, modified_content, re.DOTALL)
        
        if not scene_match:
            print(f"  未找到分镜{scene_num}的内容，跳过")
            continue
        
        scene_content = scene_match.group(1)
        original_scene_full = scene_match.group(0)
        
        # 提取所有图片特写
        closeup_pattern = r'<图片特写(\d+)>(.*?)(?=</图片特写\1>|<图片特写\d+>|</分镜\d+>|$)'
        closeup_matches = re.finditer(closeup_pattern, scene_content, re.DOTALL)
        
        modified_scene_content = scene_content
        
        # 逐个修复图片特写
        for closeup_match in closeup_matches:
            closeup_num = int(closeup_match.group(1))
            closeup_content = closeup_match.group(2)
            original_closeup = f"<图片特写{closeup_num}>{closeup_content}"
            
            # 检查这个图片特写是否有问题
            has_issues = any(
                f"图片特写{closeup_num}" in str(issue.get('details', []))
                for issue in scene_issues[scene_num]
            )
            
            if has_issues:
                print(f"  修复图片特写{closeup_num}...")
                
                # 使用LLM修复单个图片特写
                fixed_closeup = fix_closeup_structure_with_llm(
                    client, original_closeup, scene_num, closeup_num
                )
                
                # 替换修复后的内容
                if fixed_closeup != original_closeup:
                    # 确保修复后的内容以正确的结束标签结尾
                    if not fixed_closeup.endswith(f"</图片特写{closeup_num}>"):
                        fixed_closeup += f"</图片特写{closeup_num}>"
                    
                    modified_scene_content = modified_scene_content.replace(
                        original_closeup, fixed_closeup
                    )
                    print(f"  图片特写{closeup_num}修复完成")
                else:
                    print(f"  图片特写{closeup_num}修复失败")
        
        # 替换整个分镜的内容
        modified_scene_full = f"<分镜{scene_num}>{modified_scene_content}</分镜{scene_num}>"
        modified_content = modified_content.replace(original_scene_full, modified_scene_full)
    
    print("\n所有图片特写修复完成")
    return modified_content


def find_scene_closeups(content):
    """
    查找分镜1下面的第一个和第二个图片特写的解说内容 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        tuple: (第一个特写解说内容, 第二个特写解说内容)
    """
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_content = json_match.group(1)
        else:
            json_content = content
            
        data = json.loads(json_content)
        if isinstance(data, dict):
            scenes = data.get('scenes', [])
            # 查找分镜1 (scene_id=1 或 列表第一个)
            scene1 = None
            for scene in scenes:
                if scene.get('scene_id') == 1:
                    scene1 = scene
                    break
            
            if not scene1 and scenes:
                scene1 = scenes[0]
                
            if scene1:
                closeups = scene1.get('closeups', [])
                first_closeup = closeups[0].get('narration', '').strip() if len(closeups) > 0 else None
                second_closeup = closeups[1].get('narration', '').strip() if len(closeups) > 1 else None
                return first_closeup, second_closeup
    except json.JSONDecodeError:
        pass

    # XML回退
    # 查找分镜1的开始位置
    scene1_match = re.search(r'<分镜1>', content)
    if not scene1_match:
        return None, None
    
    # 从分镜1开始查找
    scene1_start = scene1_match.end()
    scene1_content = content[scene1_start:]
    
    # 查找分镜1的结束位置（下一个分镜或文件结束）
    scene1_end_match = re.search(r'</分镜1>|<分镜2>', scene1_content)
    if scene1_end_match:
        scene1_content = scene1_content[:scene1_end_match.start()]
    
    # 查找所有图片特写的解说内容
    closeup_pattern = r'<图片特写\d+>.*?<解说内容>(.*?)</解说内容>.*?</图片特写\d+>'
    closeup_matches = re.findall(closeup_pattern, scene1_content, re.DOTALL)
    
    first_closeup = closeup_matches[0].strip() if len(closeup_matches) > 0 else None
    second_closeup = closeup_matches[1].strip() if len(closeup_matches) > 1 else None
    
    return first_closeup, second_closeup

def validate_narration_file(narration_file_path, client=None, auto_rewrite=False, auto_fix_characters=False, auto_fix_tags=False, auto_fix_structure=False):
    """
    验证单个narration.txt文件中分镜1的第一个和第二个图片特写的解说内容字数，以及总解说内容字数
    
    Args:
        narration_file_path (str): narration.txt文件路径
        client: Ark客户端实例，用于自动改写
        auto_rewrite (bool): 是否自动改写超长内容
        auto_fix_characters (bool): 是否自动修复缺失的角色定义
        auto_fix_tags (bool): 是否自动修复XML标签闭合问题
        
    Returns:
        dict: 验证结果，包含特写序号、内容、字数和是否符合要求，以及总字数信息
    """
    results = {
        'file_path': narration_file_path,
        'first_closeup': {'content': '', 'char_count': 0, 'valid': False, 'exists': False, 'rewritten': False},
        'second_closeup': {'content': '', 'char_count': 0, 'valid': False, 'exists': False, 'rewritten': False},
        'total_narration': {'total_char_count': 0, 'valid': True, 'rewritten': False},
        'character_validation': {'valid': True, 'invalid_characters': [], 'missing_characters': []},
        'tag_validation': {'valid': True, 'errors': [], 'fixed': False}
    }
    
    try:
        with open(narration_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            
        # 初始化更新内容变量
        updated_content = content
        content_updated = False
        
        # 判断是否为JSON
        is_json = False
        try:
            json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
            json_str = json_match.group(1) if json_match else content
            json.loads(json_str)
            is_json = True
        except json.JSONDecodeError:
            is_json = False
        
        # 0. 基于模板的严格结构验证与修复 (优先级最高)
        if client:
            validator = StructureValidator(client)
            fixed_content, is_structure_updated = validator.validate_and_fix(updated_content, narration_file_path)
            if is_structure_updated:
                updated_content = fixed_content
                content_updated = True
                print(f"  [严格模式] 已根据模板修复文件结构")
        
        # 检验和修复XML标签闭合问题 (仅针对XML)
        if not is_json:
            fixed_content, has_tag_fixes, tag_errors = validate_and_fix_xml_tags(updated_content)
            
            # 更新标签验证结果
            results['tag_validation'] = {
                'valid': len(tag_errors) == 0 or has_tag_fixes,
                'errors': tag_errors,
                'fixed': has_tag_fixes
            }
            
            # 如果启用自动修复标签且有修复
            if auto_fix_tags and has_tag_fixes:
                print(f"  检测到标签闭合问题，正在自动修复...")
                for error in tag_errors:
                    print(f"    {error}")
                updated_content = fixed_content
                content_updated = True
            elif tag_errors and not auto_fix_tags:
                print(f"  检测到标签闭合问题（使用--auto-fix可自动修复）:")
                for error in tag_errors:
                    print(f"    {error}")
        else:
            # JSON不需要XML标签验证
            results['tag_validation'] = {'valid': True, 'errors': [], 'fixed': False}
            
        # 验证特写人物是否在出镜人物列表中
        character_names = extract_character_names(updated_content)
        closeup_characters = extract_closeup_characters(updated_content)
        
        def should_ignore_character(char_name):
            """
            判断是否应该忽略某个角色名称（如通用角色名"角色x"等）
            """
            # 忽略"角色"开头后跟数字或字母的通用角色名
            if re.match(r'^角色[a-zA-Z0-9]+$', char_name):
                return True
            # 忽略单个字母或数字的角色名
            if re.match(r'^[a-zA-Z0-9]$', char_name):
                return True
            return False
        
        invalid_characters = []
        for closeup_char in closeup_characters:
            if closeup_char not in character_names and not should_ignore_character(closeup_char):
                invalid_characters.append(closeup_char)
        
        character_validation_valid = len(invalid_characters) == 0
        results['character_validation'] = {
            'valid': character_validation_valid,
            'invalid_characters': list(set(invalid_characters)),  # 去重
            'missing_characters': list(set(invalid_characters))   # 这里和invalid_characters相同
        }
        
        # 结构完整性验证
        structure_issues = validate_xml_structure_integrity(updated_content)
        structure_validation_valid = len(structure_issues) == 0
        results['structure_validation'] = {
            'valid': structure_validation_valid,
            'issues': structure_issues
        }
        
        # 如果启用自动修复结构且存在结构问题
        if auto_fix_structure and not structure_validation_valid and client:
            print(f"  检测到{len(structure_issues)}个结构问题，正在使用LLM逐个修复图片特写...")
            
            # 使用新的修复函数修复所有图片特写
            fixed_content = fix_all_closeups_with_llm(updated_content, client)
            
            if fixed_content and fixed_content != updated_content:
                updated_content = fixed_content
                content_updated = True
                
                # 重新验证结构
                new_structure_issues = validate_xml_structure_integrity(updated_content)
                results['structure_validation'] = {
                    'valid': len(new_structure_issues) == 0,
                    'issues': new_structure_issues
                }
                if len(new_structure_issues) == 0:
                    print(f"  结构修复完成")
                else:
                    print(f"  结构修复后仍存在{len(new_structure_issues)}个问题")
            else:
                print(f"  结构修复失败或无需修复")
        elif len(structure_issues) > 0 and not auto_fix_structure:
            print(f"  检测到{len(structure_issues)}个结构问题（使用--auto-fix-structure可自动修复）:")
            for issue in structure_issues:
                print(f"    场景{issue['scene_number']}: {issue['issue_type']} - {issue['details']}")
        
        # 图片特写完整性检查和修复
        if auto_fix_structure and client:
            print(f"  检查图片特写完整性...")
            fixed_content, has_closeup_fixes = fix_incomplete_closeups_by_scene(client, updated_content)
            
            if has_closeup_fixes:
                updated_content = fixed_content
                content_updated = True
                print(f"  图片特写完整性修复完成")
            else:
                print(f"  所有图片特写都完整，无需修复")
        
        # 如果启用自动修复角色且存在缺失角色
        if auto_fix_characters and invalid_characters:
            print(f"  检测到缺失角色: {invalid_characters}，正在自动添加...")
            
            # JSON处理逻辑
            if is_json:
                try:
                    json_match = re.search(r'```json\s*(.*?)\s*```', updated_content, re.DOTALL)
                    json_content = json_match.group(1) if json_match else updated_content
                    data = json.loads(json_content)
                    
                    characters = data.get('characters', [])
                    # 获取现有最大角色ID
                    max_id = 0
                    for char in characters:
                        # 假设没有ID字段，但我们可以添加
                        pass
                    
                    for char_name in set(invalid_characters):
                        # 提取上下文... (简化处理，直接生成)
                        char_def_json = generate_character_definition(char_name, "")
                        char_def = json.loads(char_def_json)
                        characters.append(char_def)
                    
                    data['characters'] = characters
                    updated_content = json.dumps(data, ensure_ascii=False, indent=2)
                    content_updated = True
                    
                    results['character_validation']['valid'] = True
                    results['character_validation']['invalid_characters'] = []
                    results['character_validation']['missing_characters'] = []
                    print(f"  已成功添加缺失角色: {list(set(invalid_characters))}")
                    
                except Exception as e:
                    print(f"  修复角色失败: {e}")
            else:
                # XML处理逻辑
                # 找到出镜人物列表的结束位置
                end_pattern = r'</出镜人物>'
                end_match = re.search(end_pattern, updated_content)
                
                if end_match:
                    # 为每个缺失的角色生成定义
                    new_characters_def = ""
                    existing_role_numbers = re.findall(r'<角色(\d+)>', updated_content)
                    next_role_number = max([int(num) for num in existing_role_numbers]) + 1 if existing_role_numbers else 1
                    
                    for char_name in set(invalid_characters):  # 去重
                        # 提取与该角色相关的上下文内容（解说内容和图片描述）
                        context_content = ""
                        
                        # 查找包含该角色名的解说内容
                        narration_pattern = r'<解说内容>([^<]*?' + re.escape(char_name) + r'[^<]*?)</解说内容>'
                        narration_matches = re.findall(narration_pattern, updated_content, re.DOTALL)
                        if narration_matches:
                            context_content += " ".join(narration_matches)
                        
                        # 查找包含该角色名的图片描述
                        image_desc_pattern = r'<图片描述>([^<]*?' + re.escape(char_name) + r'[^<]*?)</图片描述>'
                        image_desc_matches = re.findall(image_desc_pattern, updated_content, re.DOTALL)
                        if image_desc_matches:
                            context_content += " " + " ".join(image_desc_matches)
                        
                        char_def = generate_character_definition(char_name, context_content)
                        # 如果返回的是JSON字符串，需要转换为XML (如果是XML兼容模式)
                        # 注意：generate_character_definition现在返回JSON，所以这里需要适配
                        # 暂时假设如果原文件是XML，我们需要手动构建XML
                        
                        try:
                            char_data = json.loads(char_def)
                            xml_def = f"<角色{next_role_number}>\n"
                            xml_def += f"  <姓名>{char_data.get('name')}</姓名>\n"
                            xml_def += f"  <性别>{char_data.get('gender')}</性别>\n"
                            # ... 简化XML构建
                            xml_def += f"</角色{next_role_number}>\n"
                            new_characters_def += xml_def
                        except:
                            # 如果generate_character_definition还没改完，或者是其他格式
                            char_def = char_def.replace('<角色>', f'<角色{next_role_number}>')
                            char_def = char_def.replace('</角色>', f'</角色{next_role_number}>')
                            new_characters_def += char_def + "\n"
                        
                        next_role_number += 1
                    
                    # 在</出镜人物>之前插入新角色定义
                    insert_position = end_match.start()
                    updated_content = (updated_content[:insert_position] + 
                                     new_characters_def + 
                                     updated_content[insert_position:])
                    content_updated = True
                    
                    # 更新验证结果
                    results['character_validation']['valid'] = True
                    results['character_validation']['invalid_characters'] = []
                    results['character_validation']['missing_characters'] = []
                    
                    print(f"  已成功添加缺失角色: {list(set(invalid_characters))}")
        
        # 查找分镜1的第一个和第二个图片特写
        first_closeup, second_closeup = find_scene_closeups(updated_content)
        
        # 检查第一个特写
        if first_closeup:
            char_count = count_chinese_characters(first_closeup)
            is_valid = 30 <= char_count <= 32  # 精准控制在30-32字
            
            rewritten_text = first_closeup
            rewritten = False
            
            # 如果不符合要求且启用自动改写
            if not is_valid and auto_rewrite and client:
                print(f"  第一个特写字数不符合要求({char_count}字)，正在改写...")
                rewritten_text = rewrite_narration_with_llm(client, first_closeup)
                if rewritten_text != first_closeup:
                    rewritten = True
                    # 更新文件内容
                    if is_json:
                        # JSON替换逻辑
                        # 需要重新加载JSON并定位到分镜1特写1
                         try:
                            json_match = re.search(r'```json\s*(.*?)\s*```', updated_content, re.DOTALL)
                            json_content = json_match.group(1) if json_match else updated_content
                            data = json.loads(json_content)
                            if data.get('scenes') and len(data['scenes']) > 0:
                                if data['scenes'][0].get('closeups') and len(data['scenes'][0]['closeups']) > 0:
                                    data['scenes'][0]['closeups'][0]['narration'] = rewritten_text
                                    updated_content = json.dumps(data, ensure_ascii=False, indent=2)
                                    content_updated = True
                         except:
                             pass
                    else:
                        updated_content = updated_content.replace(f'<解说内容>{first_closeup}</解说内容>', f'<解说内容>{rewritten_text}</解说内容>')
                        content_updated = True
                    
                    char_count = count_chinese_characters(rewritten_text)
                    is_valid = 30 <= char_count <= 32
            
            results['first_closeup'] = {
                'content': rewritten_text,
                'char_count': char_count,
                'valid': is_valid,
                'exists': True,
                'rewritten': rewritten
            }
        
        # 检查第二个特写
        if second_closeup:
            char_count = count_chinese_characters(second_closeup)
            is_valid = 30 <= char_count <= 32  # 精准控制在30-32字
            
            rewritten_text = second_closeup
            rewritten = False
            
            # 如果不符合要求且启用自动改写
            if not is_valid and auto_rewrite and client:
                print(f"  第二个特写字数不符合要求({char_count}字)，正在改写...")
                rewritten_text = rewrite_narration_with_llm(client, second_closeup)
                if rewritten_text != second_closeup:
                    rewritten = True
                    # 更新文件内容
                    if is_json:
                         try:
                            json_match = re.search(r'```json\s*(.*?)\s*```', updated_content, re.DOTALL)
                            json_content = json_match.group(1) if json_match else updated_content
                            data = json.loads(json_content)
                            if data.get('scenes') and len(data['scenes']) > 0:
                                if data['scenes'][0].get('closeups') and len(data['scenes'][0]['closeups']) > 1:
                                    data['scenes'][0]['closeups'][1]['narration'] = rewritten_text
                                    updated_content = json.dumps(data, ensure_ascii=False, indent=2)
                                    content_updated = True
                         except:
                             pass
                    else:
                        updated_content = updated_content.replace(f'<解说内容>{second_closeup}</解说内容>', f'<解说内容>{rewritten_text}</解说内容>')
                        content_updated = True
                    char_count = count_chinese_characters(rewritten_text)
                    is_valid = 30 <= char_count <= 32
            
            results['second_closeup'] = {
                'content': rewritten_text,
                'char_count': char_count,
                'valid': is_valid,
                'exists': True,
                'rewritten': rewritten
            }
        
        # 检查总解说内容字数
        all_narrations = extract_all_narration_content(updated_content)
        total_char_count = sum(count_chinese_characters(narration) for narration in all_narrations)
        total_valid = 1100 <= total_char_count <= 1300
        total_rewritten = False
        
        # 如果总字数不符合要求且启用自动改写
        if not total_valid and auto_rewrite and client:
            print(f"  总解说内容字数不符合要求({total_char_count}字)，需要在1100-1300字之间，正在重写...")
            rewritten_narrations = rewrite_entire_narration_with_llm(client, all_narrations)
            
            if rewritten_narrations != all_narrations:
                total_rewritten = True
                
                if is_json:
                    try:
                        json_match = re.search(r'```json\s*(.*?)\s*```', updated_content, re.DOTALL)
                        json_content = json_match.group(1) if json_match else updated_content
                        data = json.loads(json_content)
                        
                        narration_idx = 0
                        if 'scenes' in data:
                            for scene in data['scenes']:
                                for closeup in scene.get('closeups', []):
                                    if narration_idx < len(rewritten_narrations):
                                        closeup['narration'] = rewritten_narrations[narration_idx]
                                        narration_idx += 1
                        
                        updated_content = json.dumps(data, ensure_ascii=False, indent=2)
                        content_updated = True
                    except Exception as e:
                        print(f"JSON更新失败: {e}")
                else:
                    # 替换文件中的所有解说内容
                    temp_content = updated_content
                    for i, (original, rewritten) in enumerate(zip(all_narrations, rewritten_narrations)):
                        if original != rewritten:
                            temp_content = temp_content.replace(f'<解说内容>{original}</解说内容>', f'<解说内容>{rewritten}</解说内容>', 1)
                    
                    updated_content = temp_content
                    content_updated = True
                
                total_char_count = sum(count_chinese_characters(narration) for narration in rewritten_narrations)
                total_valid = 1100 <= total_char_count <= 1300
        
        results['total_narration'] = {
            'total_char_count': total_char_count,
            'valid': total_valid,
            'rewritten': total_rewritten
        }
        
        # 如果内容有更新，写回文件
        if content_updated:
            with open(narration_file_path, 'w', encoding='utf-8') as f:
                f.write(updated_content)
            print(f"  文件已更新: {narration_file_path}")
                
    except FileNotFoundError:
        print(f"警告: 文件不存在 {narration_file_path}")
    except Exception as e:
        print(f"错误: 读取文件 {narration_file_path} 时出错: {e}")
    
    return results

def extract_character_descriptions(content):
    """
    从narration.txt内容中提取所有人物的详细描述 (兼容JSON和XML)
    
    Args:
        content (str): narration.txt文件的完整内容
        
    Returns:
        dict: 人物名称到描述的映射，格式为 {人物名称: 详细描述}
    """
    character_descriptions = {}
    
    # 尝试作为JSON处理
    try:
        # 检查是否有markdown代码块
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if json_match:
            json_content = json_match.group(1)
        else:
            json_content = content
            
        data = json.loads(json_content)
        if isinstance(data, dict):
            characters = data.get('characters', [])
            for char in characters:
                name = char.get('name', '')
                if not name: continue
                
                description_parts = []
                
                gender = char.get('gender', '')
                if gender:
                    if gender.lower() == 'male': description_parts.append("性别：男")
                    elif gender.lower() == 'female': description_parts.append("性别：女")
                    else: description_parts.append(f"性别：{gender}")
                
                age_group = char.get('age_group', '')
                if age_group:
                     if '_' in age_group:
                        age_range = age_group.split('_')[0]
                        description_parts.append(f"年龄：{age_range}岁")
                     else:
                        description_parts.append(f"年龄：{age_group}")
                
                appearance = char.get('appearance', {})
                if appearance:
                    if 'hair_color' in appearance and 'hair_style' in appearance:
                         description_parts.append(f"头发：{appearance['hair_color']}{appearance['hair_style']}")
                    if 'facial_features' in appearance:
                        description_parts.append(f"面部：{appearance['facial_features']}")
                    if 'body_features' in appearance:
                        description_parts.append(f"身材：{appearance['body_features']}")
                
                clothing = char.get('clothing_style', {})
                if clothing:
                    if 'top' in clothing: description_parts.append(f"上衣：{clothing['top']}")
                    if 'bottom' in clothing: description_parts.append(f"下装：{clothing['bottom']}")
                    if 'accessories' in clothing and clothing['accessories'] not in ['无', 'None']:
                         description_parts.append(f"配饰：{clothing['accessories']}")
                
                if description_parts:
                    character_descriptions[name] = "，".join(description_parts)
            
            return character_descriptions
            
    except json.JSONDecodeError:
        pass
    
    # 匹配角色定义部分 - 修正为实际的XML标签格式
    character_pattern = r'<角色\d+>(.*?)</角色\d+>'
    character_matches = re.findall(character_pattern, content, re.DOTALL)
    
    for character_block in character_matches:
        # 提取人物名称 - 使用 <姓名> 标签（不是 <角色姓名>）
        name_match = re.search(r'<姓名>(.*?)</姓名>', character_block)
        if not name_match:
            continue
        
        # 提取姓名，可能包含嵌套的 <角色姓名> 标签
        name_content = name_match.group(1).strip()
        # 检查是否有嵌套的 <角色姓名> 标签
        nested_name_match = re.search(r'<角色姓名>(.*?)</角色姓名>', name_content)
        if nested_name_match:
            character_name = nested_name_match.group(1).strip()
        else:
            character_name = name_content
        
        # 提取各个描述字段
        description_parts = []
        
        # 性别
        gender_match = re.search(r'<性别>(.*?)</性别>', character_block)
        if gender_match:
            gender_text = gender_match.group(1).strip()
            # 转换英文性别为中文
            if gender_text.lower() == 'male':
                description_parts.append("性别：男")
            elif gender_text.lower() == 'female':
                description_parts.append("性别：女")
            else:
                description_parts.append(f"性别：{gender_text}")
        
        # 年龄段
        age_match = re.search(r'<年龄段>(.*?)</年龄段>', character_block)
        if age_match:
            age_text = age_match.group(1).strip()
            # 解析年龄段格式，如 "16-30_Young"
            if '_' in age_text:
                age_range = age_text.split('_')[0]
                description_parts.append(f"年龄：{age_range}岁")
            else:
                description_parts.append(f"年龄：{age_text}")
        
        # 外貌特征
        appearance_match = re.search(r'<外貌特征>(.*?)</外貌特征>', character_block, re.DOTALL)
        if appearance_match:
            appearance_text = appearance_match.group(1).strip()
            
            # 发型和发色
            hair_style_match = re.search(r'<发型>(.*?)</发型>', appearance_text)
            hair_color_match = re.search(r'<发色>(.*?)</发色>', appearance_text)
            if hair_style_match and hair_color_match:
                hair_style = hair_style_match.group(1).strip()
                hair_color = hair_color_match.group(1).strip()
                description_parts.append(f"头发：{hair_color}{hair_style}")
            elif hair_style_match:
                description_parts.append(f"发型：{hair_style_match.group(1).strip()}")
            
            # 面部特征
            face_match = re.search(r'<面部特征>(.*?)</面部特征>', appearance_text)
            if face_match:
                description_parts.append(f"面部：{face_match.group(1).strip()}")
            
            # 身材特征
            body_match = re.search(r'<身材特征>(.*?)</身材特征>', appearance_text)
            if body_match:
                description_parts.append(f"身材：{body_match.group(1).strip()}")
        
        # 服装风格 - 优先使用 <现代形象> 标签（如果存在）
        # 先尝试查找 <现代形象> 标签
        modern_clothing_match = re.search(r'<现代形象>(.*?)</现代形象>', character_block, re.DOTALL)
        ancient_clothing_match = re.search(r'<古代形象>(.*?)</古代形象>', character_block, re.DOTALL)
        
        if modern_clothing_match:
            clothing_text = modern_clothing_match.group(1).strip()
            style_prefix = "现代着装"
            
            # 上衣
            top_match = re.search(r'<上衣>(.*?)</上衣>', clothing_text)
            if top_match:
                description_parts.append(f"上衣：{top_match.group(1).strip()}")
            
            # 下装
            bottom_match = re.search(r'<下装>(.*?)</下装>', clothing_text)
            if bottom_match:
                description_parts.append(f"下装：{bottom_match.group(1).strip()}")
            
            # 配饰
            accessory_match = re.search(r'<配饰>(.*?)</配饰>', clothing_text)
            if accessory_match:
                accessory_text = accessory_match.group(1).strip()
                if accessory_text and accessory_text != '无明显配饰' and accessory_text != '无':
                    description_parts.append(f"配饰：{accessory_text}")

        elif ancient_clothing_match:
            clothing_text = ancient_clothing_match.group(1).strip()
            style_prefix = "古代着装"
            
            # 上衣
            top_match = re.search(r'<上衣>(.*?)</上衣>', clothing_text)
            if top_match:
                description_parts.append(f"上衣：{top_match.group(1).strip()}")
            
            # 下装
            bottom_match = re.search(r'<下装>(.*?)</下装>', clothing_text)
            if bottom_match:
                description_parts.append(f"下装：{bottom_match.group(1).strip()}")
            
            # 配饰
            accessory_match = re.search(r'<配饰>(.*?)</配饰>', clothing_text)
            if accessory_match:
                accessory_text = accessory_match.group(1).strip()
                if accessory_text and accessory_text != '无明显配饰' and accessory_text != '无':
                    description_parts.append(f"配饰：{accessory_text}")

        else:
            # 如果没有 <现代形象> 或 <古代形象>，尝试 <服装风格>
            clothing_match = re.search(r'<服装风格>(.*?)</服装风格>', character_block, re.DOTALL)
            if clothing_match:
                clothing_text = clothing_match.group(1).strip()
                
                # 上衣
                top_match = re.search(r'<上衣>(.*?)</上衣>', clothing_text)
                if top_match:
                    description_parts.append(f"上衣：{top_match.group(1).strip()}")
                
                # 下装
                bottom_match = re.search(r'<下装>(.*?)</下装>', clothing_text)
                if bottom_match:
                    description_parts.append(f"下装：{bottom_match.group(1).strip()}")
                
                # 配饰
                accessory_match = re.search(r'<配饰>(.*?)</配饰>', clothing_text)
                if accessory_match:
                    accessory_text = accessory_match.group(1).strip()
                    if accessory_text and accessory_text != '无其他装饰' and accessory_text != '无':
                        description_parts.append(f"配饰：{accessory_text}")
        
        # 组合完整描述
        if description_parts:
            character_descriptions[character_name] = "，".join(description_parts)
    
    return character_descriptions


def merge_character_description_to_prompt(prompt, character_name, character_descriptions, local_description=""):
    """
    将人物描述融合到图片prompt中
    
    Args:
        prompt (str): 原始图片prompt
        character_name (str): 人物名称
        character_descriptions (dict): 人物描述字典
        local_description (str): 特写中的局部人物形象描述
        
    Returns:
        str: 融合了人物描述的新prompt
    """
    # 获取基础描述
    base_desc = character_descriptions.get(character_name, "")
    
    # 组合描述
    full_desc_parts = []
    if base_desc:
        full_desc_parts.append(base_desc)
    if local_description:
        full_desc_parts.append(local_description)
        
    full_desc = "，".join(full_desc_parts)
    
    # 如果没有任何描述，直接返回原prompt
    if not full_desc:
        return prompt
    
    # 如果prompt中已经包含了人物名称，则在其后添加描述
    if character_name in prompt:
        # 替换人物名称为"人物名称（描述）"的格式
        enhanced_prompt = prompt.replace(character_name, f"{character_name}（{full_desc}）")
    else:
        # 如果prompt中没有人物名称，则在开头添加人物描述
        enhanced_prompt = f"{character_name}（{full_desc}），{prompt}"
    
    return enhanced_prompt


def split_narration_by_closeups(narration_file_path, output_dir=None):
    """
    按人物特写拆分narration.txt文件，并融合人物描述到图片prompt中 (兼容JSON和XML)
    
    Args:
        narration_file_path (str): narration.txt文件路径
        output_dir (str): 输出目录，默认为narration.txt所在目录
        
    Returns:
        dict: 拆分结果统计信息
    """
    if output_dir is None:
        output_dir = os.path.dirname(narration_file_path)
    
    try:
        with open(narration_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return {"success": False, "error": f"读取文件失败: {str(e)}"}
    
    # 提取人物描述 (兼容JSON和XML)
    character_descriptions = extract_character_descriptions(content)
    
    # 检查是否为JSON格式
    is_json = False
    data = None
    try:
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        json_str = json_match.group(1) if json_match else content
        data = json.loads(json_str)
        if isinstance(data, dict):
            is_json = True
    except json.JSONDecodeError:
        pass
        
    split_results = {
        "success": True,
        "total_scenes": 0,
        "total_closeups": 0,
        "files_created": [],
        "character_descriptions_found": len(character_descriptions)
    }
    
    if is_json:
        # JSON处理逻辑
        scenes = data.get('scenes', [])
        split_results["total_scenes"] = len(scenes)
        
        for i, scene in enumerate(scenes):
            scene_idx = scene.get('scene_id', i+1)
            closeups = scene.get('closeups', [])
            
            for j, closeup in enumerate(closeups):
                closeup_idx = j + 1
                
                character_name = closeup.get('character_name', '')
                narration_content = closeup.get('narration', '')
                original_prompt = closeup.get('video_prompt', '')
                era_background = closeup.get('era', '')
                character_image = closeup.get('appearance', '')
                
                # 融合人物描述到prompt中
                enhanced_prompt = merge_character_description_to_prompt(
                    original_prompt, character_name, character_descriptions, character_image
                )
                
                # 处理文件名中的特殊字符
                safe_character_name = character_name.replace("/", "_").replace("\\", "_").replace(":", "_").replace("*", "_").replace("?", "_").replace("\"", "_").replace("<", "_").replace(">", "_").replace("|", "_")
                filename = f"scene_{scene_idx}_closeup_{closeup_idx}_{safe_character_name}.txt"
                output_file_path = os.path.join(output_dir, filename)
                
                # 生成输出内容
                output_content = f"""角色姓名: {character_name}
时代背景: {era_background}
角色形象: {character_image}
解说内容: {narration_content}
原始图片prompt: {original_prompt}
增强图片prompt: {enhanced_prompt}
分镜编号: {scene_idx}
特写编号: {closeup_idx}
"""
                try:
                    with open(output_file_path, 'w', encoding='utf-8') as f:
                        f.write(output_content)
                    split_results["files_created"].append(filename)
                    split_results["total_closeups"] += 1
                except Exception as e:
                    split_results["success"] = False
                    split_results["error"] = f"写入文件 {filename} 失败: {str(e)}"
                    return split_results
                    
        return split_results

    # XML处理逻辑
    # 提取所有分镜 - 修正为实际的XML标签格式
    scene_pattern = r'<分镜\d+>(.*?)</分镜\d+>'
    scene_matches = re.findall(scene_pattern, content, re.DOTALL)
    
    split_results["total_scenes"] = len(scene_matches)
    
    closeup_counter = 1
    
    for scene_idx, scene_content in enumerate(scene_matches, 1):
        # 策略1: 提取所有有 <图片特写X> 开始标签的内容
        closeup_pattern = r'<图片特写(\d+)>(.*?)(?=<图片特写\d+>|</图片特写\d+>|$)'
        tagged_closeups = re.findall(closeup_pattern, scene_content, re.DOTALL)
        
        # 策略2: 查找孤立的特写人物内容（在 </图片特写X> 之后，但不在 <图片特写X> 内）
        orphan_pattern = r'</图片特写\d+>\s*(<特写人物>.*?<图片prompt>.*?)(?=<图片特写\d+>|</图片特写\d+>|</分镜\d+>|$)'
        orphan_closeups = []
        for match in re.finditer(orphan_pattern, scene_content, re.DOTALL):
            orphan_closeups.append(match.group(1))
        
        # 合并两种匹配结果
        all_closeups = []
        
        # 添加有标签的特写
        for closeup_num, closeup_content in tagged_closeups:
            all_closeups.append((closeup_num, closeup_content, 'tagged'))
        
        # 添加孤立的特写（给它们分配虚拟编号）
        for orphan_idx, orphan_content in enumerate(orphan_closeups, 1):
            virtual_num = f"999{orphan_idx}"
            all_closeups.append((virtual_num, orphan_content, 'orphan'))
        
        for closeup_idx, (closeup_num, closeup_content, source_type) in enumerate(all_closeups, 1):
            # 提取特写人物信息
            character_match = re.search(r'<特写人物>(.*?)</特写人物>', closeup_content, re.DOTALL)
            
            if character_match:
                character_info = character_match.group(1)
            else:
                character_info = closeup_content
            
            # 提取角色姓名
            name_match = re.search(r'<角色姓名>(.*?)</角色姓名>', character_info)
            if not name_match:
                continue
            character_name = name_match.group(1).strip()
            
            # 提取时代背景（如果存在）
            era_match = re.search(r'<时代背景>(.*?)</时代背景>', character_info)
            era_background = era_match.group(1).strip() if era_match else ""
            
            # 提取角色形象（如果存在）
            image_match = re.search(r'<角色形象>(.*?)</角色形象>', character_info)
            character_image = image_match.group(1).strip() if image_match else ""
            
            # 提取解说内容
            narration_match = re.search(r'<解说内容>(.*?)</解说内容>', closeup_content)
            narration_content = narration_match.group(1).strip() if narration_match else ""
            
            # 提取图片prompt
            prompt_match = re.search(r'<图片prompt>(.*?)</图片prompt>', closeup_content)
            original_prompt = prompt_match.group(1).strip() if prompt_match else ""
            
            # 融合人物描述到prompt中
            enhanced_prompt = merge_character_description_to_prompt(
                original_prompt, character_name, character_descriptions, character_image
            )
            
            # 生成输出文件名
            safe_character_name = character_name.replace("/", "_").replace("\\", "_").replace(":", "_").replace("*", "_").replace("?", "_").replace("\"", "_").replace("<", "_").replace(">", "_").replace("|", "_")
            filename = f"scene_{scene_idx}_closeup_{closeup_idx}_{safe_character_name}.txt"
            output_file_path = os.path.join(output_dir, filename)
            
            # 生成输出内容
            output_content = f"""角色姓名: {character_name}
时代背景: {era_background}
角色形象: {character_image}
解说内容: {narration_content}
原始图片prompt: {original_prompt}
增强图片prompt: {enhanced_prompt}
分镜编号: {scene_idx}
特写编号: {closeup_idx}
"""
            
            # 写入文件
            try:
                with open(output_file_path, 'w', encoding='utf-8') as f:
                    f.write(output_content)
                
                split_results["files_created"].append(filename)
                split_results["total_closeups"] += 1
                closeup_counter += 1
                
            except Exception as e:
                split_results["success"] = False
                split_results["error"] = f"写入文件 {filename} 失败: {str(e)}"
                return split_results
    
    return split_results


def validate_data_directory(data_dir, auto_rewrite=False, auto_fix_characters=False, auto_fix_tags=False, auto_fix_structure=False):
    """
    验证数据目录下所有章节的narration.txt文件
    
    Args:
        data_dir (str): 数据目录路径
        auto_rewrite (bool): 是否自动改写超长内容
        auto_fix_characters (bool): 是否自动修复缺失的角色定义
        auto_fix_tags (bool): 是否自动修复XML标签闭合问题
        auto_fix_structure (bool): 是否自动修复XML结构问题
    """
    data_path = Path(data_dir)
    
    if not data_path.exists():
        print(f"错误: 数据目录不存在 {data_dir}")
        return
    
    if not data_path.is_dir():
        print(f"错误: {data_dir} 不是一个目录")
        return
    
    # 查找所有chapter目录
    chapter_dirs = [d for d in data_path.iterdir() if d.is_dir() and d.name.startswith('chapter_')]
    chapter_dirs.sort()
    
    if not chapter_dirs:
        print(f"警告: 在 {data_dir} 中没有找到任何chapter目录")
        return
    
    # 初始化LLM客户端（如果启用自动改写）
    client = None
    if auto_rewrite:
        if Ark is None or ARK_CONFIG is None:
            print(f"警告: LLM 功能不可用（缺少 volcenginesdkarkruntime 模块或配置）")
            print("将继续验证但不进行自动改写")
            auto_rewrite = False
        else:
            try:
                client = Ark(api_key=ARK_CONFIG['api_key'])
                print(f"已启用自动改写功能，将调用模型API改写超长内容")
            except Exception as e:
                print(f"警告: 无法初始化LLM客户端: {e}")
                print("将继续验证但不进行自动改写")
                auto_rewrite = False
    
    print(f"开始验证 {data_dir} 目录下的解说内容字数...")
    if auto_rewrite:
        print("自动改写模式: 启用")
    print("=" * 80)
    
    total_chapters = 0
    valid_chapters = 0
    issues_found = []
    rewritten_count = 0
    
    for chapter_dir in chapter_dirs:
        narration_file = chapter_dir / 'narration.txt'
        
        if not narration_file.exists():
            print(f"警告: {chapter_dir.name} 中没有找到 narration.txt 文件")
            continue
        
        total_chapters += 1
        results = validate_narration_file(str(narration_file), client, auto_rewrite, auto_fix_characters, auto_fix_tags, auto_fix_structure)
        
        print(f"\n章节: {chapter_dir.name}")
        print(f"文件: {narration_file}")
        
        chapter_valid = True
        
        # 检查第一个特写
        first_closeup = results['first_closeup']
        if first_closeup['exists']:
            status = "✓" if first_closeup['valid'] else "✗"
            rewrite_info = " (已改写)" if first_closeup['rewritten'] else ""
            print(f"第一个特写: {status} {first_closeup['char_count']}字{rewrite_info} - {first_closeup['content'][:50]}{'...' if len(first_closeup['content']) > 50 else ''}")
            if first_closeup['rewritten']:
                rewritten_count += 1
            if not first_closeup['valid']:
                chapter_valid = False
                issues_found.append(f"{chapter_dir.name} 第一个特写: {first_closeup['char_count']}字")
        else:
            print("第一个特写: ✗ 未找到解说内容")
            chapter_valid = False
            issues_found.append(f"{chapter_dir.name} 第一个特写: 未找到解说内容")
        
        # 检查第二个特写
        second_closeup = results['second_closeup']
        if second_closeup['exists']:
            status = "✓" if second_closeup['valid'] else "✗"
            rewrite_info = " (已改写)" if second_closeup['rewritten'] else ""
            print(f"第二个特写: {status} {second_closeup['char_count']}字{rewrite_info} - {second_closeup['content'][:50]}{'...' if len(second_closeup['content']) > 50 else ''}")
            if second_closeup['rewritten']:
                rewritten_count += 1
            if not second_closeup['valid']:
                chapter_valid = False
                issues_found.append(f"{chapter_dir.name} 第二个特写: {second_closeup['char_count']}字")
        else:
            print("第二个特写: ✗ 未找到解说内容")
            chapter_valid = False
            issues_found.append(f"{chapter_dir.name} 第二个特写: 未找到解说内容")
        
        # 检查总解说内容字数
        total_narration = results['total_narration']
        total_status = "✓" if total_narration['valid'] else "✗"
        total_rewrite_info = " (已重写)" if total_narration['rewritten'] else ""
        print(f"总解说字数: {total_status} {total_narration['total_char_count']}字{total_rewrite_info} (要求: 1100-1300字)")
        if total_narration['rewritten']:
            rewritten_count += 1
        if not total_narration['valid']:
            chapter_valid = False
            issues_found.append(f"{chapter_dir.name} 总解说字数: {total_narration['total_char_count']}字")
        
        # 检查特写人物验证
        character_validation = results['character_validation']
        char_status = "✓" if character_validation['valid'] else "✗"
        print(f"特写人物验证: {char_status}", end="")
        if not character_validation['valid']:
            invalid_chars = character_validation['invalid_characters']
            print(f" (未在出镜人物中定义: {', '.join(invalid_chars)})")
            chapter_valid = False
            issues_found.append(f"{chapter_dir.name} 特写人物验证: 未定义角色 {', '.join(invalid_chars)}")
        else:
            print(" (所有特写人物均已在出镜人物中定义)")
        
        # 检查XML标签验证
        tag_validation = results['tag_validation']
        tag_status = "✓" if tag_validation['valid'] else "✗"
        print(f"XML标签验证: {tag_status}", end="")
        if not tag_validation['valid']:
            print(f" (发现{len(tag_validation['errors'])}个标签问题)")
            if not tag_validation['fixed']:
                chapter_valid = False
                issues_found.append(f"{chapter_dir.name} XML标签验证: {len(tag_validation['errors'])}个标签问题")
        elif tag_validation['fixed']:
            print(" (已自动修复标签问题)")
        else:
            print(" (所有XML标签正确闭合)")
        
        # 检查XML结构验证
        if 'structure_validation' in results:
            structure_validation = results['structure_validation']
            structure_status = "✓" if structure_validation['valid'] else "✗"
            print(f"XML结构验证: {structure_status}", end="")
            if not structure_validation['valid']:
                issue_count = len(structure_validation['issues'])
                print(f" (发现{issue_count}个结构问题)")
                if not auto_fix_structure:
                    chapter_valid = False
                    issues_found.append(f"{chapter_dir.name} XML结构验证: {issue_count}个结构问题")
            else:
                print(" (XML结构完整正确)")
        
        if chapter_valid:
            valid_chapters += 1
    
    # 输出总结
    print("\n" + "=" * 80)
    print(f"验证完成!")
    print(f"总章节数: {total_chapters}")
    print(f"符合要求的章节: {valid_chapters}")
    print(f"存在问题的章节: {total_chapters - valid_chapters}")
    if auto_rewrite:
        print(f"已改写的特写数量: {rewritten_count}")
    
    if issues_found:
        print("\n发现的问题:")
        for issue in issues_found:
            print(f"  - {issue}")
        if auto_rewrite:
            print("\n建议: ")
            print("  - 分镜1的第一个和第二个特写解说字数应精准控制在30-32字之间")
            print("  - 总解说内容字数应控制在1100-1300字之间")
        else:
            print("\n建议: ")
            print("  - 分镜1的第一个和第二个特写解说字数应精准控制在30-32字之间")
            print("  - 总解说内容字数应控制在1100-1300字之间")
            print("提示: 使用 --auto-rewrite 参数可自动改写不符合要求的内容")
    else:
        print("\n所有章节的解说内容字数都符合要求！")
    
    # 执行人物特写拆分
    print("\n" + "=" * 80)
    print("开始按人物特写拆分narration.txt文件...")
    
    split_summary = {
        "total_chapters_processed": 0,
        "total_files_created": 0,
        "total_closeups": 0,
        "chapters_with_errors": []
    }
    
    for chapter_dir in chapter_dirs:
        narration_file = chapter_dir / 'narration.txt'
        
        if not narration_file.exists():
            continue
        
        print(f"\n处理章节: {chapter_dir.name}")
        split_results = split_narration_by_closeups(str(narration_file))
        
        if split_results["success"]:
            split_summary["total_chapters_processed"] += 1
            split_summary["total_files_created"] += len(split_results["files_created"])
            split_summary["total_closeups"] += split_results["total_closeups"]
            
            print(f"  ✓ 成功拆分 {split_results['total_closeups']} 个人物特写")
            print(f"  ✓ 发现 {split_results['character_descriptions_found']} 个人物描述")
            print(f"  ✓ 创建文件: {', '.join(split_results['files_created'])}")
        else:
            split_summary["chapters_with_errors"].append({
                "chapter": chapter_dir.name,
                "error": split_results.get("error", "未知错误")
            })
            print(f"  ✗ 拆分失败: {split_results.get('error', '未知错误')}")
    
    # 输出拆分总结
    print("\n" + "=" * 80)
    print("拆分完成!")
    print(f"处理章节数: {split_summary['total_chapters_processed']}")
    print(f"创建文件数: {split_summary['total_files_created']}")
    print(f"总特写数量: {split_summary['total_closeups']}")
    
    if split_summary["chapters_with_errors"]:
        print(f"拆分失败章节: {len(split_summary['chapters_with_errors'])}")
        for error_info in split_summary["chapters_with_errors"]:
            print(f"  - {error_info['chapter']}: {error_info['error']}")
    else:
        print("所有章节都成功完成拆分！")

def main():
    """
    主函数
    """
    import argparse
    
    parser = argparse.ArgumentParser(description='解说内容字数验证和自动改写脚本')
    parser.add_argument('data_dir', help='数据目录路径，例如: data/007')
    parser.add_argument('--auto-fix', action='store_true', 
                       help='启用自动修复功能，包括改写超长内容和添加缺失的角色定义')
    # 保持向后兼容性
    parser.add_argument('--auto-rewrite', action='store_true', 
                       help='启用自动改写功能（已合并到--auto-fix中，保留用于兼容性）')
    parser.add_argument('--auto-fix-characters', action='store_true',
                       help='启用自动修复角色功能（已合并到--auto-fix中，保留用于兼容性）')
    parser.add_argument('--auto-fix-tags', action='store_true',
                       help='启用自动修复XML标签功能（已合并到--auto-fix中，保留用于兼容性）')
    parser.add_argument('--auto-fix-structure', action='store_true',
                       help='启用自动修复XML结构功能（已合并到--auto-fix中，保留用于兼容性）')
    
    # 兼容旧的命令行格式
    if len(sys.argv) == 2 and not sys.argv[1].startswith('-'):
        # 旧格式: python validate_narration.py data/xxx - 只生成 scene 文件，不启用 LLM 修复
        data_dir = sys.argv[1]
        auto_rewrite = False  # 默认不启用（需要 LLM）
        auto_fix_characters = False  # 默认不启用（需要 LLM）
        auto_fix_tags = False  # 默认不启用
        auto_fix_structure = False  # 默认不启用（需要 LLM）
        print("提示: 将生成 scene 文件（不启用 LLM 自动修复功能）")
    else:
        # 新格式: python validate_narration.py data/xxx --auto-fix
        args = parser.parse_args()
        data_dir = args.data_dir
        
        # 如果使用了新的--auto-fix参数，或者使用了旧的参数，都启用相应功能
        auto_rewrite = args.auto_fix or args.auto_rewrite
        auto_fix_characters = args.auto_fix or args.auto_fix_characters
        auto_fix_tags = args.auto_fix or args.auto_fix_tags  # XML标签修复功能集成到--auto-fix中
        auto_fix_structure = args.auto_fix or args.auto_fix_structure  # XML结构修复功能集成到--auto-fix中
        
        # 如果使用了旧参数，给出提示
        if args.auto_rewrite or args.auto_fix_characters or args.auto_fix_tags or args.auto_fix_structure:
            print("提示: --auto-rewrite、--auto-fix-characters、--auto-fix-tags 和 --auto-fix-structure 参数已合并为 --auto-fix")
            print("建议使用: python validate_narration.py data/xxx --auto-fix")
    
    validate_data_directory(data_dir, auto_rewrite, auto_fix_characters, auto_fix_tags, auto_fix_structure)



def fix_incomplete_closeups_by_scene(client, content):
    """
    按分镜修复不完整的图片特写，使用LLM根据模板补全缺失的标签 (兼容JSON和XML)
    
    Args:
        client: Ark客户端实例
        content (str): narration.txt文件的完整内容
        
    Returns:
        tuple: (修复后的内容, 是否有修复)
    """
    has_fixes = False
    fixed_content = content
    
    # 尝试检测JSON
    is_json = False
    try:
        json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        json_str = json_match.group(1) if json_match else content
        data = json.loads(json_str)
        if isinstance(data, dict):
            is_json = True
            modified_data = data
    except json.JSONDecodeError:
        pass

    if is_json:
        # JSON处理逻辑
        scenes = modified_data.get('scenes', [])
        for i, scene in enumerate(scenes):
            scene_num = scene.get('scene_id', i+1)
            closeups = scene.get('closeups', [])
            
            scene_needs_fix = False
            for j, closeup in enumerate(closeups):
                closeup_num = j + 1
                
                # 检查是否缺少必需字段
                has_character = 'character_name' in closeup
                has_narration = 'narration' in closeup
                has_prompt = 'video_prompt' in closeup or 'image_prompt' in closeup
                
                if not (has_character and has_narration and has_prompt):
                    print(f"  发现分镜{scene_num}特写{closeup_num}不完整: 角色={has_character}, 解说={has_narration}, Prompt={has_prompt}")
                    scene_needs_fix = True
                    break
            
            if scene_needs_fix:
                print(f"  使用LLM修复分镜{scene_num}...")
                # 构造修复prompt for JSON
                prompt = f"""请修复以下分镜内容的JSON结构，确保每个closeups都包含完整的字段：character_name, narration, video_prompt
                
                要求：
                1. 保持原有的图片特写数量和编号
                2. 如果缺少character_name，根据video_prompt中的角色信息补充
                3. 如果缺少narration，根据video_prompt生成约55字的解说
                4. 保持原有内容不变，只补充缺失的字段
                5. 只返回修复后的分镜JSON对象，不要markdown代码块
                
                原分镜内容：
                {json.dumps(scene, ensure_ascii=False, indent=2)}
                
                修复后："""
                
                try:
                    resp = client.chat.completions.create(
                        model="doubao-seed-1-6-flash-250715",
                        messages=[{"content": prompt, "role": "user"}],
                    )
                    fixed_scene_str = resp.choices[0].message.content.strip()
                    fixed_scene_str = clean_llm_output(fixed_scene_str)
                    fixed_scene = json.loads(fixed_scene_str)
                    
                    scenes[i] = fixed_scene
                    has_fixes = True
                    print(f"  分镜{scene_num}修复完成")
                except Exception as e:
                    print(f"  分镜{scene_num}修复失败: {e}")
        
        if has_fixes:
            return json.dumps(modified_data, ensure_ascii=False, indent=2), True
        return content, False

    # XML处理逻辑
    # 模板参考
    template = """<图片特写X>
<特写人物>
<角色姓名>角色名</角色姓名>
</特写人物>
<解说内容>约55字的解说内容...</解说内容>
<图片prompt>详细的图片描述...</图片prompt>
</图片特写X>"""
    
    # 提取所有分镜
    scene_pattern = r'(<分镜\d+>)(.*?)(</分镜\d+>)'
    scenes = re.finditer(scene_pattern, content, re.DOTALL)
    
    for scene_match in scenes:
        scene_start_tag = scene_match.group(1)
        scene_content = scene_match.group(2)
        scene_end_tag = scene_match.group(3)
        scene_number = re.search(r'分镜(\d+)', scene_start_tag).group(1)
        
        print(f"检查{scene_start_tag}...")
        
        # 检查这个分镜中的图片特写是否完整
        closeup_pattern = r'<图片特写(\d+)>(.*?)</图片特写\1>'
        closeups = list(re.finditer(closeup_pattern, scene_content, re.DOTALL))
        
        scene_needs_fix = False
        for closeup_match in closeups:
            closeup_content = closeup_match.group(2)
            closeup_number = closeup_match.group(1)
            
            # 检查是否缺少必需标签
            has_character = '<特写人物>' in closeup_content and '</特写人物>' in closeup_content
            has_narration = '<解说内容>' in closeup_content and '</解说内容>' in closeup_content
            has_prompt = '<图片prompt>' in closeup_content and '</图片prompt>' in closeup_content
            
            if not (has_character and has_narration and has_prompt):
                print(f"  发现<图片特写{closeup_number}>不完整: 特写人物={has_character}, 解说内容={has_narration}, 图片prompt={has_prompt}")
                scene_needs_fix = True
                break
        
        # 如果分镜需要修复，使用LLM修复整个分镜
        if scene_needs_fix:
            print(f"  使用LLM修复{scene_start_tag}...")
            
            prompt = f"""请修复以下分镜内容，确保每个<图片特写X>都包含完整的三个标签：<特写人物>、<解说内容>、<图片prompt>

参考模板格式：
{template}

要求：
1. 保持原有的图片特写数量和编号
2. 如果缺少<特写人物>，根据<图片prompt>中的角色信息补充
3. 如果缺少<解说内容>，根据<图片prompt>生成约55字的解说
4. 保持原有内容不变，只补充缺失的标签
5. 只返回修复后的分镜内容，不要解释

原分镜内容：
{scene_start_tag}
{scene_content}
{scene_end_tag}

修复后："""
            
            try:
                resp = client.chat.completions.create(
                    model="doubao-seed-1-6-flash-250715",
                    messages=[
                        {
                            "content": prompt,
                            "role": "user"
                        }
                    ],
                )
                
                fixed_scene = resp.choices[0].message.content.strip()
                fixed_scene = clean_llm_output(fixed_scene)
                
                # 替换原分镜内容
                original_scene = scene_match.group(0)
                fixed_content = fixed_content.replace(original_scene, fixed_scene)
                has_fixes = True
                print(f"  {scene_start_tag}修复完成")
                
            except Exception as e:
                print(f"  {scene_start_tag}修复失败: {e}")
    
    return fixed_content, has_fixes


class StructureValidator:
    """
    基于narration_example.j2模板的严格结构验证器
    """
    def __init__(self, client=None):
        self.client = client
        # 定义必要的标签结构
        self.required_role_tags = [
            '姓名', '角色类型', '性别', '年龄段', 
            '外貌特征', '古代形象'  # 简化检查，只检查一级标签
        ]
        self.required_closeup_tags = [
            '特写人物', '解说内容', '图片prompt', '视频prompt'
        ]
        self.required_character_info_tags = [
            '角色姓名', '时代背景', '角色形象'
        ]

    def get_original_content(self, narration_path):
        """尝试获取对应的原始小说内容"""
        try:
            original_path = os.path.join(os.path.dirname(narration_path), 'original_content.txt')
            if os.path.exists(original_path):
                with open(original_path, 'r', encoding='utf-8') as f:
                    return f.read()
        except Exception:
            pass
        return ""

    def validate_and_fix(self, content, narration_path):
        """
        验证并修复内容结构
        Returns: (fixed_content, is_updated)
        """
        # 尝试检测JSON
        json_data = None
        is_json = False
        try:
            json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
            json_str = json_match.group(1) if json_match else content
            data = json.loads(json_str)
            if isinstance(data, dict):
                json_data = data
                is_json = True
        except json.JSONDecodeError:
            pass

        original_content_text = self.get_original_content(narration_path)
        
        if is_json:
            # JSON处理逻辑
            current_data = json_data
            is_updated = False
            
            # 1. 验证头部信息 (JSON)
            current_data, updated = self._validate_fix_header_json(current_data, original_content_text)
            if updated: is_updated = True
            
            # 2. 验证出镜人物 (JSON)
            current_data, updated = self._validate_fix_characters_json(current_data, original_content_text)
            if updated: is_updated = True
            
            # 3. 验证分镜 (JSON)
            current_data, updated = self._validate_fix_scenes_json(current_data, original_content_text)
            if updated: is_updated = True
            
            if is_updated:
                # 返回JSON字符串
                new_json_str = json.dumps(current_data, ensure_ascii=False, indent=2)
                if '```json' in content:
                    return f"```json\n{new_json_str}\n```", True
                return new_json_str, True
            return content, False

        # XML处理逻辑 -> 尝试转换为JSON
        print("检测到XML格式，尝试转换为JSON...")
        json_data = self._convert_xml_to_json(content)
        
        if json_data:
            print("XML转换为JSON成功，进行JSON格式验证...")
            # 转换成功后，继续使用JSON验证逻辑
            current_data = json_data
            is_updated = True # 格式改变视为更新
            
            # 1. 验证头部信息 (JSON)
            current_data, updated = self._validate_fix_header_json(current_data, original_content_text)
            if updated: is_updated = True
            
            # 2. 验证出镜人物 (JSON)
            current_data, updated = self._validate_fix_characters_json(current_data, original_content_text)
            if updated: is_updated = True
            
            # 3. 验证分镜 (JSON)
            current_data, updated = self._validate_fix_scenes_json(current_data, original_content_text)
            if updated: is_updated = True
            
            # 返回JSON字符串
            new_json_str = json.dumps(current_data, ensure_ascii=False, indent=2)
            return new_json_str, True
            
        else:
            print("XML转换JSON失败，保留原格式...")
            # XML处理逻辑 (保留作为最后的fallback)
            current_content = content
            is_updated = False
            
            # 1. 验证头部信息
            current_content, updated = self._validate_fix_header(current_content, original_content_text)
            if updated: is_updated = True
        
            # 2. 验证出镜人物
            current_content, updated = self._validate_fix_characters(current_content, original_content_text)
            if updated: is_updated = True
        
            # 3. 验证分镜 (1-7)
            current_content, updated = self._validate_fix_scenes(current_content, original_content_text)
            if updated: is_updated = True
        
            return current_content, is_updated

    def _convert_xml_to_json(self, content):
        """将XML格式内容转换为JSON对象"""
        data = {}
        
        # 1. Header
        style_match = re.search(r'<章节风格>(.*?)</章节风格>', content)
        art_match = re.search(r'<绘画风格>(.*?)</绘画风格>', content)
        if style_match: data['chapter_style'] = style_match.group(1).strip()
        if art_match: data['art_style'] = art_match.group(1).strip()
        
        # 2. Characters
        characters = []
        char_block_match = re.search(r'<出镜人物>(.*?)</出镜人物>', content, re.DOTALL)
        if char_block_match:
            char_block = char_block_match.group(1)
            # Find all role tags like <角色1>...
            role_matches = re.finditer(r'<角色(\d+)>(.*?)</角色\1>', char_block, re.DOTALL)
            for match in role_matches:
                role_content = match.group(2)
                char_data = {}
                
                name_match = re.search(r'<姓名>(.*?)</姓名>', role_content)
                if name_match: char_data['name'] = name_match.group(1).strip()
                
                role_type_match = re.search(r'<角色类型>(.*?)</角色类型>', role_content)
                if role_type_match: char_data['role_type'] = role_type_match.group(1).strip()
                
                gender_match = re.search(r'<性别>(.*?)</性别>', role_content)
                if gender_match: char_data['gender'] = gender_match.group(1).strip()
                
                age_match = re.search(r'<年龄段>(.*?)</年龄段>', role_content)
                if age_match: char_data['age_group'] = age_match.group(1).strip()
                
                # Appearance
                app_match = re.search(r'<外貌特征>(.*?)</外貌特征>', role_content, re.DOTALL)
                if app_match:
                    app_content = app_match.group(1)
                    app_data = {}
                    h_style = re.search(r'<发型>(.*?)</发型>', app_content)
                    if h_style: app_data['hair_style'] = h_style.group(1).strip()
                    h_color = re.search(r'<发色>(.*?)</发色>', app_content)
                    if h_color: app_data['hair_color'] = h_color.group(1).strip()
                    facial = re.search(r'<面部特征>(.*?)</面部特征>', app_content)
                    if facial: app_data['facial_features'] = facial.group(1).strip()
                    body = re.search(r'<身材特征>(.*?)</身材特征>', app_content)
                    if body: app_data['body_features'] = body.group(1).strip()
                    marks = re.search(r'<特殊标记>(.*?)</特殊标记>', app_content)
                    if marks: app_data['special_marks'] = marks.group(1).strip()
                    char_data['appearance'] = app_data
                
                # Clothing
                # Try modern first, then ancient
                modern_match = re.search(r'<现代形象>(.*?)</现代形象>', role_content, re.DOTALL)
                ancient_match = re.search(r'<古代形象>(.*?)</古代形象>', role_content, re.DOTALL)
                
                clothing_content = None
                if modern_match:
                    clothing_content = modern_match.group(1)
                elif ancient_match:
                    clothing_content = ancient_match.group(1)
                
                if clothing_content:
                    cloth_data = {}
                    top = re.search(r'<上衣>(.*?)</上衣>', clothing_content)
                    if top: cloth_data['top'] = top.group(1).strip()
                    bottom = re.search(r'<下装>(.*?)</下装>', clothing_content)
                    if bottom: cloth_data['bottom'] = bottom.group(1).strip()
                    acc = re.search(r'<配饰>(.*?)</配饰>', clothing_content)
                    if acc: cloth_data['accessories'] = acc.group(1).strip()
                    char_data['clothing_style'] = cloth_data
                
                characters.append(char_data)
        
        data['characters'] = characters
        
        # 3. Scenes
        scenes = []
        scene_matches = re.finditer(r'<分镜(\d+)>(.*?)</分镜\1>', content, re.DOTALL)
        for match in scene_matches:
            try:
                scene_id = int(match.group(1))
            except ValueError:
                continue
            scene_content = match.group(2)
            scene_data = {'scene_id': scene_id, 'closeups': []}
            
            closeup_matches = re.finditer(r'<图片特写(\d+)>(.*?)</图片特写\1>', scene_content, re.DOTALL)
            for c_match in closeup_matches:
                c_content = c_match.group(2)
                closeup_data = {}
                
                # Character info inside closeup
                char_info_match = re.search(r'<特写人物>(.*?)</特写人物>', c_content, re.DOTALL)
                if char_info_match:
                    char_info = char_info_match.group(1)
                    c_name = re.search(r'<角色姓名>(.*?)</角色姓名>', char_info)
                    if c_name: closeup_data['character_name'] = c_name.group(1).strip()
                    era = re.search(r'<时代背景>(.*?)</时代背景>', char_info)
                    if era: closeup_data['era'] = era.group(1).strip()
                
                narration = re.search(r'<解说内容>(.*?)</解说内容>', c_content)
                if narration: closeup_data['narration'] = narration.group(1).strip()
                
                img_prompt = re.search(r'<图片prompt>(.*?)</图片prompt>', c_content)
                if img_prompt: closeup_data['image_prompt'] = img_prompt.group(1).strip()
                
                vid_prompt = re.search(r'<视频prompt>(.*?)</视频prompt>', c_content)
                if vid_prompt: closeup_data['video_prompt'] = vid_prompt.group(1).strip()
                # If no video prompt, copy image prompt
                elif 'image_prompt' in closeup_data:
                    closeup_data['video_prompt'] = closeup_data['image_prompt']
                
                scene_data['closeups'].append(closeup_data)
            
            scenes.append(scene_data)
            
        data['scenes'] = scenes
        
        # Simple validation
        if not data['scenes'] and not data['characters']:
            return None
            
        return data

    def _validate_fix_header_json(self, data, context):
        """验证并修复头部信息 (JSON)"""
        updated = False
        if 'chapter_style' not in data or 'art_style' not in data:
            if not self.client:
                print("  警告: JSON头部信息缺失但无LLM客户端，跳过修复")
                return data, False
            
            print("  修复JSON头部信息...")
            prompt = f"""请为以下小说章节生成头部信息（章节风格和绘画风格）。
章节风格枚举：通用/悬疑
绘画风格枚举：写实

小说内容：
{context[:1000]}...

返回JSON格式：
{{
  "chapter_style": "...",
  "art_style": "..."
}}
"""
            try:
                resp = self.client.chat.completions.create(
                    model="doubao-seed-1-6-flash-250715",
                    messages=[{"role": "user", "content": prompt}]
                )
                resp_content = resp.choices[0].message.content.strip()
                resp_content = clean_llm_output(resp_content)
                # Extract JSON
                json_match = re.search(r'```json\s*(.*?)\s*```', resp_content, re.DOTALL)
                if json_match:
                    resp_content = json_match.group(1)
                
                header_data = json.loads(resp_content)
                data['chapter_style'] = header_data.get('chapter_style', '通用')
                data['art_style'] = header_data.get('art_style', '写实')
                updated = True
            except Exception as e:
                print(f"  修复JSON头部信息失败: {e}")
        
        return data, updated

    def _validate_fix_characters_json(self, data, context):
        """验证并修复出镜人物 (JSON)"""
        updated = False
        if 'characters' not in data or not isinstance(data['characters'], list) or len(data['characters']) == 0:
            return self._regenerate_characters_json(data, context)
        
        # Check required fields for each character
        for char in data['characters']:
            if 'name' not in char or 'role_type' not in char:
                return self._regenerate_characters_json(data, context)
        
        return data, False

    def _regenerate_characters_json(self, data, context):
        if not self.client:
            return data, False
        
        print("  重新生成JSON出镜人物模块...")
        prompt = f"""请根据小说内容生成出镜人物列表。
要求返回JSON格式：
{{
  "characters": [
    {{
      "name": "...",
      "role_type": "...",
      "gender": "...",
      "age_group": "...",
      "appearance": {{
        "hair_style": "...",
        "hair_color": "...",
        "facial_features": "...",
        "body_features": "...",
        "special_marks": "..."
      }},
      "ancient_look": {{
        "upper_wear": "...",
        "lower_wear": "...",
        "accessories": "..."
      }}
    }},
    ...
  ]
}}

小说内容：
{context[:2000]}...
"""
        try:
            resp = self.client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[{"role": "user", "content": prompt}]
            )
            content = resp.choices[0].message.content.strip()
            content = clean_llm_output(content)
            
            # Extract JSON
            json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
            if json_match:
                content = json_match.group(1)
            
            new_data = json.loads(content)
            if 'characters' in new_data:
                data['characters'] = new_data['characters']
                return data, True
            return data, False
        except Exception as e:
            print(f"  重新生成JSON出镜人物失败: {e}")
            return data, False



    def _validate_fix_scenes_json(self, data, context):
        """验证并修复分镜 (JSON)"""
        updated = False
        if 'scenes' not in data or not isinstance(data['scenes'], list):
            data['scenes'] = []
        
        # Ensure we have 7 scenes
        current_scenes = {s.get('scene_id'): s for s in data['scenes'] if 'scene_id' in s}
        
        for i in range(1, 8):
            needs_regen = False
            if i not in current_scenes:
                print(f"  JSON缺失分镜{i}，准备生成...")
                needs_regen = True
            else:
                scene = current_scenes[i]
                closeups = scene.get('closeups', [])
                if len(closeups) != 3:
                    print(f"  分镜{i}特写数量不正确({len(closeups)})，准备重生成...")
                    needs_regen = True
                else:
                    # Check fields
                    for closeup in closeups:
                        if 'character_name' not in closeup or 'narration' not in closeup or 'video_prompt' not in closeup:
                             print(f"  分镜{i}特写缺失必要字段，准备重生成...")
                             needs_regen = True
                             break
            
            if needs_regen:
                new_scene = self._regenerate_scene_json(i, context, data)
                if new_scene:
                    # Update or append
                    # Remove old scene if exists
                    data['scenes'] = [s for s in data['scenes'] if s.get('scene_id') != i]
                    data['scenes'].append(new_scene)
                    # Sort scenes
                    data['scenes'].sort(key=lambda x: x.get('scene_id', 0))
                    # Update cache
                    current_scenes[i] = new_scene
                    updated = True
        
        return data, updated

    def _regenerate_scene_json(self, scene_num, context, full_data):
        if not self.client:
            return None
            
        # Extract characters as reference
        char_block = json.dumps(full_data.get('characters', []), ensure_ascii=False, indent=2)
        
        print(f"  正在重新生成JSON分镜{scene_num}...")
        prompt = f"""请为小说章节生成第{scene_num}个分镜内容。
严格按照以下JSON格式（包含3个特写）：
{{
  "scene_id": {scene_num},
  "closeups": [
    {{
      "character_name": "...",
      "era": "...", 
      "appearance": "...",
      "narration": "...",
      "video_prompt": "...",
      "image_prompt": "..."
    }},
    ... (共3个)
  ]
}}

参考出镜人物：
{char_block}

小说内容片段：
{context[:3000]}...
"""
        try:
            resp = self.client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[{"role": "user", "content": prompt}]
            )
            content = resp.choices[0].message.content.strip()
            content = clean_llm_output(content)
            
            # Extract JSON
            json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
            if json_match:
                content = json_match.group(1)
                
            new_scene = json.loads(content)
            # Ensure scene_id is correct
            new_scene['scene_id'] = scene_num
            return new_scene
        except Exception as e:
            print(f"  重生成JSON分镜{scene_num}失败: {e}")
            return None

    def _validate_fix_header(self, content, context):
        """验证并修复头部信息"""
        # 检查章节风格和绘画风格
        has_style = re.search(r'<章节风格>.*?</章节风格>', content, re.DOTALL)
        has_art = re.search(r'<绘画风格>.*?</绘画风格>', content, re.DOTALL)
        
        if has_style and has_art:
            return content, False
            
        if not self.client:
            print("  警告: 头部信息缺失但无LLM客户端，跳过修复")
            return content, False

        print("  修复头部信息...")
        prompt = f"""请为以下小说章节生成头部信息，必须包含<章节风格>和<绘画风格>。
章节风格枚举：通用/悬疑
绘画风格枚举：写实

小说内容：
{context[:1000]}...

返回格式：
<章节风格>...</章节风格>
<绘画风格>...</绘画风格>
"""
        try:
            resp = self.client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[{"role": "user", "content": prompt}]
            )
            header = resp.choices[0].message.content.strip()
            header = clean_llm_output(header)
            
            # 插入到开头
            if '<第' in content:
                chapter_tag = re.search(r'<第.*?章节>', content).group(0)
                new_content = content.replace(chapter_tag, f"{chapter_tag}\n{header}")
            else:
                new_content = header + "\n" + content
            return new_content, True
        except Exception as e:
            print(f"  修复头部信息失败: {e}")
            return content, False

    def _validate_fix_characters(self, content, context):
        """验证并修复出镜人物"""
        char_block_match = re.search(r'<出镜人物>(.*?)</出镜人物>', content, re.DOTALL)
        if not char_block_match:
            # 缺失整个出镜人物块
            return self._regenerate_characters(content, context)
            
        char_block = char_block_match.group(1)
        roles = re.findall(r'<角色\d+>', char_block)
        
        if not roles:
            return self._regenerate_characters(content, context)
            
        # 检查每个角色的必要标签
        needs_fix = False
        for role_tag in roles:
            role_num = re.search(r'\d+', role_tag).group(0)
            role_content_match = re.search(f'<{role_tag}>(.*?)</{role_tag}>', char_block, re.DOTALL)
            if not role_content_match:
                needs_fix = True
                break
            
            role_content = role_content_match.group(1)
            for tag in self.required_role_tags:
                if f'<{tag}>' not in role_content:
                    needs_fix = True
                    break
            if needs_fix: break
            
        if needs_fix:
            return self._regenerate_characters(content, context)
            
        return content, False

    def _regenerate_characters(self, content, context):
        if not self.client:
            print("  警告: 出镜人物结构错误但无LLM客户端，跳过修复")
            return content, False
            
        print("  重新生成出镜人物模块...")
        prompt = f"""请根据小说内容生成<出镜人物>模块。
要求格式如下：
<出镜人物>
<角色1>
<姓名>...</姓名>
<角色类型>...</角色类型>
<性别>...</性别>
<年龄段>...</年龄段>
<外貌特征>
<发型>...</发型>
<发色>...</发色>
<面部特征>...</面部特征>
<身材特征>...</身材特征>
<特殊标记>...</特殊标记>
</外貌特征>
<古代形象>
<上衣>...</上衣>
<下装>...</下装>
<配饰>...</配饰>
</古代形象>
</角色1>
...
</出镜人物>

小说内容：
{context[:2000]}...
"""
        try:
            resp = self.client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[{"role": "user", "content": prompt}]
            )
            new_chars = resp.choices[0].message.content.strip()
            new_chars = clean_llm_output(new_chars)
            
            # 提取纯净的<出镜人物>块
            match = re.search(r'<出镜人物>.*?</出镜人物>', new_chars, re.DOTALL)
            if match:
                new_chars = match.group(0)
            
            # 替换或插入
            if '<出镜人物>' in content:
                content = re.sub(r'<出镜人物>.*?</出镜人物>', new_chars, content, flags=re.DOTALL)
            else:
                # 插入到风格标签后
                style_match = re.search(r'<绘画风格>.*?</绘画风格>', content)
                if style_match:
                    pos = style_match.end()
                    content = content[:pos] + "\n" + new_chars + content[pos:]
                else:
                    content = new_chars + "\n" + content
            return content, True
        except Exception as e:
            print(f"  重生成出镜人物失败: {e}")
            return content, False

    def _validate_fix_scenes(self, content, context):
        """验证并修复分镜 (1-7)"""
        updated = False
        for i in range(1, 8):
            scene_tag = f'分镜{i}'
            scene_pattern = f'<{scene_tag}>(.*?)</{scene_tag}>'
            scene_match = re.search(scene_pattern, content, re.DOTALL)
            
            needs_regen = False
            if not scene_match:
                print(f"  缺失{scene_tag}，准备生成...")
                needs_regen = True
            else:
                scene_content = scene_match.group(1)
                # 检查是否有3个特写
                closeups = re.findall(r'<图片特写\d+>', scene_content)
                if len(closeups) != 3:
                    print(f"  {scene_tag}特写数量不正确(当前{len(closeups)}个)，准备重生成...")
                    needs_regen = True
                else:
                    # 检查特写内部结构
                    for j in range(1, 4):
                        closeup_tag = f'图片特写{j}'
                        closeup_pattern = f'<{closeup_tag}>(.*?)</{closeup_tag}>'
                        closeup_match = re.search(closeup_pattern, scene_content, re.DOTALL)
                        if not closeup_match:
                            needs_regen = True
                            break
                        
                        c_content = closeup_match.group(1)
                        # 检查必要标签
                        for tag in self.required_closeup_tags:
                            if f'<{tag}>' not in c_content:
                                print(f"  {scene_tag}{closeup_tag}缺失<{tag}>，准备重生成...")
                                needs_regen = True
                                break
                        
                        # 检查特写人物内部标签
                        char_info_match = re.search(r'<特写人物>(.*?)</特写人物>', c_content, re.DOTALL)
                        if char_info_match:
                            char_info = char_info_match.group(1)
                            for tag in self.required_character_info_tags:
                                if f'<{tag}>' not in char_info:
                                    print(f"  {scene_tag}{closeup_tag}特写人物缺失<{tag}>，准备重生成...")
                                    needs_regen = True
                                    break
                        else:
                            needs_regen = True
                            
                        if needs_regen: break

            if needs_regen:
                new_scene = self._regenerate_scene(i, context, content) # content passed for character context
                if new_scene:
                    if f'<{scene_tag}>' in content:
                        content = re.sub(f'<{scene_tag}>.*?</{scene_tag}>', new_scene, content, flags=re.DOTALL)
                    else:
                        # Append to end or after previous scene
                        if i > 1:
                            prev_scene = f'</分镜{i-1}>'
                            if prev_scene in content:
                                content = content.replace(prev_scene, f"{prev_scene}\n{new_scene}")
                            else:
                                content += f"\n{new_scene}"
                        else:
                            # Scene 1, append after characters
                            char_end = '</出镜人物>'
                            if char_end in content:
                                content = content.replace(char_end, f"{char_end}\n{new_scene}")
                            else:
                                content += f"\n{new_scene}"
                    updated = True
        
        return content, updated

    def _regenerate_scene(self, scene_num, context, full_narration):
        if not self.client:
            print(f"  警告: {scene_num}结构错误但无LLM客户端，跳过修复")
            return None
            
        # 提取出镜人物作为参考
        char_block = ""
        match = re.search(r'<出镜人物>.*?</出镜人物>', full_narration, re.DOTALL)
        if match:
            char_block = match.group(0)

        print(f"  正在重新生成分镜{scene_num}...")
        prompt = f"""请为小说章节生成第{scene_num}个分镜内容。
严格按照以下格式（包含3个特写）：
<分镜{scene_num}>
<图片特写1>
<特写人物>
<角色姓名>...</角色姓名>
<时代背景>...</时代背景>
<角色形象>...</角色形象>
</特写人物>
<解说内容>...</解说内容>
<图片prompt>...</图片prompt>
<视频prompt>...</视频prompt>
</图片特写1>
<图片特写2>
...
<图片特写3>
...
</分镜{scene_num}>

参考出镜人物：
{char_block}

小说内容片段：
{context[:3000]}...
"""
        try:
            resp = self.client.chat.completions.create(
                model="doubao-seed-1-6-flash-250715",
                messages=[{"role": "user", "content": prompt}]
            )
            new_scene = resp.choices[0].message.content.strip()
            new_scene = clean_llm_output(new_scene)
            # 提取纯净的分镜块
            tag = f"分镜{scene_num}"
            match = re.search(f'<{tag}>.*?</{tag}>', new_scene, re.DOTALL)
            if match:
                return match.group(0)
            return new_scene
        except Exception as e:
            print(f"  重生成分镜{scene_num}失败: {e}")
            return None



if __name__ == "__main__":
    main()