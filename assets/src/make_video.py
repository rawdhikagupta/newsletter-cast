"""Builds ../demo.mp4 from the rendered scenes and the real briefing audio.

Scenes: intro -> cover -> now playing (real audio + live waveform) -> outro.
Needs briefing.mp3: generate it from briefing.txt with newsletter_cast.text_to_mp3(text, "briefing.mp3", 1.25).
Re-render the scene PNGs first (headless Chrome), then: python make_video.py
"""
import subprocess

FPS, T = 30, 0.6                      # frame rate, crossfade length (s)
audio = "briefing.mp3"
A = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", audio], capture_output=True, text=True).stdout)
scenes = [("intro.png", 3.5), ("../cover.png", 4.5), ("nowplaying.png", A + 1.2), ("outro.png", 4.0)]
WAVE = dict(x=608, y=448, w=574, h=84)   # the empty strip in nowplaying.html's card

inputs, chains = [], []
for i, (img, d) in enumerate(scenes):
    inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d:.2f}", "-i", img]
    frames = int(d * FPS)
    if img == "nowplaying.png":   # no zoom: the waveform overlay must stay aligned with the card
        chains.append(f"[{i}:v]scale=1280:720,fps={FPS},setsar=1[s{i}]")
        continue
    # gentle push-in, centred
    chains.append(f"[{i}:v]scale=2560:1440,zoompan=z='1+0.035*on/{frames}':d={frames}:"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps={FPS},setsar=1[s{i}]")
inputs += ["-i", audio]
ai = len(scenes)

# start the voice when the now-playing scene has faded in
offsets, t = [], 0.0
for d in [s[1] for s in scenes[:-1]]:
    t += d - T
    offsets.append(t)
voice_at = offsets[1] + T
delay_ms = int(voice_at * 1000)

chains.append(f"[{ai}:a]asplit[a1][a2]")
# Boosted copy for the visual only (the audio track is untouched); drawn at half size and
# scaled up 2x so the lines are thick enough to read.
chains.append(f"[a1]volume=6,showwaves=s={WAVE['w'] // 2}x{WAVE['h'] // 2}:mode=cline:scale=sqrt:draw=full:"
              f"rate={FPS}:colors=white,format=gray,scale={WAVE['w']}:{WAVE['h']}:flags=bicubic[mask]")
# Use the white wave as a stencil over solid orange (showwaves' own colours come out washed out).
chains.append(f"color=c=0xF97316:s={WAVE['w']}x{WAVE['h']}:r={FPS}:d={A:.2f}[col]")
chains.append(f"[col][mask]alphamerge,setpts=PTS+{voice_at}/TB[wv]")
chains.append(f"[s2][wv]overlay=x={WAVE['x']}:y={WAVE['y']}:eof_action=pass[s2w]")
labels = ["s0", "s1", "s2w", "s3"]
prev = labels[0]
for k in range(1, 4):
    out = f"x{k}"
    chains.append(f"[{prev}][{labels[k]}]xfade=transition=fade:duration={T}:offset={offsets[k-1]:.3f}[{out}]")
    prev = out
chains.append(f"[{prev}]fade=t=in:st=0:d=0.6,format=yuv420p[v]")
total = sum(d for _, d in scenes) - T * 3
chains.append(f"[a2]adelay={delay_ms}|{delay_ms},apad,atrim=0:{total:.2f}[a]")

subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains),
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{total:.2f}",
                "../demo.mp4"], check=True)
print(f"demo.mp4: {total:.1f}s, voice from {voice_at:.1f}s")
