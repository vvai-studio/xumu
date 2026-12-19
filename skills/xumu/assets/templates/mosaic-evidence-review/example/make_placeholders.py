"""Create a short, original 120 BPM rhythm and sync cues. No downloads."""
import json
import math
import subprocess
from array import array
from pathlib import Path

here = Path(__file__).resolve().parent
data = json.loads((here / 'content.json').read_text('utf-8'))
rate = 48000
length = round(rate * data['duration'])
buf = array('f', [0.0]) * length

def note(t, hz, gain, seconds, decay=6, pitch=0):
    start = round(t * rate)
    for i in range(min(int(rate * seconds), length - start)):
        u = i / rate
        env = min(1, i / 120) * math.exp(-decay * u / seconds)
        buf[i + start] += gain * env * math.sin(math.tau * (hz * u + pitch * (1 - math.exp(-32*u))))

for i in range(math.ceil(data['duration'] * 2)):
    root = [146.83, 196, 164.81, 220][(i//8)%4]
    note(i/2, 57, .142, .27, 6, 1.8)
    note(i/2, root/2, .08, .36)
    if i%2:
        note(i/2, 196, .065, .12, 7, 3)
    for k in (1, 1.5, 2.25):
        note(i/2+.25, root*k, .042, .25)
    note(i/2+.25, 4835, .021, .055, 7, 20)
for t in data['cuts'][1:]:
    note(t-.11, 430, .078, .26, 4, -9)
    note(t, 198, .15, .24, 7, 2)
cues = list(data['soundCues'])
if data.get('showOriginal') is True and data.get('truth'):
    for guess, truth, cue in zip(data['report'], data['truth'], data['hitTimes']):
        if cue is not None and guess == truth and guess != '?':
            cues.append(data['cuts'][3] + cue)
for t in sorted(cues):
    note(t, 784, .088, .19)
    note(t+.08, 1174.66, .056, .17)
subprocess.run(['ffmpeg','-v','error','-y','-f','f32le','-ar',str(rate),'-ac','1','-i','-',
                '-af',f"afade=t=out:st={data['duration']-.5}:d=0.5",
                '-ac','2',str(here/'pulse.wav')], input=buf.tobytes(), check=True)
for portrait in [False, True]:
    clone = dict(data, audio='pulse.wav')
    if portrait:
        clone.update(width=1080, height=1920)
    (here/('portrait.json' if portrait else 'demo.json')).write_text(
        json.dumps(clone, ensure_ascii=False, indent=2), 'utf-8')
