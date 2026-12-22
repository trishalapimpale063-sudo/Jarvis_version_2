"""One local decoder for the command bar. It receives PCM bytes, never a mic device."""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / "models" / "speech-runtime" / "Scripts" / "python.exe"
MODEL = ROOT / "models" / "whisper-small"
WORKER = Path(__file__).with_name("speech_worker.py")
IDLE_SECONDS = 120
LANGUAGES = {"English preferred":"en", "Hindi preferred":"hi", "Kannada preferred":"kn", "Automatic":"auto"}


def installed():
    return PYTHON.is_file() and WORKER.is_file() and all((MODEL/name).is_file() for name in (
        "model.bin","config.json","tokenizer.json","vocabulary.txt"))


def _terminate_worker(p):
    if p.poll() is not None:
        return
    # A Windows venv can start a redirector. Its child holds the pipe and
    # can keep a timed-out read blocked after the redirector itself exits.
    if os.name=="nt":
        import psutil
        try:
            for child in psutil.Process(p.pid).children():
                if str(WORKER) in child.cmdline() and p.poll() is None:
                    child.kill()
        except psutil.Error:
            pass
    if p.poll() is None:
        p.kill()


class LocalSpeech:
    """Keep one CPU worker warm between holds, bound inference and release it when idle."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.expiry = None
        self.closed = False
        self.retry = 0.
        self.hints = ""

    def _stop(self):
        p,self.process = self.process,None
        if p:
            try:
                p.stdin.close()
            except OSError:
                pass
            if p.poll() is None:
                _terminate_worker(p)
            p.wait(timeout=3)
            p.stdout.close()

    def _idle(self):
        with self.lock:
            if self.expiry is threading.current_thread():
                self._stop()

    def _renew(self):
        if self.expiry:
            self.expiry.cancel()
        self.expiry = threading.Timer(IDLE_SECONDS,self._idle)
        self.expiry.daemon = True
        self.expiry.start()

    def _ensure(self):
        if self.closed or monotonic()<self.retry or not installed():
            return False
        if not self.process or self.process.poll() is not None:
            self._stop()
            env = {k:v for k,v in os.environ.items() if k.upper() in (
                "SYSTEMROOT","WINDIR","PATH","USERPROFILE","LOCALAPPDATA","APPDATA","TEMP","TMP",
                "PROGRAMFILES","PROGRAMFILES(X86)","NUMBER_OF_PROCESSORS","SYSTEMDRIVE")}
            env.update(HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="6")
            self.process = subprocess.Popen([str(PYTHON),"-I","-B","-u",str(WORKER),str(MODEL)],
                cwd=str(ROOT),env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return True

    def warm(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            if self._ensure():
                self._renew()
        except (OSError,subprocess.SubprocessError):
            self.retry=monotonic()+30
        finally:
            self.lock.release()

    def recognize(self,pcm,language,partial):
        """None means unavailable. An empty result means no intelligible speech."""
        if not 3200 <= len(pcm) <= 480000 or len(pcm)%2:
            return "",0
        if not self.lock.acquire(blocking=not partial):
            return "",0
        try:
            if not self._ensure():
                return None
            p=self.process
            watchdog=threading.Timer(18,_terminate_worker,args=(p,))
            watchdog.daemon=True
            watchdog.start()
            try:
                lang=LANGUAGES.get(language,"en")
                header=json.dumps([len(pcm),lang,bool(partial),self.hints],ensure_ascii=True)
                p.stdin.write((header+"\n").encode("ascii"))
                p.stdin.write(pcm)
                p.stdin.flush()
                response=json.loads(p.stdout.readline(16384))
                if response.get("error"):
                    raise ValueError("Decoder unavailable")
                self._renew()
                return response["text"],int(response["score"])
            finally:
                watchdog.cancel()
        except (OSError,KeyError,ValueError,subprocess.SubprocessError) as exc:
            print("[Dictation] Local model unavailable:",type(exc).__name__)
            self.retry=monotonic()+30
            self._stop()
            return None
        finally:
            self.lock.release()

    def close(self):
        self.closed=True
        if self.expiry:
            self.expiry.cancel()
        if self.lock.acquire(blocking=False):
            try:
                self._stop()
            finally:
                self.lock.release()
        elif p:=self.process:
            _terminate_worker(p)


def normalize(text):
    # Command routing expects a space between a profile and the next action.
    return re.sub(r"(?i)(\bprofile),\s+(?=and\b)",r"\1 ",text.strip())


def decode(engine,pcm,language,partial):
    from core import offline_speech
    result=engine.recognize(pcm,language,partial)
    if engine.closed is True:
        return "",0,"cancelled"
    if result is not None:
        text,score=result
        text=normalize(text)
        # Very short phrases give the model little context. Only use Windows
        # confidence for an exact match on a small set of local app names.
        if (not partial and 0<score<75 and language=="English preferred" and
                re.fullmatch(r"(open|start|launch) (calculator|chrome|notepad|file explorer)[.!?]?",text,re.I)):
            try:
                other,rating=offline_speech.command(pcm)
                if other.casefold().rstrip(".!?")==text.casefold().rstrip(".!?") and rating>=75:
                    return text,rating,"Whisper+Windows"
            except (OSError,RuntimeError,subprocess.SubprocessError):
                pass
        return text,score,"Whisper"
    # Retain the existing local backend if a model installation is incomplete.
    text,score=offline_speech.command(pcm)
    return text,score,"Windows"
