"""Isolated local CPU transcription worker. No audio files or device access."""
import json
import math
import sys


def decode(model,pcm,language,partial,names=""):
    import numpy as np
    audio=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768.
    # Give short commands and preferred names more context. Keep English
    # hints out of multilingual speech and automatic language detection.
    terms=[]
    if language=="en" and audio.size<=3*16000:
        terms.append("Chrome, Google, Notepad, Calculator, File Explorer, Jarvis")
    if language=="en" and names:
        terms.append(names+", podcast, YouTube")
    hints=", ".join(terms) or None
    segments,info=model.transcribe(audio,language=None if language=="auto" else language,
        hotwords=hints,
        beam_size=1 if partial else 3,temperature=0,condition_on_previous_text=False,
        without_timestamps=True,max_new_tokens=112,suppress_blank=True,
        vad_filter=True,vad_parameters={"threshold":0.32,"min_speech_duration_ms":80,
                                        "min_silence_duration_ms":650,"speech_pad_ms":260})
    parts=list(segments)
    if not parts or info.language not in ("en","hi","kn"):
        return {"text":"","score":0}
    text=" ".join(s.text.strip() for s in parts).strip()
    # This score is a conservative routing heuristic, not a probability.
    score=min(math.exp(min(0,s.avg_logprob))*(1-min(1,s.no_speech_prob)) for s in parts)
    if any(s.compression_ratio>2.3 for s in parts) or " ".join(text.lower().split()).strip(" .!") in (
            "thank you for watching","thanks for watching","subscribe to my channel","please subscribe"):
        return {"text":"","score":0}
    return {"text":text, "score":int(100*score)}


def run():
    from faster_whisper import WhisperModel
    model=WhisperModel(sys.argv[1],device="cpu",compute_type="int8",cpu_threads=6,
                       num_workers=1,local_files_only=True)
    stream=sys.stdin.buffer
    while header:=stream.readline(4096):
        size,lang,partial,names=json.loads(header)
        if not 3200<=size<=480000 or size%2 or lang not in ("en","hi","kn","auto") or len(names)>280:
            break
        pcm=stream.read(size)
        if len(pcm)!=size:
            break
        try:
            result=decode(model,pcm,lang,partial,names)
        except Exception:
            result={"error":True}
        print(json.dumps(result,ensure_ascii=True),flush=True)
        del pcm,result


if __name__=="__main__":
    run()
