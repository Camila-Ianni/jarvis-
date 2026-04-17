import audioop
import os
import subprocess
import threading
import time
import webbrowser

from plugin import alias, plugin, require
from utilities.GeneralUtilities import IS_MACOS

voice_control_installed = True
try:
    import pyaudio
    import speech_recognition as sr
except ImportError:
    voice_control_installed = False

offline_stt_available = True
try:
    import pocketsphinx  # noqa: F401
except ImportError:
    offline_stt_available = False

if voice_control_installed:
    requirements = []
else:
    requirements = [
        "voice_control_requirements (install SpeechRecognition + pyaudio and re-run setup.sh)"
    ]

SPOTIFY_TRACK_URI = "spotify:track:39shmbIHICJ2Wxnk1fPSdz"
SPOTIFY_TRACK_URL = "https://open.spotify.com/track/39shmbIHICJ2Wxnk1fPSdz"
_ironman_session = None
_ironman_lock = threading.Lock()


def _wait_for_clap(stop_event):
    rate = 16000
    chunk = 1024
    calibration_chunks = 20
    multiplier = 2.0
    min_threshold = 260
    clap_cooldown = 0.35
    pre_listen_delay = 1.2

    audio = pyaudio.PyAudio()
    mic_index = os.environ.get("JARVIS_MIC_INDEX")
    if mic_index is not None:
        try:
            mic_index = int(mic_index)
        except ValueError:
            mic_index = None
    stream = audio.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=rate,
        input=True,
        input_device_index=mic_index,
        frames_per_buffer=chunk)
    try:
        ambient_levels = []
        for _ in range(calibration_chunks):
            frame = stream.read(chunk, exception_on_overflow=False)
            ambient_levels.append(audioop.rms(frame, 2))

        baseline = sum(ambient_levels) / len(ambient_levels)
        threshold = max(min_threshold, int(baseline * multiplier))
        dynamic_baseline = baseline
        last_clap = 0.0
        prev_rms = baseline
        armed_at = time.monotonic()

        while not stop_event.is_set():
            frame = stream.read(chunk, exception_on_overflow=False)
            rms_value = audioop.rms(frame, 2)
            now = time.monotonic()

            # Track ambient noise slowly so the threshold adapts to room changes.
            dynamic_baseline = (dynamic_baseline * 0.97) + (rms_value * 0.03)
            dynamic_threshold = max(min_threshold, int(dynamic_baseline * multiplier))
            transient = rms_value - prev_rms
            prev_rms = rms_value

            # Prevent Jarvis own voice/speakers from triggering clap immediately.
            if now - armed_at < pre_listen_delay:
                continue

            # Clap looks like a short, sharp spike over ambient level.
            is_spike = rms_value >= dynamic_threshold and transient > max(80, int(dynamic_baseline * 0.25))
            if is_spike and now - last_clap > clap_cooldown:
                last_clap = now
                return True
        return False
    finally:
        stream.stop_stream()
        stream.close()
        audio.terminate()


def _play_spotify_track():
    if not IS_MACOS:
        webbrowser.open(SPOTIFY_TRACK_URL)
        return

    applescript = f"""
tell application "Spotify"
    play track "{SPOTIFY_TRACK_URI}"
end tell
"""
    try:
        subprocess.run(["osascript", "-e", applescript], check=True, capture_output=True, text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        webbrowser.open(SPOTIFY_TRACK_URL)


def _voice_command_loop(jarvis, stop_event):
    recognizer = sr.Recognizer()
    language = "en-US"

    jarvis.say("Voice mode activated. Say 'stop' to exit.")
    if offline_stt_available:
        jarvis.say("Offline speech recognition is enabled.")
    else:
        jarvis.say("Using online speech recognition.")

    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.8)

    while not stop_event.is_set():
        with sr.Microphone() as source:
            try:
                audio = recognizer.listen(source, timeout=1, phrase_time_limit=6)
            except sr.WaitTimeoutError:
                continue

        try:
            # Prefer offline STT to avoid network failures.
            if offline_stt_available:
                command = recognizer.recognize_sphinx(audio).strip().lower()
            else:
                command = recognizer.recognize_google(audio, language=language).strip().lower()
        except sr.UnknownValueError:
            continue
        except sr.RequestError:
            jarvis.say("I could not connect to the speech recognition service.")
            typed_command = jarvis.input("Type a command (or 'stop'): ").strip().lower()
            if not typed_command:
                continue
            command = typed_command

        if command in {"stop", "exit", "goodbye"}:
            jarvis.say("Exiting Ironman mode.")
            stop_event.set()
            return

        jarvis.say(f"Understood: {command}", speak=False)
        jarvis.eval(command)


class IronmanSession:
    def __init__(self, jarvis):
        self.jarvis = jarvis
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="jarvis-ironman")

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)

    def is_running(self):
        return self.thread.is_alive()

    def _run(self):
        try:
            self.jarvis.enable_voice()
            self.jarvis.say("Ironman mode is armed. Clap once and I will start immediately.")
            if not _wait_for_clap(self.stop_event):
                return
            _play_spotify_track()
            self.jarvis.say("Good evening. I am Jarvis. I'm ready to assist you.")
            _voice_command_loop(self.jarvis, self.stop_event)
        finally:
            with _ironman_lock:
                global _ironman_session
                if _ironman_session is self:
                    _ironman_session = None


@require(native=requirements)
@plugin("ironman mode")
def ironman_mode(jarvis, s):
    """
    Hands-free mode:
    1) waits for a clap
    2) opens Spotify with "Should I Stay or Should I Go" by The Clash
    3) greets with voice and executes spoken commands
    """
    with _ironman_lock:
        global _ironman_session
        if _ironman_session is not None and _ironman_session.is_running():
            jarvis.say("Ironman mode is already running.")
            return
        _ironman_session = IronmanSession(jarvis)
        _ironman_session.start()
    jarvis.say("Ironman mode started in background. You can keep using Jarvis commands.")


@require(native=requirements)
@alias("detener ironman mode")
@plugin("stop ironman mode")
def stop_ironman_mode(jarvis, s):
    with _ironman_lock:
        global _ironman_session
        if _ironman_session is None or not _ironman_session.is_running():
            jarvis.say("Ironman mode is not running.")
            return
        session = _ironman_session
    session.stop()
    jarvis.say("Ironman mode stopped.")
