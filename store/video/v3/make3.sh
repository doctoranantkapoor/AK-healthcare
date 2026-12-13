#!/bin/bash
# Mix voice + music (ducked under the voice) + sound effects, join the 60 fps segments, add the audio.
set -e
cd /tmp/claude-0/video
ffmpeg -y -loglevel error -i music2.wav -i voice.wav -i v3/sfx.wav -filter_complex \
"[1:a]aresample=44100,highpass=f=70,equalizer=f=3000:t=q:w=1:g=2,acompressor=threshold=0.1:ratio=2.5:attack=8:release=120,loudnorm=I=-16:TP=-2:LRA=7,pan=stereo|c0=c0|c1=c0,asplit=2[vk][vm];\
[0:a]volume=-11dB[m];[m][vk]sidechaincompress=threshold=0.02:ratio=4:attack=30:release=500:makeup=1[md];\
[2:a]aresample=44100,volume=-1dB[fx];\
[md][vm][fx]amix=inputs=3:normalize=0,alimiter=limit=0.89:level=false,loudnorm=I=-14:TP=-1.5:LRA=11[out]" -map "[out]" -ar 44100 v3/mix.wav
printf "file 'seg0.mp4'\nfile 'seg1.mp4'\nfile 'seg2.mp4'\nfile 'seg3.mp4'\n" > v3/segs.txt
ffmpeg -y -loglevel error -f concat -safe 0 -i v3/segs.txt -c copy v3/video_only.mp4
ffmpeg -y -loglevel error -i v3/video_only.mp4 -i v3/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -ar 44100 -shortest \
  -metadata title="AK Healthcare: your doctor and dentist, in your phone" -movflags +faststart v3/AK-Healthcare-app-video-v2.mp4
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate -of compact v3/AK-Healthcare-app-video-v2.mp4
