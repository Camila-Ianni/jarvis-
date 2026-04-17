import re
from utilities.GeneralUtilities import IS_MACOS, IS_WIN
import os
import subprocess
import tempfile
import threading
from gtts import gTTS
import requests

try:
    from pydub import AudioSegment, playback

    # patch pydup - hide std output
    FNULL = open(os.devnull, 'w')
    _subprocess_call = playback.subprocess.call
    playback.subprocess.call = lambda cmd: _subprocess_call(cmd, stdout=FNULL, stderr=subprocess.STDOUT)


    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False




if not IS_MACOS:
    import pyttsx3

_SPEECH_LOCK = threading.RLock()


def create_voice(self, gtts_status, rate=180):
    """
    Checks that status of gtts engine, and calls the correct speech engine
    :param rate: Speech rate for the engine (if supported by the OS)
    """

    if IS_MACOS and os.environ.get("JARVIS_ELEVENLABS_API_KEY"):
        return VoiceElevenLabsMac()
    if PYDUB_AVAILABLE and gtts_status is True:
        return VoiceGTTS()
    else:
        if IS_MACOS:
            return VoiceMac()
        elif IS_WIN:
            return VoiceWin(rate)
        else:
            try:
                return VoiceLinux(rate)
            except OSError:
                return VoiceNotSupported()


def remove_ansi_escape_seq(text):
    """
    This method removes ANSI escape sequences (such as a colorama color
    code) from a string so that they aren't spoken.
    :param text: The text that may contain ANSI escape sequences.
    :return: The text with ANSI escape sequences removed.
    """
    if text:
        text = re.sub(r'''(\x9B|\x1B\[)[0-?]*[ -\/]*[@-~]''', '', text)
    return text


# class Voice:
#     """
#     ABOUT: This class is the Voice of Jarvis.
#         The methods included in this class
#         generate audio output of Jarvis while
#         interacting with the user.
#     DOCUMENTATION on pyttsx3:
#         https://pyttsx3.readthedocs.io/en/latest/
#     """

class VoiceGTTS():
    def text_to_speech(self, speech):
        with _SPEECH_LOCK:
            speech = remove_ansi_escape_seq(speech)
            tts = gTTS(speech, lang="en")
            tts.save("voice.mp3")
            audio = AudioSegment.from_mp3('voice.mp3')
            playback.play(audio)
            os.remove("voice.mp3")


class VoiceMac():
    def text_to_speech(self, speech):
        with _SPEECH_LOCK:
            speech = remove_ansi_escape_seq(speech)
            # "Daniel" is a close built-in macOS voice profile for a Jarvis-like tone.
            voice_name = os.environ.get("JARVIS_MAC_VOICE", "Daniel")
            speech_rate = os.environ.get("JARVIS_MAC_RATE", "170")
            subprocess.run(
                ["say", "-v", voice_name, "-r", speech_rate, speech],
                check=False)


class VoiceElevenLabsMac():
    def __init__(self):
        self.api_key = os.environ.get("JARVIS_ELEVENLABS_API_KEY", "")
        self.voice_id = os.environ.get("JARVIS_ELEVENLABS_VOICE_ID", "YXpFCvM1S3JbWEJhoskW")
        self.model_id = os.environ.get("JARVIS_ELEVENLABS_MODEL_ID", "eleven_turbo_v2_5")

    def text_to_speech(self, speech):
        with _SPEECH_LOCK:
            speech = remove_ansi_escape_seq(speech)
            if not speech:
                return
            if not self.api_key:
                VoiceMac().text_to_speech(speech)
                return

            endpoint = f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}"
            headers = {
                "xi-api-key": self.api_key,
                "Content-Type": "application/json"
            }
            payload = {
                "text": speech,
                "model_id": self.model_id,
                "voice_settings": {
                    "stability": 0.42,
                    "similarity_boost": 0.85,
                    "style": 0.40,
                    "use_speaker_boost": True
                }
            }

            try:
                response = requests.post(
                    endpoint,
                    headers=headers,
                    json=payload,
                    params={"output_format": "mp3_44100_128"},
                    timeout=20)
                response.raise_for_status()
            except requests.exceptions.RequestException as exc:
                print(f"ElevenLabs TTS failed, using macOS voice fallback: {exc}")
                VoiceMac().text_to_speech(speech)
                return

            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_file:
                    tmp_file.write(response.content)
                    tmp_path = tmp_file.name
                subprocess.run(["afplay", tmp_path], check=False)
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    os.remove(tmp_path)


class Voice_general():
    def __init__(self, rate):
        self.rate = rate
        self.min_rate = 50
        self.max_rate = 500
        self.create()

    def create(self):
        self.engine = pyttsx3.init()
        self.engine.setProperty('rate', self.rate)

    def destroy(self):
        """
        Destroys a pyttsx3 object in order
        to create a new one in the next interaction.
        """
        del self.engine


class VoiceLinux(Voice_general):
    def __init__(self, rate):
        super().__init__(rate)

    def text_to_speech(self, speech):
        """
        :param speech: The text we want Jarvis to generate as audio
        :return: Nothing to return.
        A bug in pyttsx3 causes segfault if speech is '', so used 'if' to avoid that.
        Instability in the pyttsx3 engine can cause problems if the engine is
        not created and destroyed every time it is used.
        """
        if speech != '':
            speech = remove_ansi_escape_seq(speech)
            self.create()
            self.engine.say(speech)
            self.engine.runAndWait()
            self.destroy()

    def change_rate(self, delta):
        """
        Changes the speech rate which is used to set the speech
        engine rate. Restrict the rate to a usable range.
        :param delta: The amount to modify the rate from the current rate.
        Note: The actual engine rate is set by create().
        """
        if self.rate + delta > self.max_rate:
            self.rate = self.max_rate
        elif self.rate + delta < self.min_rate:
            self.rate = self.min_rate
        else:
            self.rate = self.rate + delta


class VoiceWin():

    def __init__(self, rate):
        self.rate = rate
        self.min_rate = 50
        self.max_rate = 500
        self.create()

    def create(self):
        self.engine = pyttsx3.init()
        self.engine.setProperty('rate', self.rate)

    def destroy(self):
        """
        This method destroys a pyttsx3 object in order
        to create a new one in the next interaction.
        :return: Nothing to return.
        """
        del self.engine

    def text_to_speech(self, speech):
        """
        This method converts a text to speech.
        :param speech: The text we want Jarvis to generate as audio
        :return: Nothing to return.

        Instability in the pyttsx3 engine can cause problems if the engine is
        not created and destroyed every time it is used.
        """
        speech = remove_ansi_escape_seq(speech)
        self.create()
        self.engine.setProperty('rate', 170)  # setting up new voice rate
        voices = self.engine.getProperty('voices')  # getting details of current voice
        self.engine.setProperty('voices', voices[1].id)  # changing index, changes voices. 1 for female
        self.engine.say(speech)
        self.engine.runAndWait()
        self.destroy()

    def change_rate(self, delta):
        """
        This method changes the speech rate which is used to set the speech
        engine rate. Restrict the rate to a usable range.
        :param delta: The amount to modify the rate from the current rate.

        Note: The actual engine rate is set by create().
        """
        if self.rate + delta > self.max_rate:
            self.rate = self.max_rate
        elif self.rate + delta < self.min_rate:
            self.rate = self.min_rate
        else:
            self.rate = self.rate + delta


class VoiceNotSupported():
    def __init__(self):
        self.warning_print = False

    def text_to_speech(self, speech):
        if not self.warning_print:
            print(
                "Speech not supported! Please install pyttsx3 text-to-speech engine (sapi5, nsss or espeak)")
            self.warning_print = True
