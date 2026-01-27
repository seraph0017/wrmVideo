old:

python gen_script.py data/001/xxx.txt 用来根据txt文档生成解说文案 
python gen_image_async.py data/001 用来根据解说文案生成图片 
python check_async_tasks.py --monitor 来收图
python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_first_video_async.py data/001 用来异步生成第一个narration的视频
python check_async_tasks.py --monitor 来收图
python gen_ass.py data/001 用来生成字幕带时间戳文件
python gen_video.py data/001 用来根据解说文案，旁白，图片，一起组合成视频

new:



python check_async_tasks.py 开启异步队列



python gen_script_v2.py data/001 用来根据文本生成解说文案，带检查
python validate_narration.py data/001 --auto-fix 用来验证解说文案字数
python gen_character_image.py data/001 用来根据文本生成角色图片
python llm_image.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换
python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_ass.py data/001 用来生成字幕带时间戳文件
python gen_image_async.py data/001 用来根据解说文案和角色生成图片
python check_async_tasks.py --monitor
python rename_images.py data/001 重命名图片
python llm_narration_image.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换
python gen_first_video_async.py data/001 用来异步生成第一个narration的视频
python check_async_tasks.py --monitor
python gen_video.py data/001 生成整个视频
python upload_tos.py data/001 上传视频到tos



python llm_narration_image.py data/006/chapter_003/chapter_003_image_08.jpeg --auto-regenerate --custom-prompt "去掉中央那个人的眼镜" --skip-analysis



new again:



python check_async_tasks.py 开启异步队列



python gen_script_v2.py data/001 用来根据文本生成解说文案，带检查
python validate_narration.py data/001 --auto-fix 用来验证解说文案字数
<!-- python gen_character_image.py data/001 用来根据文本生成角色图片
python llm_image.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换 -->
python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_ass.py data/001 用来生成字幕带时间戳文件
<!-- python gen_image_async.py data/001 用来根据解说文案和角色生成图片 -->
python gen_image_async_v2.py data/001 用来根据解说文案和角色生成图片
python check_async_tasks.py --monitor
<!-- python rename_images.py data/001 重命名图片 -->
python llm_narration_image.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换
python gen_first_video_async.py data/001 用来异步生成第一个narration的视频
python check_async_tasks.py --monitor
python gen_video.py data/001 生成整个视频
python upload_tos.py data/001 上传视频到tos



python llm_narration_image.py data/006/chapter_003/chapter_003_image_08.jpeg --auto-regenerate --custom-prompt "去掉中央那个人的眼镜" --skip-analysis





new again and again:



python check_async_tasks.py 开启异步队列



python gen_script_v2.py data/001 用来根据文本生成解说文案，带检查
python validate_narration.py data/001 --auto-fix 用来验证解说文案字数
<!-- python gen_character_image.py data/001 用来根据文本生成角色图片
python llm_image.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换 -->
python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_ass.py data/001 用来生成字幕带时间戳文件
<!-- python gen_image_async.py data/001 用来根据解说文案和角色生成图片 -->
python gen_image_async_v3.py data/001 用来根据解说文案和角色生成图片
python check_async_tasks.py --monitor
<!-- python rename_images.py data/001 重命名图片 -->
python llm_narration_image_v3.py data/001 --auto-regenerate 用来检测图片是否符合要求并替换
python gen_first_video_async.py data/001 用来异步生成第一个narration的视频
python check_async_tasks.py --monitor
python gen_video.py data/001 生成整个视频
python upload_tos.py data/001 上传视频到tos



python llm_narration_image.py data/006/chapter_003/chapter_003_image_08.jpeg --auto-regenerate --custom-prompt "去掉中央那个人的眼镜" --skip-analysis





python gen_script_v2.py data/001 用来根据文本生成解说文案，带检查
python validate_narration.py data/001 --auto-fix 用来验证解说文案字数

python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_ass.py data/001 用来生成字幕带时间戳文件

python gen_image_async_v4.py data/001 用来根据解说文案和角色生成图片



python gen_first_video_async.py data/001 用来异步生成第一个narration的视频
python check_async_tasks.py --monitor
python gen_video.py data/001 生成整个视频
python upload_tos.py data/001 上传视频到tos



python llm_narration_image.py data/006/chapter_003/chapter_003_image_08.jpeg --auto-regenerate --custom-prompt "去掉中央那个人的眼镜" --skip-analysis




<!-- -----------v20260124---------------- -->
python gen_script_v2.py data/001 用来根据文本生成解说文案，带检查
python validate_narration.py data/001 --auto-fix 用来验证解说文案字数

python gen_audio.py data/001 用来根据解说文案生成旁白
python gen_ass.py data/001 用来生成字幕带时间戳文件

python gen_image_async_v31.py data/001 用来根据解说文案和角色生成图片  



python gen_new_narration_async.py data/001 生成narration视频
python check_async_tasks.py --monitor
python gen_new_video.py data/001 生成整个视频
python upload_tos.py data/001 上传视频到tos



小说推文

1、肯定要有一个dashboard
2、会有两种角色，第一个是编辑，第二种是审核
3、审核只有审查图片的权限
4、到生成图片为止，应该编辑都能做。
5、gen_image_async_v31生成完以后，应该自动转交给审核员。
6、审查完了以后审核可以点合成视频。
7、合成完以后，需要再有一个地方可以审核，审核通过之后，给到编辑。


AI漫剧流程

1、编辑上传剧本
2、AI自动分镜，分镜结束就需要先审
3、根据分镜，抽卡。一次性抽x张卡
4、根据图片，去生成视频。初期，就是视频可以下载，然后剪辑之后重新上传，后期应该内置部分的剪映功能。
5、字幕、对白、配音、配乐。参考小说推文。
6、编辑合成，审核所有视频