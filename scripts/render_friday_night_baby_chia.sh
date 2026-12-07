#!/bin/bash
# Render "Friday Night Party - Baby Chia" promo, mengikuti gaya video contoh.
set -e
cd "$(dirname "$0")"
S=src/Footage
O=seg; mkdir -p $O
F=fonts
P=0.4639          # 1 beat (129 BPM)
B2=0.928          # 2 beat
B8=3.711          # 8 beat
ENC="-c:v libx264 -preset medium -crf 17 -pix_fmt yuv420p -r 30 -an"
FLASH="fade=in:st=0:d=0.18:color=white"

# ---------- 1. Intro: klip DJ dipotong per 2 beat + nama "Baby Chia" ----------
clips=""; i=0
for st in 0.3 2.2 7.0 15.2; do
  clips="$clips -ss $st -t $B2 -i $S/copy_8642.mov"
done
ffmpeg -v error -y $clips -i $S/font_name_depan.mp4 -filter_complex "
 [0]fps=30,scale=1080:1920,setsar=1,scale=w='1080*(1+0.08*t)':h=-2:eval=frame,crop=1080:1920,setsar=1[a];
 [1]fps=30,scale=1080:1920,setsar=1,scale=w='1080*(1.08-0.08*t)':h=-2:eval=frame,crop=1080:1920,setsar=1[b];
 [2]fps=30,scale=1080:1920,setsar=1,scale=w='1080*(1+0.08*t)':h=-2:eval=frame,crop=1080:1920,setsar=1[c];
 [3]fps=30,scale=1080:1920,setsar=1,scale=w='1080*(1.08-0.08*t)':h=-2:eval=frame,crop=1080:1920,setsar=1[d];
 [a][b][c][d]concat=n=4,trim=duration=$B8,setpts=PTS-STARTPTS,format=gbrp[v];
 [4]fps=30,trim=duration=$B8,setpts=PTS-STARTPTS,scale=1080:1920,setsar=1,format=gbrp[n];
 [v][n]blend=all_mode=screen,format=yuv420p" $ENC $O/s1.mp4
echo s1

# ---------- 2. Logo Friday Night Party + model muncul ----------
ffmpeg -v error -y -i $S/background.mp4 -loop 1 -i $S/11-6.png -loop 1 -i $S/11-11.png -loop 1 -i $S/97EA.png -loop 1 -i $S/11-7.png -filter_complex "
 [0]fps=30,scale=1080:1920,setsar=1,trim=duration=$B8,setpts=PTS-STARTPTS[bg];
 [1]scale=1080:1920,format=rgba[orn];
 [2]scale=1080:1920,format=rgba[mod];
 [3]scale=980:-1,format=rgba[logo0];
 [logo0]scale=w='980*if(lt(t,0.35),0.2+0.9*t/0.35,if(lt(t,0.5),1.1-0.1*(t-0.35)/0.15,1+0.02*sin(t*6.76)))':h=-1:eval=frame[logo];
 [bg][orn]overlay=0:0:shortest=1[b1];
 [b1][mod]overlay=x=0:y='if(lt(t,1.856),1920,max(0,1920*(1-(t-1.856)/0.3)))':shortest=1[b2];
 [4]scale=1080:1920,format=rgba[gift];
 [b2][gift]overlay=shortest=1[b3];
 [b3][logo]overlay=x='(W-w)/2':y='380-h/2':shortest=1,trim=duration=$B8,$FLASH" $ENC $O/s2.mp4
echo s2

# ---------- 3. Poster: zoom tanggal, zoom DJ, lalu poster penuh ----------
ffmpeg -v error -y -i $S/11a.png -i $S/11a.png -i $S/11a.mp4 -filter_complex "
 [0]scale=2160:3840,zoompan=z='1.9-0.2*on/28':x='0':y='1190-ih/zoom/2':d=28:s=1080x1920:fps=30,$FLASH[a];
 [1]scale=2160:3840,zoompan=z='1.9-0.2*on/28':x='iw-iw/zoom':y='2300-ih/zoom/2':d=28:s=1080x1920:fps=30,fade=in:st=0:d=0.12:color=white[b];
 [2]fps=30,scale=1080:1920,setsar=1,trim=duration=$B8,setpts=PTS-STARTPTS,scale=w='1080*(1.18-0.18*min(t/0.6,1))':h=-2:eval=frame,crop=1080:1920,setsar=1,fade=in:st=0:d=0.12:color=white[c];
 [a][b][c]concat=n=3" $ENC $O/s3.mp4
echo s3

# ---------- 4. Talking video di dalam frame + nama animasi ----------
ffmpeg -v error -y -i $S/8729.mp4 -stream_loop -1 -i $S/frame_dialog_party.mp4 -i $S/font_name.mp4 -filter_complex "
 [0:v]fps=30,scale=1080:1920,setsar=1,scale=w='1080*if(lt(t,0.3),1.25-0.15*t/0.3,1.1)':h=-2:eval=frame,crop=1080:1920:(iw-1080)/2:0,setsar=1,setpts=PTS-STARTPTS[talk];
 [1]fps=30,scale=1080:1920,setsar=1,chromakey=0x0036FF:0.28:0.08[fr];
 [talk][fr]overlay=shortest=1,format=gbrp[c];
 [2]fps=30,scale=648:1152,pad=1080:1920:216:750:black,setsar=1,tpad=stop=-1:stop_mode=add:color=black,format=gbrp[n];
 [c][n]blend=all_mode=screen:shortest=1,format=yuv420p,$FLASH" $ENC $O/s4.mp4
ffmpeg -v error -y -i $S/8729.mp4 -vn -af "highpass=f=90,acompressor=threshold=-20dB:ratio=3:makeup=4,loudnorm=I=-14:TP=-1.5" -ar 48000 -ac 2 $O/speech.wav
echo s4

# ---------- 5. Klip DJ di dalam frame ----------
clips=""
for st in 9.0 11.4 13.0 17.0 18.6 4.0; do clips="$clips -ss $st -t $B2 -i $S/copy_8642.mov"; done
fc=""; for k in 0 1 2 3 4 5; do fc="$fc[$k]fps=30,scale=1080:1920,setsar=1,scale=w='1080*(1.12-0.08*t)':h=-2:eval=frame,crop=1080:1920:(iw-1080)/2:0,setsar=1,setpts=PTS-STARTPTS[c$k];"; done
ffmpeg -v error -y $clips -stream_loop -1 -i $S/frame_dialog_party.mp4 -filter_complex "$fc
 [c0][c1][c2][c3][c4][c5]concat=n=6,trim=duration=5.567,setpts=PTS-STARTPTS[v];
 [6]fps=30,scale=1080:1920,setsar=1,chromakey=0x0036FF:0.28:0.08[fr];
 [v][fr]overlay=shortest=1,$FLASH" $ENC $O/s5.mp4
echo s5

# ---------- 6. End card: logo Infinite + RSVP ----------
D=6.5
ff="$F/Montserrat-XB.ttf"; fa="$F/Anton.ttf"
al(){ echo "alpha='if(lt(t,$1),0,min((t-$1)/0.25,1))'"; }
ffmpeg -v error -y -stream_loop -1 -i $S/background.mp4 -stream_loop -1 -i $S/11c.mp4 -loop 1 -i $S/tema_natal_8.png -filter_complex "
 [0]fps=30,scale=1080:1920,setsar=1,trim=duration=$D,setpts=PTS-STARTPTS,gblur=sigma=14,eq=brightness=-0.22:saturation=1.1[bg];
 [1]fps=30,scale=1080:1920,setsar=1,chromakey=0x0036FF:0.28:0.08[orn];
 [2]scale=1080:1920,crop=1080:700:0:610,format=rgba[lg0];
 [lg0]scale=w='1080*if(lt(t,0.3),0.3+0.75*t/0.3,if(lt(t,0.45),1.05-0.05*(t-0.3)/0.15,1))':h=-1:eval=frame[lg];
 [bg][orn]overlay=shortest=1[b1];
 [b1][lg]overlay=x='(W-w)/2':y='560-h/2':shortest=1,trim=duration=$D,
 drawtext=fontfile=$ff:text='FRIDAY • 11 DEC 2026':fontsize=58:fontcolor=white:x=(w-tw)/2:y=880:$(al 0.5):shadowcolor=black@0.6:shadowx=3:shadowy=3,
 drawtext=fontfile=$fa:text='RSVP':fontsize=190:fontcolor=0xF5C542:x=(w-tw)/2:y=990:$(al 0.9):borderw=4:bordercolor=0x5a2a00:shadowcolor=black@0.6:shadowx=5:shadowy=5,
 drawtext=fontfile=$ff:text='0813-8748-0731':fontsize=82:fontcolor=white:x=(w-tw)/2:y=1250:$(al 1.4):borderw=3:bordercolor=0x8B0000,
 drawtext=fontfile=$ff:text='0813-1121-3053':fontsize=82:fontcolor=white:x=(w-tw)/2:y=1370:$(al 1.85):borderw=3:bordercolor=0x8B0000,
 drawtext=fontfile=$ff:text='EXT LOBBY GIANT CAKUNG - JAKARTA TIMUR':fontsize=38:fontcolor=0xF5C542:x=(w-tw)/2:y=1540:$(al 2.3):shadowcolor=black@0.7:shadowx=2:shadowy=2,
 $FLASH,fade=out:st=$(echo "$D-0.8"|bc):d=0.8" $ENC $O/s6.mp4
echo s6

# ---------- Gabung + audio ----------
printf "file 's%d.mp4'\n" 1 2 3 4 5 6 > $O/list.txt
ffmpeg -v error -y -f concat -safe 0 -i $O/list.txt -c copy $O/video.mp4
TOT=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $O/video.mp4)
T4=$(echo "3.711*2+5.567" | bc)          # mulai talking
T5=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $O/s4.mp4); T5=$(echo "$T4+$T5"|bc)
ffmpeg -v error -y -i $O/video.mp4 -ss 20.34 -i $S/musik.mp4 -i $O/speech.wav -filter_complex "
 [1:a]atrim=duration=$TOT,asetpts=PTS-STARTPTS,aresample=48000,volume='if(between(t,$T4+0.25,$T5-0.25),0.18,1)':eval=frame,afade=out:st=$(echo "$TOT-1.5"|bc):d=1.5[m];
 [2:a]adelay=$(echo "$T4*1000/1"|bc)|$(echo "$T4*1000/1"|bc),apad[s];
 [m][s]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]" \
 -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart -shortest out.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 out.mp4
