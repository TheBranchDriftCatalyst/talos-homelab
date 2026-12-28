#!/bin/bash
set -eu
cd "$(dirname "$0")"
for i in {1..360}; do test -s "frames/$(printf '%04d' "$i").png"; done
ffmpeg -xerror -v error -y -framerate 24 -start_number 1 -i frames/%04d.png -vf 'pad=3840:2160:0:280:black,format=yuv420p10le' -frames:v 360 -c:v libx265 -preset fast -crf 15 -tag:v hvc1 -movflags +faststart Sublevel-UHD.tmp.mp4
mv Sublevel-UHD.tmp.mp4 Sublevel-UHD.mp4
ffprobe -v error -show_entries stream=width,height,duration,nb_frames,r_frame_rate Sublevel-UHD.mp4
