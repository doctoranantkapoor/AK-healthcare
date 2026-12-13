#!/bin/bash
# Wide (TV and laptop) version: same sound as the phone version (mix.wav), 1920x1080 picture.
set -e
cd /tmp/claude-0/video/hi
printf "file 'tvseg0.mp4'\nfile 'tvseg1.mp4'\nfile 'tvseg2.mp4'\nfile 'tvseg3.mp4'\n" > tvsegs.txt
ffmpeg -y -loglevel error -f concat -safe 0 -i tvsegs.txt -c copy tv_video_only.mp4
ffmpeg -y -loglevel error -i tv_video_only.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -ar 44100 -shortest \
  -metadata title="एके हेल्थकेयर: ऐप कैसे चलाएँ (टीवी और लैपटॉप)" -movflags +faststart AK-Healthcare-Hindi-guide-TV-laptop.mp4
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate -of compact AK-Healthcare-Hindi-guide-TV-laptop.mp4
