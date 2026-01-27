#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
独立的语音生成脚本
从脚本文件生成语音和时间戳文件

使用方法:
python video_scripts/20251124v1/gen_audio.py data/xxx
"""

import os
import sys
import re
import json
import argparse
from datetime import datetime

# 添加项目根目录到Python路径
# 当前文件路径: video_scripts/20251124v1/gen_audio.py
# 项目根目录: video_scripts/20251124v1/gen_audio.py -> ../../
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(current_dir))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加src目录到路径
src_dir = os.path.join(project_root, 'src')
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from config.config import TTS_CONFIG
from src.voice.gen_voice import VoiceGenerator

def clean_text_for_tts(text):
    """
    清理文本用于TTS生成，移除括号内的内容和&符号
    
    Args:
        text: 原始文本
    
    Returns:
        str: 清理后的文本
    """
    # 移除各种括号及其内容
    text = re.sub(r'\([^)]*\)', '', text)  # 移除圆括号内容
    text = re.sub(r'\[[^\]]*\]', '', text)  # 移除方括号内容
    text = re.sub(r'\{[^}]*\}', '', text)  # 移除花括号内容
    text = re.sub(r'（[^）]*）', '', text)  # 移除中文圆括号内容
    text = re.sub(r'【[^】]*】', '', text)  # 移除中文方括号内容
    
    # 移除&符号
    text = text.replace('&', '')
    
    # 清理多余的空格
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def _convert_xml_to_json(content):
    """
    将XML格式内容转换为JSON对象 (仅提取解说内容所需结构)
    
    Args:
        content: XML格式的字符串内容
        
    Returns:
        dict: 转换后的JSON对象
    """
    data = {"scenes": []}
    
    try:
        import re
        
        # 尝试提取所有场景
        # 注意：这里假设XML结构是 <场景>...</场景>
        scene_matches = re.findall(r'<场景>(.*?)</场景>', content, re.DOTALL)
        
        if scene_matches:
            for scene_content in scene_matches:
                scene = {"closeups": []}
                
                # 在场景中提取分镜
                # 注意：这里假设XML结构是 <分镜>...</分镜>
                closeup_matches = re.findall(r'<分镜>(.*?)</分镜>', scene_content, re.DOTALL)
                
                for closeup_content in closeup_matches:
                    closeup = {}
                    # 提取解说内容
                    narration_match = re.search(r'<解说内容>(.*?)</解说内容>', closeup_content, re.DOTALL)
                    if narration_match:
                        closeup["narration"] = narration_match.group(1).strip()
                        # 只有当有解说内容时才添加
                        scene["closeups"].append(closeup)
                
                if scene["closeups"]:
                    data["scenes"].append(scene)
        
        # 如果通过标准结构没有提取到数据（可能是旧的扁平格式），尝试直接提取所有解说内容
        if not data["scenes"]:
            narration_matches = re.findall(r'<解说内容>(.*?)</解说内容>', content, re.DOTALL)
            if narration_matches:
                # 创建一个虚拟场景包含所有解说
                scene = {"closeups": []}
                for narration in narration_matches:
                    scene["closeups"].append({"narration": narration.strip()})
                data["scenes"].append(scene)
                
        return data
    except Exception as e:
        print(f"XML转JSON失败: {e}")
        return {"scenes": []}

def extract_narration_content(narration_file_path):
    """
    从narration.txt文件中提取解说内容 (JSON模式)
    
    Args:
        narration_file_path: narration.txt文件路径
    
    Returns:
        list: 解说内容列表
    """
    narration_contents = []
    
    try:
        if not os.path.exists(narration_file_path):
            print(f"警告: narration.txt文件不存在: {narration_file_path}")
            return narration_contents
        
        with open(narration_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 尝试解析JSON
        data = None
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # 如果不是JSON，可能是旧格式或包含JSON markdown块
            import re
            json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
            if json_match:
                try:
                    data = json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass
            
            if data is None:
                # 兼容旧的XML格式，转换为JSON结构
                if '<解说内容>' in content:
                    print(f"提示: 检测到旧版XML格式，尝试转换为JSON结构")
                    data = _convert_xml_to_json(content)
                else:
                    print(f"警告: 无法解析文件内容: {narration_file_path}")
                    return narration_contents

        # 从JSON结构中提取解说内容
        if data:
            scenes = data.get('scenes', [])
            for scene in scenes:
                closeups = scene.get('closeups', [])
                for closeup in closeups:
                    narration = closeup.get('narration', '').strip()
                    if narration:
                        narration_contents.append(narration)
        
        print(f"从 {narration_file_path} 中提取到 {len(narration_contents)} 段解说内容")
        return narration_contents
        
    except Exception as e:
        print(f"提取解说内容时发生错误: {e}")
        return narration_contents

def generate_single_narration_voice(voice_generator, chapter_dir, chapter_name, narration_text, index):
    """
    生成单个解说内容的语音
    
    Args:
        voice_generator: 语音生成器实例
        chapter_dir: 章节目录
        chapter_name: 章节名称
        narration_text: 解说文本
        index: 解说索引
    
    Returns:
        dict: 生成结果
    """
    try:
        # 清理文本用于TTS
        clean_narration = clean_text_for_tts(narration_text)
        
        if not clean_narration.strip():
            return {
                'success': False,
                'index': index,
                'error': '解说内容清理后为空'
            }
        
        # 生成音频文件路径
        audio_path = os.path.join(chapter_dir, f"{chapter_name}_narration_{index:02d}.mp3")
        
        # 生成时间戳文件路径
        timestamp_path = os.path.join(chapter_dir, f"{chapter_name}_narration_{index:02d}_timestamps.json")
        
        # 检查文件是否已存在
        if os.path.exists(audio_path) and os.path.exists(timestamp_path):
            print(f"✓ 第 {index} 段语音文件已存在，跳过生成: {audio_path}")
            return {
                'success': True,
                'index': index,
                'audio_path': audio_path,
                'timestamp_path': timestamp_path,
                'skipped': True
            }
        
        print(f"正在生成第 {index} 段解说语音...")
        print(f"文本内容: {clean_narration[:50]}{'...' if len(clean_narration) > 50 else ''}")
        
        # 使用语音生成器生成语音并获取时间戳（1.2倍速）
        result = voice_generator.generate_voice_with_timestamps(clean_narration, audio_path, speed_ratio=1.2)
        if result and result.get('success', False):
            print(f"✓ 第 {index} 段语音生成成功: {audio_path}")
            
            # 从API响应中提取时间戳信息
            api_response = result.get('api_response', {})
            
            # 构建时间戳数据结构
            timestamp_data = {
                "text": clean_narration,
                "audio_file": audio_path,
                "duration": float(api_response.get('addition', {}).get('duration', 0)) / 1000.0,  # 转换为秒
                "character_timestamps": [],
                "generated_at": datetime.now().isoformat()
            }
            
            # 从API响应中解析字符级时间戳
            try:
                addition = api_response.get('addition', {})
                frontend_str = addition.get('frontend', '{}')
                if isinstance(frontend_str, str):
                    # 尝试修复常见的JSON格式问题
                    try:
                        frontend_data = json.loads(frontend_str)
                    except json.JSONDecodeError as e:
                        print(f"⚠ JSON格式错误，尝试修复: {e}")
                        print(f"错误位置: line {e.lineno}, column {e.colno}, char {e.pos}")
                        
                        # 显示完整的frontend字符串
                        print(f"=== 完整frontend内容 ===")
                        print(frontend_str)
                        print(f"=== frontend内容结束 ===\n")
                        
                        # 显示错误位置附近的内容
                        if e.pos < len(frontend_str):
                            start = max(0, e.pos - 50)
                            end = min(len(frontend_str), e.pos + 50)
                            print(f"错误位置附近: ...{frontend_str[start:end]}...")
                        
                        # 尝试多种修复策略
                        fixed_str = frontend_str
                        
                        # 策略1: 修复缺少逗号的问题
                        fixed_str = fixed_str.replace('}{', '},{')
                        
                        # 策略2: 修复数字后缺少逗号的问题
                        import re
                        fixed_str = re.sub(r'(\d+\.\d+)\}\{', r'\1},{', fixed_str)
                        fixed_str = re.sub(r'(\d+)\}\{', r'\1},{', fixed_str)
                        
                        # 策略3: 修复字符串后缺少逗号的问题
                        fixed_str = re.sub(r'("})(\{")', r'\1,\2', fixed_str)
                        
                        # 策略4: 修复特定模式
                        fixed_str = re.sub(r'\}(\{"phone")', r'},\1', fixed_str)
                        fixed_str = re.sub(r'\}(\{"word")', r'},\1', fixed_str)
                        
                        # 策略5: 修复行尾缺少逗号的问题
                        lines = fixed_str.split('\n')
                        for i in range(len(lines) - 1):
                            if lines[i].strip().endswith('}') and lines[i+1].strip().startswith('{'):
                                lines[i] = lines[i].rstrip() + ','
                        fixed_str = '\n'.join(lines)
                        
                        try:
                            frontend_data = json.loads(fixed_str)
                            print(f"✓ JSON修复成功")
                        except json.JSONDecodeError as e2:
                            print(f"✗ JSON修复失败: {e2}")
                            print(f"修复后的内容（前500字符）: {fixed_str[:500]}...")
                            frontend_data = {'words': []}
                else:
                    frontend_data = frontend_str
                
                words = frontend_data.get('words', [])
                
                for word_info in words:
                    timestamp_data["character_timestamps"].append({
                        "character": word_info.get('word', ''),
                        "start_time": float(word_info.get('start_time', 0)),
                        "end_time": float(word_info.get('end_time', 0))
                    })
                
                print(f"✓ 从API响应中解析到 {len(words)} 个字符的时间戳")
                
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                print(f"⚠ 解析时间戳失败，使用估算值: {e}")
                print(f"原始frontend数据: {frontend_str[:500] if isinstance(frontend_str, str) else str(frontend_str)[:500]}...")
                print(f"完整API响应: {json.dumps(api_response, ensure_ascii=False, indent=2)[:1000]}...")
                # 如果解析失败，回退到估算方式
                current_time = 0.0
                char_duration = timestamp_data["duration"] / len(clean_narration) if clean_narration else 0.15
                for char_idx, char in enumerate(clean_narration):
                    timestamp_data["character_timestamps"].append({
                        "character": char,
                        "start_time": current_time,
                        "end_time": current_time + char_duration
                    })
                    current_time += char_duration
            
            # 保存时间戳文件
            try:
                with open(timestamp_path, 'w', encoding='utf-8') as f:
                    json.dump(timestamp_data, f, ensure_ascii=False, indent=2)
                print(f"✓ 时间戳文件保存成功: {timestamp_path}")
            except Exception as e:
                print(f"✗ 时间戳文件保存失败: {e}")
            
            return {
                'success': True,
                'index': index,
                'audio_path': audio_path,
                'timestamp_path': timestamp_path
            }
        else:
            error_msg = result.get('error_message', '未知错误')
            print(f"✗ 语音生成失败: {error_msg}")
            return {
                'success': False,
                'index': index,
                'error': f'语音生成失败: {error_msg}'
            }
            
    except Exception as e:
        return {
            'success': False,
            'index': index,
            'error': str(e)
        }

def generate_voices_from_scripts(data_dir):
    """
    根据脚本生成语音（顺序执行版本）
    
    Args:
        data_dir: 数据目录路径（可以是包含多个章节的目录，也可以是单个章节目录）
    
    Returns:
        bool: 是否成功
    """
    try:
        print(f"=== 开始生成语音 ===")
        print(f"数据目录: {data_dir}")
        
        if not os.path.exists(data_dir):
            print(f"错误: 数据目录不存在 {data_dir}")
            return False
        
        # 检查是否是单个章节目录
        if os.path.basename(data_dir).startswith('chapter_'):
            # 单个章节目录
            chapter_dirs = [data_dir]
            print(f"检测到单个章节目录: {os.path.basename(data_dir)}")
        else:
            # 查找所有章节目录
            chapter_dirs = []
            for item in os.listdir(data_dir):
                item_path = os.path.join(data_dir, item)
                if os.path.isdir(item_path) and item.startswith('chapter_'):
                    chapter_dirs.append(item_path)
            
            if not chapter_dirs:
                print(f"错误: 在 {data_dir} 中没有找到章节目录")
                return False
            
            chapter_dirs.sort()
            print(f"找到 {len(chapter_dirs)} 个章节目录")
        
        # 创建语音生成器
        voice_generator = VoiceGenerator()
        
        # 统计结果
        success_count = 0
        failed_count = 0
        skipped_count = 0
        total_count = 0
        
        # 处理每个章节
        for chapter_dir in chapter_dirs:
            chapter_name = os.path.basename(chapter_dir)
            print(f"\n--- 处理章节: {chapter_name} ---")
            
            # 查找解说文件
            narration_file = os.path.join(chapter_dir, "narration.txt")
            if not os.path.exists(narration_file):
                print(f"警告: 解说文件不存在 {narration_file}")
                continue
            
            # 提取解说内容
            narration_contents = extract_narration_content(narration_file)
            
            if not narration_contents:
                print(f"警告: 未找到解说内容")
                continue
            
            print(f"找到 {len(narration_contents)} 段解说内容，开始顺序处理")
            
            # 顺序处理每段解说内容
            for i, narration_text in enumerate(narration_contents, 1):
                total_count += 1
                print(f"\n处理第 {i}/{len(narration_contents)} 段解说...")
                
                result = generate_single_narration_voice(
                    voice_generator, chapter_dir, chapter_name, narration_text, i
                )
                
                if result and result.get('success', False):
                    if result.get('skipped', False):
                        skipped_count += 1
                        print(f"⏭ 第 {i} 段跳过")
                    else:
                        success_count += 1
                        print(f"✓ 第 {i} 段完成")
                else:
                    failed_count += 1
                    error_msg = result.get('error', '未知错误') if result else '任务返回空结果'
                    print(f"✗ 第 {i} 段失败: {error_msg}")
        
        print(f"\n语音生成完成")
        print(f"新生成: {success_count} 个")
        print(f"跳过: {skipped_count} 个")
        print(f"失败: {failed_count} 个")
        print(f"总计: {total_count} 个")
        
        return success_count > 0 or skipped_count > 0
        
    except Exception as e:
        print(f"生成语音时发生错误: {e}")
        return False

def main():
    """
    主函数
    """
    parser = argparse.ArgumentParser(description='独立的语音生成脚本')
    parser.add_argument('data_dir', help='数据目录路径')
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='显示详细输出')
    
    args = parser.parse_args()
    
    print(f"开始处理数据目录: {args.data_dir}")
    
    # 生成语音
    success = generate_voices_from_scripts(args.data_dir)
    if success:
        print(f"\n✓ 语音生成完成")
    else:
        print(f"\n✗ 语音生成失败")
        sys.exit(1)
    
    print("\n=== 处理完成 ===")

if __name__ == '__main__':
    main()

