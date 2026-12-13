#!/bin/bash
# Mix the voice over the music (music ducked under the voice, whole track at -14 LUFS) and join the rendered segments.
set -e
cd /tmp/claude-0/video
ffmpeg -y -loglevel error -i music2.wav -i voice.wav -filter_complex \
"[1:a]aresample=44100,highpass=f=70,equalizer=f=3000:t=q:w=1:g=2,acompressor=threshold=0.1:ratio=2.5:attack=8:release=120,loudnorm=I=-16:TP=-2:LRA=7,pan=stereo|c0=c0|c1=c0,asplit=2[vk][vm];\
[0:a]volume=-11dB[m];[m][vk]sidechaincompress=threshold=0.02:ratio=4:attack=30:release=500:makeup=1[md];\
[md][vm]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=false,loudnorm=I=-14:TP=-1.5:LRA=11[out]" -map "[out]" -ar 44100 mix.wav
printf "file 'seg0.mp4'\nfile 'seg1.mp4'\nfile 'seg2.mp4'\nfile 'seg3.mp4'\n" > segs.txt
ffmpeg -y -loglevel error -f concat -safe 0 -i segs.txt -c copy video_only.mp4
ffmpeg -y -loglevel error -i video_only.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 44100 -shortest \
  -metadata title="AK Healthcare: your doctor and dentist, in your phone" -movflags +faststart AK-Healthcare-app-video.mp4
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate -of compact AK-Healthcare-app-video.mp4
