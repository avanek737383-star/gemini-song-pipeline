from pathlib import Path
import bisect, json
import mido

def events(path):
    midi=mido.MidiFile(path)
    tempo_events=[(0,500000)]; absolute=0
    for msg in mido.merge_tracks(midi.tracks):
        absolute+=msg.time
        if msg.type=='set_tempo': tempo_events.append((absolute,msg.tempo))
    result={}
    for track in midi.tracks:
        tick=0; notes=[]
        for msg in track:
            tick+=msg.time
            if msg.type!='note_on' or not msg.velocity: continue
            sec=0.; last=0; tempo=500000
            for at,new in tempo_events:
                if at>tick: break
                sec+=mido.tick2second(at-last,midi.ticks_per_beat,tempo);last=at;tempo=new
            sec+=mido.tick2second(tick-last,midi.ticks_per_beat,tempo)
            notes.append((sec,msg.note))
        if notes:result[track.name]=notes
    return result

def verify(reference, playback, report):
    expected=events(reference); actual=events(playback); data={}
    for part,notes in expected.items():
        if 'Drum' in part: continue  # notation maps GM percussion pitches to staff positions
        found=actual.get(part,[]); by_pitch={}
        for t,pitch in found:by_pitch.setdefault(pitch,[]).append(t)
        errors=[]
        for t,pitch in notes:
            values=by_pitch.get(pitch,[]); at=bisect.bisect_left(values,t)
            errors.append(min([abs(t-values[i]) for i in (at-1,at) if 0<=i<len(values)],default=999.))
        ordered=sorted(errors); p95=ordered[min(len(ordered)-1,int(len(ordered)*.95))]
        aligned=sum(e<=.08 for e in errors)/len(errors)
        data[part]={'notes':len(notes),'fraction_within_80ms':aligned,'p95_seconds':p95,'maximum_seconds':max(errors)}
        if aligned<.99 or p95>.08:
            Path(report).write_text(json.dumps(data,indent=2));raise RuntimeError(f'Score timing verification failed for {part}: {data[part]}')
    Path(report).write_text(json.dumps(data,indent=2))
    print('PASS: score note timing matches transcription for every melodic part (>=99% within 80 ms)',flush=True)
    return data
