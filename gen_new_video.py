#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新版视频合成脚本
1. 将解说音频(mp3)、字幕(ass)与生成的视频片段(mp4)合成为单个片段
2. 将所有片段合并，并添加随机背景音乐
"""

import os
import sys
import glob
import random
import subprocess
import argparse
import shutil
import time
import re

# === GPU 检测与 FFmpeg 参数配置 (复用自 concat_narration_video.py) ===

def check_macos_videotoolbox():
    """检测macOS系统是否支持VideoToolbox硬件编码器"""
    try:
        import platform
        if platform.system() != 'Darwin':
            return False, None
        
        # 测试h264_videotoolbox编码器
        test_cmd_h264 = [
            'ffmpeg', '-f', 'lavfi', '-i', 'testsrc=duration=1:size=320x240:rate=1',
            '-c:v', 'h264_videotoolbox', '-f', 'null', '-'
        ]
        result_h264 = subprocess.run(test_cmd_h264, capture_output=True, text=False, timeout=15)
        h264_available = result_h264.returncode == 0
        
        # 测试hevc_videotoolbox编码器
        test_cmd_hevc = [
            'ffmpeg', '-f', 'lavfi', '-i', 'testsrc=duration=1:size=320x240:rate=1',
            '-c:v', 'hevc_videotoolbox', '-f', 'null', '-'
        ]
        result_hevc = subprocess.run(test_cmd_hevc, capture_output=True, text=False, timeout=15)
        hevc_available = result_hevc.returncode == 0
        
        if h264_available or hevc_available:
            return True, {'h264': h264_available, 'hevc': hevc_available}
        return False, None
    except Exception:
        return False, None

def check_nvidia_gpu():
    """检测系统是否有NVIDIA GPU和nvenc编码器可用"""
    try:
        # 简单检查 nvidia-smi
        subprocess.run(['nvidia-smi'], capture_output=True, check=True)
        # 检查 nvenc
        test_cmd = [
            'ffmpeg', '-f', 'lavfi', '-i', 'testsrc=duration=1:size=320x240:rate=1',
            '-c:v', 'h264_nvenc', '-f', 'null', '-'
        ]
        result = subprocess.run(test_cmd, capture_output=True)
        return result.returncode == 0
    except Exception:
        return False

def get_ffmpeg_encoding_params():
    """获取FFmpeg编码参数"""
    # 1. 检测 macOS VideoToolbox
    vt_available, vt_info = check_macos_videotoolbox()
    if vt_available:
        if vt_info['h264']:
            print("✓ 使用 macOS VideoToolbox H.264 硬件加速")
            return ['-c:v', 'h264_videotoolbox', '-b:v', '6000k', '-allow_sw', '1']
        elif vt_info['hevc']:
            print("✓ 使用 macOS VideoToolbox HEVC 硬件加速")
            return ['-c:v', 'hevc_videotoolbox', '-b:v', '6000k', '-allow_sw', '1']

    # 2. 检测 NVIDIA GPU
    if check_nvidia_gpu():
        print("✓ 使用 NVIDIA NVENC H.264 硬件加速")
        return ['-c:v', 'h264_nvenc', '-preset', 'p4', '-b:v', '6000k']

    # 3. CPU 软解
    print("⚠️ 使用 CPU 软件编码 (libx264)")
    return ['-c:v', 'libx264', '-preset', 'medium', '-crf', '23']

# === 核心逻辑 ===

def get_sorted_files(chapter_dir):
    """获取匹配的视频、音频、字幕文件组"""
    # 获取所有解说音频
    audio_files = sorted(glob.glob(os.path.join(chapter_dir, "chapter_*_narration_*.mp3")))
    
    groups = []
    for audio_path in audio_files:
        basename = os.path.basename(audio_path)
        # 提取序号，例如 chapter_001_narration_01.mp3 -> 01
        match = re.match(r'chapter_.*?_narration_(\d+)\.mp3', basename)
        if not match:
            continue
        
        num = match.group(1)
        
        # 构建对应的视频和字幕路径
        # 视频文件: chapter_xxx_video_xx.mp4 (由 gen_new_narration_async.py 生成)
        video_pattern = os.path.join(chapter_dir, f"chapter_*_video_{num}.mp4")
        video_files = glob.glob(video_pattern)
        
        # 字幕文件: chapter_xxx_narration_xx.ass
        ass_pattern = os.path.join(chapter_dir, f"chapter_*_narration_{num}.ass")
        ass_files = glob.glob(ass_pattern)
        
        if video_files and ass_files:
            groups.append({
                'num': num,
                'audio': audio_path,
                'video': video_files[0],
                'ass': ass_files[0]
            })
        else:
            print(f"⚠️ 跳过序号 {num}: 缺少视频或字幕文件")
            
    return groups

def merge_segment(group, output_path, encoding_params):
    """
    合成单个片段: Video + Audio + ASS
    使用 Audio 的时长作为基准
    """
    video_path = group['video']
    audio_path = group['audio']
    ass_path = group['ass']
    
    # 转义路径以防 FFmpeg 滤镜出错
    # 在 filter_complex 中，路径需要转义: \ -> \\, : -> \:
    def escape_path(path):
        return path.replace('\\', '/').replace(':', '\\:')

    escaped_ass_path = escape_path(os.path.abspath(ass_path))
    
    cmd = [
        'ffmpeg', '-y',
        '-i', video_path,
        '-i', audio_path,
        '-filter_complex', f"[0:v]ass='{escaped_ass_path}'[v]",
        '-map', '[v]',
        '-map', '1:a',
        '-shortest',  # 以最短流(通常是音频)为准
    ]
    
    cmd.extend(encoding_params)
    cmd.append(output_path)
    
    try:
        subprocess.run(cmd, check=True, stderr=subprocess.PIPE)
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ 片段合成失败: {group['num']}")
        return False

def get_random_bgm(bgm_dir):
    """随机选择一个BGM"""
    if not os.path.exists(bgm_dir):
        return None
    
    bgm_files = glob.glob(os.path.join(bgm_dir, "*.mp3"))
    if not bgm_files:
        return None
        
    return random.choice(bgm_files)

def concat_all_videos(segment_files, output_path, bgm_path, encoding_params):
    """
    合并所有片段并添加 BGM
    """
    # 创建文件列表
    list_path = output_path + ".list.txt"
    with open(list_path, 'w', encoding='utf-8') as f:
        for seg in segment_files:
            abs_path = os.path.abspath(seg).replace("'", "'\\''")
            f.write(f"file '{abs_path}'\n")
    
    # 构建命令
    cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', list_path]
    
    # 如果有 BGM
    if bgm_path:
        print(f"🎵 添加背景音乐: {os.path.basename(bgm_path)}")
        cmd.extend(['-stream_loop', '-1', '-i', bgm_path])
        # 混音: BGM 音量 0.1, 原声(解说) 1.0
        # amix inputs=2:duration=first (以视频时长为准)
        cmd.extend([
            '-filter_complex', 
            '[1:a]volume=0.1[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[a]',
            '-map', '0:v',
            '-map', '[a]'
        ])
    else:
        print("⚠️ 未找到背景音乐，仅合并视频")
        cmd.extend(['-c:a', 'copy']) # 如果没 BGM，音频直接复制可能不行(因为是 concat)，还是重编码安全点
    
    cmd.extend(encoding_params)
    cmd.append(output_path)
    
    try:
        subprocess.run(cmd, check=True)
        os.remove(list_path)
        return True
    except subprocess.CalledProcessError:
        print("❌ 最终合并失败")
        if os.path.exists(list_path):
            os.remove(list_path)
        return False

def process_chapter(chapter_dir, bgm_dir):
    chapter_name = os.path.basename(chapter_dir)
    print(f"\n=== 处理章节: {chapter_name} ===")
    
    # 1. 准备临时目录
    temp_dir = os.path.join(chapter_dir, "temp_new_video")
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    os.makedirs(temp_dir)
    
    # 2. 匹配文件组
    groups = get_sorted_files(chapter_dir)
    if not groups:
        print("❌ 未找到匹配的文件组 (video + mp3 + ass)")
        return False
    
    print(f"找到 {len(groups)} 个片段待合成")
    
    # 3. 获取编码参数
    encoding_params = get_ffmpeg_encoding_params()
    
    # 4. 逐个合成片段
    segment_files = []
    import re # 补充导入
    
    # 重新定义 get_sorted_files 里的 regex (因为上面代码没导入 re)
    # 修正：将 re 导入移到文件头部或者函数内
    
    for group in groups:
        output_name = f"segment_{group['num']}.mp4"
        output_path = os.path.join(temp_dir, output_name)
        
        print(f"  > 合成片段 {group['num']} ...")
        if merge_segment(group, output_path, encoding_params):
            segment_files.append(output_path)
        else:
            print(f"❌ 片段 {group['num']} 失败，终止处理")
            return False
            
    # 5. 最终合并
    final_output = os.path.join(chapter_dir, f"{chapter_name}_final_video.mp4")
    bgm_path = get_random_bgm(bgm_dir)
    
    print(f"正在生成最终视频: {final_output}")
    if concat_all_videos(segment_files, final_output, bgm_path, encoding_params):
        print(f"✓ 成功生成: {final_output}")
        # 清理临时文件
        shutil.rmtree(temp_dir)
        return True
    else:
        return False

def main():
    parser = argparse.ArgumentParser(description="新版视频合成脚本 (Video+Audio+ASS -> Final Video)")
    parser.add_argument("data_path", help="数据目录路径 (例如 data/001)")
    args = parser.parse_args()
    
    data_path = args.data_path
    if not os.path.exists(data_path):
        print(f"错误: 路径不存在 {data_path}")
        sys.exit(1)
        
    # BGM 目录
    project_root = os.path.dirname(os.path.abspath(__file__))
    bgm_dir = os.path.join(project_root, "src", "bgm")
    
    # 处理逻辑
    chapter_dirs = []
    if os.path.basename(data_path).startswith("chapter_"):
        chapter_dirs = [data_path]
    else:
        chapter_dirs = sorted(glob.glob(os.path.join(data_path, "chapter_*")))
        
    if not chapter_dirs:
        print("未找到章节目录")
        sys.exit(1)
        
    for d in chapter_dirs:
        if os.path.isdir(d):
            process_chapter(d, bgm_dir)

if __name__ == "__main__":
    main()
