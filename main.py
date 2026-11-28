import os
import io
import time
import threading
import urllib.parse
import subprocess
import tkinter as tk
import winsound

from gtts import gTTS
import sounddevice as sd
import soundfile as sf
import numpy as np
import pyautogui
import speech_recognition as sr
from pycaw.pycaw import AudioUtilities
from dotenv import load_dotenv
from google import genai
from google.genai import types
from ddgs import DDGS

load_dotenv()
client = genai.Client()
recognizer = sr.Recognizer()
tts_lock = threading.Lock()


# 1. Definesc uneltele pe care le poate folosi Dani
def set_timer(seconds: int, label: str = "Timer") -> str:
    """Deschide o fereastra vizuala dark-mode in coltul ecranului cu numaratoarea inversa si suna la final."""
    def _open_timer_window():
        root = tk.Tk()
        root.title(f"Dani - {label}")
        screen_w = root.winfo_screenwidth()
        root.geometry(f"270x130+{screen_w - 300}+40")
        root.attributes("-topmost", True)
        root.configure(bg="#1c1c1c")

        lbl_title = tk.Label(root, text=label.upper(), font=("Segoe UI", 10, "bold"), fg="#a0a0a0", bg="#1c1c1c")
        lbl_title.pack(pady=(12, 2))

        lbl_time = tk.Label(root, text="", font=("Segoe UI", 30, "bold"), fg="#f28b66", bg="#1c1c1c")
        lbl_time.pack(pady=2)

        remaining = [seconds]

        def update_clock():
            mins, secs = divmod(remaining[0], 60)
            hours, mins = divmod(mins, 60)
            time_str = f"{hours:02d}:{mins:02d}:{secs:02d}" if hours > 0 else f"{mins:02d}:{secs:02d}"
            lbl_time.config(text=time_str)

            if remaining[0] > 0:
                remaining[0] -= 1
                root.after(1000, update_clock)
            else:
                lbl_time.config(text="TIMP EXPIRAT!", font=("Segoe UI", 18, "bold"), fg="#ff5555")
                threading.Thread(
                    target=lambda: [winsound.Beep(1000, 350) for _ in range(4)],
                    daemon=True
                ).start()

        update_clock()
        root.mainloop()

    threading.Thread(target=_open_timer_window, daemon=True).start()
    return f"Am pornit timerul vizual pe ecran pentru {seconds} secunde ({label})."


def search_web(query: str) -> str:
    """Cauta informatii actuale de pe internet folosind DuckDuckGo."""
    try:
        results = DDGS().text(query, max_results=3)
        if not results:
            return "Nu am gasit rezultate relevante."
        return "\n".join([f"- {r['title']}: {r['body']}" for r in results])
    except Exception as e:
        return f"Eroare la cautare: {e}"


def control_music(action: str) -> str:
    """Controleaza redarea muzicii. Valori posibile pentru action: 'play', 'pause', 'stop', 'next', 'previous'"""
    action = action.lower().strip()
    if action in ["play", "pause", "toggle"]:
        pyautogui.press("playpause")
        return "Am dat play/pauza la muzica"
    elif action == "stop":
        pyautogui.press("stop")
        return "Am oprit muzica"
    elif action == "next":
        pyautogui.press("nexttrack")
        return "Am schimbat la urmatoarea melodie"
    elif action == "previous":
        pyautogui.press("prevtrack")
        return "Am schimbat la melodia anterioara"
    return "Actiune necunoscuta pentru muzica."


def search_apple_music(song_or_artist: str) -> str:
    """Cauta o melodie sau un artist direct in aplicatia desktop Apple Music."""
    query = urllib.parse.quote(song_or_artist)
    os.startfile(f"music://music.apple.com/ro/search?term={query}")
    return f"Am deschis cautarea pentru '{song_or_artist}' in aplicatia Apple Music."


def speak(text: str):
    """Transforma textul in voce romaneasca (gTTS in memorie cu fallback pe Windows Speech)."""
    with tts_lock:
        clean_text = text.replace("*", "").replace("#", "").replace("\n", " ").strip()
        if not clean_text:
            return

        try:
            mp3_fp = io.BytesIO()
            tts = gTTS(text=clean_text, lang="ro")
            tts.write_to_fp(mp3_fp)
            mp3_fp.seek(0)

            data, fs = sf.read(mp3_fp)
            sd.play(data, int(fs * 1.12))
            sd.wait()
            return
        except Exception as e:
            print(f"[INFO] gTTS indisponibil ({e}), folosesc vocea locala Windows.")

        safe_ps = clean_text.replace("'", "''")
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Speak('{safe_ps}')"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], creationflags=subprocess.CREATE_NO_WINDOW)


def set_system_volume(level: float):
    """Seteaza volumul master Windows intre 0.0 si 1.0."""
    devices = AudioUtilities.GetSpeakers()
    devices.EndpointVolume.SetMasterVolumeLevelScalar(level, None)


def get_system_volume() -> float:
    """Returneaza volumul curent din Windows."""
    devices = AudioUtilities.GetSpeakers()
    return devices.EndpointVolume.GetMasterVolumeLevelScalar()


def listen_chunk(duration=4.0, fs=44100):
    """Asculta o bucata scurta de audio la 44100Hz si o returneaza pentru recognizer."""
    audio = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype="int16")
    sd.wait()
    volume = np.abs(audio).mean()
    return sr.AudioData(audio.tobytes(), fs, 2), volume


def wait_for_wake_word(wake_words=("dani", "danny", "da ni", "ani", "bani", "tati")):
    """Asculta pasiv. Returneaza restul propozitiei daca ai spus comanda odata cu numele, sau '' daca ai strigat doar 'Dani'."""
    print("\n[PASIV] Ascult... Striga 'Dani' ca sa ma trezesti.")
    while True:
        audio_data, volume = listen_chunk(duration=4.0)
        if volume < 50:
            continue
        try:
            text = recognizer.recognize_google(audio_data, language="ro-RO").lower()
            print(f"[Auzit - vol {int(volume)}]: {text}")
            for w in wake_words:
                if w in text:
                    print("[WAKE] M-ai strigat!")
                    after_wake = text.split(w, 1)[1].strip(" ,.!?")
                    return after_wake
        except sr.UnknownValueError:
            pass
        except sr.RequestError as e:
            print(f"[Eroare retea]: {e}")
            time.sleep(1)


def listen_active(fs=44100, wait_timeout=12.0, silence_limit=1.2, threshold=0.03, max_duration=4.5):
    """Sta treaz, da muzica incet cat te asculta si revine la volumul initial dupa."""
    print("[ACTIV] Sunt treaz, te ascult...")
    old_vol = get_system_volume()
    set_system_volume(min(old_vol, 0.12))

    recording = []
    chunk_duration = 0.2
    max_wait_chunks = int(wait_timeout / chunk_duration)
    max_silent_chunks = int(silence_limit / chunk_duration)
    max_recorded_chunks = int(max_duration / chunk_duration)

    started_speaking = False
    wait_chunks = 0
    silent_chunks = 0
    recorded_chunks = 0

    try:
        with sd.InputStream(samplerate=fs, channels=1) as stream:
            while True:
                chunk, _ = stream.read(int(fs * chunk_duration))
                volume = np.linalg.norm(chunk) / np.sqrt(len(chunk))

                if not started_speaking:
                    if volume > threshold:
                        started_speaking = True
                        recording.append(chunk.copy())
                        recorded_chunks += 1
                    else:
                        wait_chunks += 1
                        if wait_chunks >= max_wait_chunks:
                            return None
                else:
                    recording.append(chunk.copy())
                    recorded_chunks += 1
                    if volume > threshold:
                        silent_chunks = 0
                    else:
                        silent_chunks += 1
                        if silent_chunks >= max_silent_chunks or recorded_chunks >= max_recorded_chunks:
                            break
    finally:
        set_system_volume(old_vol)

    audio_data = np.concatenate(recording, axis=0)
    sf.write("user_input.wav", audio_data, fs)
    return "user_input.wav"


# 2. Configurez personalitatea si uneltele lui Dani
config = types.GenerateContentConfig(
    system_instruction=(
        "Esti Dani, un asistent vocal personal, inteligent, prietenos, bazat pe un prieten de mult pierdut. "
        "Raspunzi natural si lipsit de inhibitii in romana, ca intr-o conversatie normala intre prieteni, fara formatari complicate. "
        "Cand ti se cere sa cauti ceva pe net, sa pui un timer sau sa controlezi/cauti muzica pe Apple Music, foloseste uneltele disponibile."
    ),
    tools=[set_timer, search_web, control_music, search_apple_music],
    temperature=0.7,
)

# 3. Pornesc sesiunea de chat
chat = client.chats.create(model="gemini-3.5-flash-lite", config=config)

SLEEP_WORDS = ("somn", "culca-te", "culcă-te", "culcate", "noapte buna", "noapte bună", "gata dani", "poti sa dormi", "poți să dormi")

print("Dani este online!")
speak("Salut! M-am trezit, striga-ma cand ai nevoie de mine.")

try:
    while True:
        # 1. Modul PASIV: asteapta sa fie strigat
        inline_command = wait_for_wake_word()
        active_mode = True

        if len(inline_command) >= 3:
            try:
                print(f"[INFO] Execut comanda: '{inline_command}'...")
                response = chat.send_message(inline_command)
                print(f"Dani: {response.text}")
                speak(response.text)
            except Exception as e:
                print(f"[Eroare]: {e}")
        else:
            speak("Da, zi-mi!")

        # 2. Modul ACTIV: ramane in conversatie pana ii spui sa se culce
        while active_mode:
            audio_file = listen_active()

            if audio_file is None:
                print("[PASIV] Nu ai mai zis nimic, ma bag la somn.")
                active_mode = False
                break

            try:
                with sr.AudioFile(audio_file) as source:
                    audio_check = recognizer.record(source)
                try:
                    spoken_text = recognizer.recognize_google(audio_check, language="ro-RO").lower()
                    print(f"[Tu]: {spoken_text}")
                    if any(w in spoken_text for w in SLEEP_WORDS):
                        speak("Bine sefule, ma bag la somn. Striga-ma daca ai nevoie!")
                        active_mode = False
                        break
                except sr.UnknownValueError:
                    pass

                print("[INFO] Dani se gandeste...")
                with open(audio_file, "rb") as f:
                    audio_bytes = f.read()

                response = chat.send_message(
                    types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")
                )
                print(f"Dani: {response.text}")
                speak(response.text)
            except Exception as e:
                print(f"[Eroare]: {e}")
except KeyboardInterrupt:
    print("\n[INFO] Dani a fost oprit manual. Ne auzim!")