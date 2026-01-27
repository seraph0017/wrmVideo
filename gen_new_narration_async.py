#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
异步全量解说视频生成脚本 (gen_new_narration_async.py)
功能：
1. 遍历章节目录，查找所有的 chapter_xxx_image_xx 图片
2. 匹配对应的 chapter_xxx_narration_xx.mp3 音频获取时长
3. 使用"有明显的动态效果"Prompt异步生成视频
4. 生成的视频命名为 chapter_xxx_video_xx.mp4
"""

import os
import sys
import time
import json
import base64
import re
import ffmpeg
from volcenginesdkarkruntime import Ark

# 添加config目录到路径
config_dir = os.path.join(os.path.dirname(__file__), 'config')
sys.path.insert(0, config_dir)

# 导入配置
from config import ARK_CONFIG

def get_audio_duration(audio_path):
    """
    获取音频文件时长
    """
    try:
        probe = ffmpeg.probe(audio_path)
        duration = float(probe['format']['duration'])
        import math
        return math.ceil(duration)
    except Exception as e:
        print(f"获取音频时长失败: {e}")
        return 0

def upload_image_to_server(image_path):
    """
    将图片转换为base64编码的data URL
    """
    try:
        print(f"处理图片: {image_path}")
        
        # 读取图片文件并转换为base64
        with open(image_path, 'rb') as image_file:
            image_data = image_file.read()
            base64_encoded = base64.b64encode(image_data).decode('utf-8')
        
        # 根据文件实际内容确定MIME类型
        # 简单的文件头检测替代imghdr
        with open(image_path, 'rb') as f:
            header = f.read(16)
            if header.startswith(b'\xff\xd8\xff'):
                mime_type = 'image/jpeg'
            elif header.startswith(b'\x89PNG\r\n\x1a\n'):
                mime_type = 'image/png'
            elif header.startswith(b'GIF87a') or header.startswith(b'GIF89a'):
                mime_type = 'image/gif'
            elif header.startswith(b'BM'):
                mime_type = 'image/bmp'
            elif header.startswith(b'RIFF') and b'WEBP' in header:
                mime_type = 'image/webp'
            else:
                # 如果文件头无法识别，尝试通过扩展名判断
                ext = os.path.splitext(image_path)[1].lower()
                if ext in ['.jpg', '.jpeg']:
                    mime_type = 'image/jpeg'
                elif ext == '.png':
                    mime_type = 'image/png'
                elif ext == '.gif':
                    mime_type = 'image/gif'
                elif ext == '.bmp':
                    mime_type = 'image/bmp'
                elif ext == '.webp':
                    mime_type = 'image/webp'
                else:
                    mime_type = 'image/jpeg'  # 默认使用jpeg
        
        # 返回data URL格式
        # print(mime_type)
        data_url = f"data:{mime_type};base64,{base64_encoded}"
        # print(f"图片转换成功: {os.path.basename(image_path)}")
        return data_url
        
    except Exception as e:
        print(f"处理图片时发生错误: {e}")
        return None

def save_task_info(task_id, task_info, tasks_dir):
    """
    保存任务信息到txt文件
    """
    task_file = os.path.join(tasks_dir, f"{task_id}.txt")
    
    # 确保目录存在
    os.makedirs(tasks_dir, exist_ok=True)
    
    # 保存任务信息
    with open(task_file, 'w', encoding='utf-8') as f:
        json.dump(task_info, f, ensure_ascii=False, indent=2)
    
    print(f"任务信息已保存: {task_file}")

def create_video_from_single_image_async(image_path, duration, output_path, max_retries=3):
    """
    使用单张图片异步生成视频，带重试机制
    """
    # 检查视频是否已存在
    if os.path.exists(output_path):
        print(f"✓ 视频已存在，跳过生成: {os.path.basename(output_path)}")
        return True
    
    for attempt in range(max_retries + 1):
        try:
            if attempt > 0:
                print(f"🔄 第 {attempt} 次重试生成视频: {os.path.basename(output_path)}")
                time.sleep(2 * attempt)  # 递增延迟
            
            print(f"开始生成视频: {os.path.basename(image_path)} -> {os.path.basename(output_path)}")
            
            # 限制 duration 最大为 12 秒
            limited_duration = min(duration, 12)
            if duration > 12:
                print(f"  原始时长 {duration}s 超过限制，调整为 {limited_duration}s")
            else:
                print(f"  视频时长: {limited_duration}s")
            
            # 将图片转换为base64编码的data URL
            image_url = upload_image_to_server(image_path)
            
            if not image_url:
                print("图片处理失败")
                if attempt == max_retries:
                    return False
                continue
            
            # 创建视频生成任务
            client = Ark(api_key=ARK_CONFIG["api_key"])
            
            # 使用用户要求的Prompt
            prompt_text = f"画面有明显的动态效果，动作大一些 --ratio 9:16 --dur {limited_duration}"
            
            resp = client.content_generation.tasks.create(
                model="doubao-seedance-1-0-lite-i2v-250428",
                content=[
                    {
                        "type": "text",
                        "text": prompt_text
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url
                        }
                    }
                ]
            )
            
            task_id = resp.id
            print(f"✓ 视频生成任务提交成功，Task ID: {task_id}")
            
            # 保存任务信息到async_tasks目录
            task_info = {
                'task_id': task_id,
                'task_type': 'video',  # 标识为视频任务
                'output_path': output_path,
                'filename': os.path.basename(output_path),
                'image_path': image_path,
                'duration': duration,
                'submit_time': time.time(),
                'status': 'submitted',
                'attempt': attempt + 1
            }
            
            # 使用统一的保存函数
            async_tasks_dir = 'async_tasks'
            save_task_info(task_id, task_info, async_tasks_dir)
            return True
            
        except Exception as e:
            print(f"✗ 生成视频时发生错误 (尝试 {attempt + 1}/{max_retries + 1}): {e}")
            
            if attempt == max_retries:
                print(f"✗ 达到最大重试次数，任务最终失败")
                return False
            
            # 继续下一次重试
            continue
    
    return False

def find_image_audio_pairs(chapter_dir):
    """
    查找章节目录下所有的图片和对应的音频文件
    """
    pairs = []
    
    if not os.path.exists(chapter_dir):
        return pairs
        
    chapter_name = os.path.basename(chapter_dir)
    files = os.listdir(chapter_dir)
    
    # 匹配 chapter_xxx_image_yy.ext
    # 注意：这里假设文件名格式严格为 chapter_xxx_image_yy
    image_pattern = re.compile(rf'^{re.escape(chapter_name)}_image_(\d+)\.(jpg|jpeg|png|bmp|gif|webp)$', re.IGNORECASE)
    
    for f in files:
        match = image_pattern.match(f)
        if match:
            index_str = match.group(1)
            index = int(index_str)
            image_path = os.path.join(chapter_dir, f)
            
            # 查找对应的音频文件 chapter_xxx_narration_yy.mp3
            audio_filename = f"{chapter_name}_narration_{index_str}.mp3"
            audio_path = os.path.join(chapter_dir, audio_filename)
            
            # 输出视频路径 chapter_xxx_video_int(index).mp4 (去除前导零，保持与 gen_first_video_async 一致)
            # 或者保持 image 的 index 格式？
            # gen_first_video_async 生成的是 video_1.mp4, video_2.mp4
            # 这里我们也用 video_1.mp4, video_2.mp4 ... video_10.mp4
            video_filename = f"{chapter_name}_video_{index}.mp4"
            video_path = os.path.join(chapter_dir, video_filename)
            
            pair = {
                'index': index,
                'image_path': image_path,
                'audio_path': audio_path if os.path.exists(audio_path) else None,
                'video_path': video_path
            }
            pairs.append(pair)
            
    # 按索引排序
    pairs.sort(key=lambda x: x['index'])
    return pairs

def process_chapter(chapter_dir):
    """
    处理单个章节
    """
    chapter_name = os.path.basename(chapter_dir)
    print(f"\n=== 处理章节: {chapter_name} ===")
    
    pairs = find_image_audio_pairs(chapter_dir)
    
    if not pairs:
        print(f"⚠ 未找到符合条件的图片文件")
        return False
        
    print(f"找到 {len(pairs)} 组图片素材")
    
    success_count = 0
    
    for pair in pairs:
        image_path = pair['image_path']
        audio_path = pair['audio_path']
        video_path = pair['video_path']
        index = pair['index']
        
        # 确定视频时长
        if audio_path:
            duration = get_audio_duration(audio_path)
            if duration == 0:
                print(f"⚠ 音频时长获取失败，使用默认时长 5s: {os.path.basename(audio_path)}")
                duration = 5
        else:
            print(f"⚠ 未找到对应音频，使用默认时长 5s (对应图片: {os.path.basename(image_path)})")
            duration = 5
            
        # 提交生成任务
        if create_video_from_single_image_async(image_path, duration, video_path):
            success_count += 1
            
    print(f"章节 {chapter_name} 处理完成: 成功提交 {success_count}/{len(pairs)} 个任务")
    return success_count > 0

def process_all_chapters(data_dir):
    """
    处理目录下所有章节
    """
    if not os.path.exists(data_dir):
        print(f"错误: 数据目录不存在: {data_dir}")
        return
        
    chapter_dirs = []
    for item in os.listdir(data_dir):
        item_path = os.path.join(data_dir, item)
        if os.path.isdir(item_path) and item.startswith('chapter'):
            chapter_dirs.append(item_path)
            
    chapter_dirs.sort()
    
    print(f"找到 {len(chapter_dirs)} 个章节目录")
    
    total_success = 0
    
    for chapter_dir in chapter_dirs:
        if process_chapter(chapter_dir):
            total_success += 1
            
    print(f"\n=== 全部处理完成 ===")
    print(f"请运行 python check_async_tasks.py --monitor 来监控任务和下载视频")

def main():
    import argparse
    parser = argparse.ArgumentParser(description='异步批量生成解说视频 (基于图片和音频时长)')
    parser.add_argument('data_dir', help='数据目录路径，例如: data/001')
    parser.add_argument('--chapter', help='指定处理单个章节，例如: chapter001')
    
    args = parser.parse_args()
    
    if args.chapter:
        chapter_dir = os.path.join(args.data_dir, args.chapter)
        if not os.path.exists(chapter_dir):
            print(f"错误: 章节目录不存在: {chapter_dir}")
            sys.exit(1)
        process_chapter(chapter_dir)
        print("\n=== 任务提交完成 ===")
        print("请运行 python check_async_tasks.py --monitor")
    else:
        process_all_chapters(args.data_dir)

if __name__ == "__main__":
    main()
