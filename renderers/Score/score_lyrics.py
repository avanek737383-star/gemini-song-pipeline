from pathlib import Path
import json, re, subprocess
MODEL = Path('/Users/avanek/.cache/whisper/ggml-small.en.bin')

def vocal_evidence(audio, folder):
    """Reject ASR on vocal-stem bleed before interpreting words as singing."""
    import wave
    import numpy as np
    audio=Path(audio)
    if audio.name != 'vocals.wav' or not audio.with_name('other.wav').exists(): return True
    def power(path):
        with wave.open(str(path),'rb') as f:
            width=f.getsampwidth(); raw=f.readframes(f.getnframes())
        if width != 2: raise ValueError('Expected 16-bit separated stems')
        samples=np.frombuffer(raw,dtype=np.int16).astype(np.float64)/32768
        return float(np.mean(samples*samples))
    voice=power(audio)
    accompaniment=max(power(audio.with_name(s+'.wav')) for s in ('other','piano','guitar','bass','drums'))
    ratio=voice/max(accompaniment,1e-12)
    accepted=voice**.5>=.008 and ratio>=.04
    Path(folder,'vocal-evidence.json').write_text(json.dumps(dict(vocal_rms=voice**.5,power_ratio_vs_loudest_accompaniment=ratio,accepted=accepted),indent=2))
    print(f'Vocal evidence: RMS={voice**.5:.4f}, relative power={ratio:.3f}, accepted={accepted}',flush=True)
    return accepted

def transcribe(audio, folder):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    cache = folder/'words.json'
    if not vocal_evidence(audio,folder):
        if cache.exists() and json.loads(cache.read_text()):
            import shutil
            shutil.copy2(cache,folder/'rejected-asr-words.json')
        for filename in ('words.json','lyrics.json'): (folder/filename).write_text('[]')
        (folder/'lyrics.srt').write_text('')
        return []
    if cache.exists():
        return json.loads(cache.read_text())
    wav = folder/'lyrics-16k.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(audio),'-ar','16000','-ac','1',str(wav)],check=True)
    prefix = folder/'whisper'
    multilingual = 'Di╠' in str(folder)
    model = MODEL.with_name('ggml-base.bin') if multilingual else MODEL
    language = 'auto' if multilingual else 'en'
    with (folder/'whisper.log').open('w') as log:
        subprocess.run(['/opt/homebrew/bin/whisper-cli','-m',str(model),'-f',str(wav),'-l',language,'-oj','-osrt','-ml','1','-sow','-of',str(prefix),'-sns'],stdout=log,stderr=subprocess.STDOUT,check=True)
    raw = json.loads(prefix.with_suffix('.json').read_text())
    words=[]
    for seg in raw['transcription']:
        text=seg['text'].strip()
        if not text or re.search(r'\[|\]|\(|\)|♪|music|thank you for watching|subscribe',text,re.I):
            continue
        start=seg['offsets']['from']/1000; end=seg['offsets']['to']/1000
        if end <= start or not re.search(r'[a-zA-Z]',text):
            continue
        words.append(dict(start=start,end=end,text=text))
    cache.write_text(json.dumps(words,indent=2))
    lines=[]
    for w in words:
        if not lines or w['start']-lines[-1]['end']>1.1 or len(lines[-1]['text'])+len(w['text'])>52 or lines[-1]['text'].endswith(('.', '!', '?')):
            lines.append(w.copy())
        else:
            lines[-1]['text']+=' '+w['text']; lines[-1]['end']=w['end']
    (folder/'lyrics.json').write_text(json.dumps(lines,indent=2))
    def stamp(t):
        ms=round(t*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
        return f'{h:02}:{m:02}:{s:02},{ms:03}'
    (folder/'lyrics.srt').write_text('\n\n'.join(f"{i+1}\n{stamp(w['start'])} --> {stamp(w['end'])}\n{w['text']}" for i,w in enumerate(lines))+'\n')
    wav.unlink(missing_ok=True)
    return words

def inject(xml, parts, words, bpm):
    import xml.etree.ElementTree as ET
    tree=ET.parse(xml); root=tree.getroot()
    voices=[p for p in parts if p['key']=='vocals']
    if not voices or not words: return
    part=root.find(f"part[@id='{voices[0]['id']}']")
    candidates=[]; divisions=1.; measure_start=0.
    for measure in part.findall('measure'):
        cursor=0.; longest=0.; last_onset=0.
        for elem in measure:
            if elem.tag=='attributes' and elem.find('divisions') is not None:
                divisions=float(elem.findtext('divisions'))
            elif elem.tag in ('backup','forward'):
                cursor+=(-1 if elem.tag=='backup' else 1)*float(elem.findtext('duration','0'))/divisions
            elif elem.tag=='note':
                dur=float(elem.findtext('duration','0'))/divisions
                chord=elem.find('chord') is not None
                onset=last_onset if chord else cursor
                if elem.find('pitch') is not None and not chord and elem.find("tie[@type='stop']") is None:
                    candidates.append(((measure_start+onset)*60/bpm,elem))
                if not chord: last_onset=cursor; cursor+=dur
                longest=max(longest,cursor)
        measure_start+=longest
    used={}
    for word in words:
        if not candidates: break
        t,note=min(candidates,key=lambda x:abs(x[0]-word['start']))
        if abs(t-word['start'])>1.25: continue
        key=id(note)
        if key in used:
            used[key].text+=' '+word['text']
        else:
            lyric=ET.SubElement(note,'lyric',number='1'); ET.SubElement(lyric,'syllabic').text='single'
            used[key]=ET.SubElement(lyric,'text',{'font-family':'Arial','font-size':'10','font-weight':'normal'}); used[key].text=word['text']
    tree.write(xml,encoding='UTF-8',xml_declaration=True)
    print(f'Attached {len(words)} transcribed words to {len(used)} vocal notes',flush=True)
