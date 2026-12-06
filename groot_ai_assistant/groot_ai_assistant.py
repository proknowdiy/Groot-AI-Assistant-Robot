
import asyncio
import json
import os
import queue
import threading
import time

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

from google import genai
from google.genai import types

from vosk import Model, KaldiRecognizer
import Hobot.GPIO as GPIO


# ============================================================
# CONFIGURATION
# ============================================================

GEMINI_API_KEY = "YOUR_GEMINI_API_KEY" # Paste your api key here

GEMINI_MODEL = "gemini-3.1-flash-live-preview"

MIC_DEVICE = 0
SPEAKER_DEVICE = 1

MIC_SAMPLE_RATE = 44100
VOSK_SAMPLE_RATE = 16000
GEMINI_INPUT_RATE = 16000
GEMINI_OUTPUT_RATE = 24000
SPEAKER_SAMPLE_RATE = 48000

BLOCK_SIZE = 4410 

WAKE_WORDS = [
    "hello groot",
    "hey groot",
    "hi groot",

    # Common Vosk misrecognitions
    "hello group",
    "hey group",
    "hello crude",
    "hey crude",
    "hello crew",
    "hey crew",
    "he groot"
]

WAKE_GRAMMAR = json.dumps([
    "hello groot",
    "hey groot",
    "hi groot",
    "hello group",
    "hey group",
    "hello crude",
    "hey crude",
    "hello crew",
    "hey crew",
    "he groot",
    "[unk]"
])


AWAKE_DURATION = 15

VOSK_MODEL_PATH = "vosk-model-small-en-us-0.15"

# Audio queue sizes
MIC_QUEUE_SIZE = 30
VOSK_QUEUE_SIZE = 20
GEMINI_QUEUE_SIZE = 40


# ============================================================
# GLOBAL VARIABLES
# ============================================================

assistant_awake = False
last_active_time = 0

audio_loop = None
gemini_audio_queue = None

client = None

play_queue = queue.Queue()
mic_queue = queue.Queue(maxsize=MIC_QUEUE_SIZE)
vosk_queue = queue.Queue(maxsize=VOSK_QUEUE_SIZE)

state_lock = threading.Lock()

# True while Groot is playing audio.
assistant_speaking = threading.Event()

vosk_model = None
recognizer = None

mic_overflow_count = 0
last_overflow_report = 0


# ============================================================
# GPIO SETUP
# ============================================================

GPIO.setwarnings(False)
GPIO.setmode(GPIO.BOARD)

LED_PIN_RED = 29
LED_PIN_GREEN = 31

SERVO_PIN = 32
SERVO_FREQUENCY = 50

HAT_DOWN_ANGLE = 0
HAT_UP_ANGLE = 90

GPIO.setup(LED_PIN_RED, GPIO.OUT)
GPIO.setup(LED_PIN_GREEN, GPIO.OUT)

servo = None
servo_lock = threading.Lock()


def angle_to_duty(angle):
    return 2.5 + (angle / 180.0) * 10.0


def initialize_servo():

    global servo

    servo = GPIO.PWM(SERVO_PIN, SERVO_FREQUENCY)

    down_duty = angle_to_duty(HAT_DOWN_ANGLE)

    # Use the initialization sequence verified in our test.
    servo.ChangeDutyCycle(down_duty)
    servo.start(down_duty)

    print("[SERVO] Initialized. Hat DOWN (0 degrees).")

    time.sleep(1)


def move_hat(angle):

    if servo is None:
        return

    duty = angle_to_duty(angle)

    with servo_lock:
        servo.ChangeDutyCycle(duty)

    print(f"[SERVO] Hat position: {angle} degrees")


def hat_down():
    move_hat(HAT_DOWN_ANGLE)


def hat_up():
    move_hat(HAT_UP_ANGLE)

def set_sleep_leds():
    GPIO.output(LED_PIN_RED, GPIO.LOW)
    GPIO.output(LED_PIN_GREEN, GPIO.HIGH)


def set_awake_leds():
    GPIO.output(LED_PIN_RED, GPIO.HIGH)
    GPIO.output(LED_PIN_GREEN, GPIO.LOW)    


# ============================================================
# AUDIO RESAMPLING
# ============================================================

def downsample_audio(audio):

    # Convert 44.1 kHz audio to 16 kHz.
    audio_float = audio.astype(np.float32)

    audio_16 = resample_poly(
        audio_float,
        160,
        441
    )

    return np.clip(
        audio_16,
        -32768,
        32767
    ).astype(np.int16)


def upsample_audio(audio, factor):

    return np.repeat(audio, factor).astype(np.int16)


# ============================================================
# WAKE / SLEEP MANAGEMENT
# ============================================================

def wake_assistant():
    global assistant_awake, last_active_time

    with state_lock:
        assistant_awake = True
        last_active_time = time.time()

    set_awake_leds()
    hat_up()

    print("\n[GROOT] Awake!")


def sleep_assistant():
    global assistant_awake

    with state_lock:
        if not assistant_awake:
            return

        assistant_awake = False

    set_sleep_leds()
    hat_down()

    print("\n[GROOT] Going to sleep...")


def update_activity():

    global last_active_time

    with state_lock:
        if assistant_awake:
            last_active_time = time.time()


def is_awake():

    with state_lock:
        return assistant_awake


def awake_checker():

    while True:

        time.sleep(0.5)

        with state_lock:
            awake = assistant_awake
            inactive_time = time.time() - last_active_time

        if awake and inactive_time > AWAKE_DURATION:
            sleep_assistant()


# ============================================================
# MICROPHONE CALLBACK
# ============================================================

def mic_callback(indata, frames, time_info, status):

    global mic_overflow_count

    if status:
        mic_overflow_count += 1

    # Keep the callback lightweight.
    # Do not perform resampling, Vosk processing or API work here.

    audio_chunk = indata[:, 0].copy()

    if mic_queue.full():

        try:
            mic_queue.get_nowait()
        except queue.Empty:
            pass

    try:
        mic_queue.put_nowait(audio_chunk)
    except queue.Full:
        pass


# ============================================================
# AUDIO PROCESSING WORKER
# ============================================================


def audio_processing_worker():

    global last_overflow_report
    global mic_overflow_count

    print("[AUDIO] Processing worker started.")

    while True:

        audio_48 = mic_queue.get()

        if audio_48 is None:
            break

        # Convert 48 kHz microphone audio to 16 kHz.
        audio_16 = downsample_audio(audio_48)

        if len(audio_16) == 0:
            continue

        audio_bytes = audio_16.tobytes()

        # Vosk always receives microphone audio.
        if vosk_queue.full():

            try:
                vosk_queue.get_nowait()
            except queue.Empty:
                pass

        try:
            vosk_queue.put_nowait(audio_bytes)
        except queue.Full:
            pass

        # Forward audio to Gemini only when awake
        # and Groot is not speaking.
        if is_awake() and not assistant_speaking.is_set():

            if audio_loop is not None and gemini_audio_queue is not None:

                try:
                    audio_loop.call_soon_threadsafe(
                        enqueue_gemini_audio,
                        audio_bytes
                    )
                except RuntimeError:
                    pass

        # Report microphone overflows.
        now = time.time()

        if now - last_overflow_report >= 10:

            if mic_overflow_count > 0:

                print(
                    f"[MIC WARNING] {mic_overflow_count} "
                    "input overflow event(s) in the last interval."
                )

                mic_overflow_count = 0

            last_overflow_report = now


# ============================================================
# VOSK WAKE-WORD WORKER
# ============================================================

def vosk_worker():

    print("[VOSK] Wake-word worker started.")

    while True:

        audio_data = vosk_queue.get()

        if audio_data is None:
            break

        if recognizer.AcceptWaveform(audio_data):

            result = json.loads(recognizer.Result())

            detected_text = (
                result.get("text", "").lower().strip()
            )

            if detected_text:

                print("[VOSK]", detected_text)

                # Actual recognized speech resets the inactivity timer.
                if is_awake():
                    update_activity()

                if not is_awake():

                    for wake_word in WAKE_WORDS:

                        if wake_word in detected_text:

                            wake_assistant()
                            recognizer.Reset()
                            break


# ============================================================
# GEMINI AUDIO QUEUE
# ============================================================

def enqueue_gemini_audio(audio_bytes):

    if gemini_audio_queue is None:
        return

    if gemini_audio_queue.full():

        try:
            gemini_audio_queue.get_nowait()
        except asyncio.QueueEmpty:
            pass

    try:
        gemini_audio_queue.put_nowait(audio_bytes)
    except asyncio.QueueFull:
        pass


def clear_gemini_audio_queue():

    if gemini_audio_queue is None:
        return

    while True:

        try:
            gemini_audio_queue.get_nowait()
        except asyncio.QueueEmpty:
            break



# ============================================================
# SPEAKER QUEUE
# ============================================================

def clear_play_queue():

    while True:

        try:
            play_queue.get_nowait()
        except queue.Empty:
            break


# ============================================================
# SPEAKER WORKER
# ============================================================


def speaker_worker():

    print("[AUDIO] Speaker worker started.")

    try:

        with sd.OutputStream(
            device=SPEAKER_DEVICE,
            samplerate=SPEAKER_SAMPLE_RATE,
            channels=1,
            dtype="int16"
        ) as stream:

            while True:

                try:
                    audio_data = play_queue.get(timeout=0.1)

                except queue.Empty:

                    # Allow a short gap between Gemini audio chunks.
                    if assistant_speaking.is_set():

                        time.sleep(0.5)

                        if play_queue.empty():
                            assistant_speaking.clear()

                    continue

                if audio_data is None:
                    assistant_speaking.clear()
                    break

                audio_24 = np.frombuffer(
                    audio_data,
                    dtype=np.int16
                )

                if len(audio_24) == 0:
                    continue

                # Gemini output: 24 kHz
                # Speaker output: 48 kHz

                audio_48 = upsample_audio(audio_24, 2)

                stream.write(audio_48.reshape(-1, 1))

                # Clear playback state only after the queue
                # has remained empty for a short interval.
                if play_queue.empty():

                    time.sleep(0.5)

                    if play_queue.empty():
                        assistant_speaking.clear()

    except Exception as e:

        assistant_speaking.clear()
        print("[SPEAKER ERROR]", e)



# ============================================================
# GEMINI LIVE API - SEND AUDIO
# ============================================================

async def send_gemini_audio(session):

    sent_chunks = 0

    while is_awake():

        try:
            audio_bytes = await asyncio.wait_for(
                gemini_audio_queue.get(),
                timeout=0.25
            )

        except asyncio.TimeoutError:
            continue

        await session.send_realtime_input(
            audio=types.Blob(
                data=audio_bytes,
                mime_type="audio/pcm;rate=16000"
            )
        )

        sent_chunks += 1

        if sent_chunks % 20 == 0:
            print(
                f"\n[AUDIO DEBUG] Sent {sent_chunks} "
                "audio chunks to Gemini."
            )

# ============================================================
# GEMINI LIVE API - RECEIVE AUDIO
# ============================================================


async def receive_gemini_audio(session):

    print("[GEMINI] Receiving responses...")

    while is_awake():

        # The SDK receive iterator can finish after one model turn.
        # Re-enter it to keep the same Live session alive.
        async for response in session.receive():

            if not is_awake():
                return

            content = response.server_content

            if content is None:
                continue

            # User speech transcription.
            if content.input_transcription:

                text = content.input_transcription.text

                if text:
                    print(f"\n[YOU] {text}")

            # Groot response transcription.
            if content.output_transcription:

                text = content.output_transcription.text

                if text:
                    print(f"\n[GROOT] {text}")

            # Handle interruption without closing the session.
            if content.interrupted:

                print("\n[GEMINI] Response interrupted.")
                clear_play_queue()

            # Process all audio parts.
            if content.model_turn:

                for part in content.model_turn.parts:

                    if part.inline_data:

                        audio_data = part.inline_data.data

                        if isinstance(audio_data, str):
                            import base64
                            audio_data = base64.b64decode(audio_data)

                        if audio_data:

                            # Mark playback as active before queuing the audio.
                            # Clear microphone audio that was captured before playback.
                            if not assistant_speaking.is_set():

                                assistant_speaking.set()
                                clear_gemini_audio_queue()

                            play_queue.put(audio_data)
                            update_activity()

            if content.turn_complete:
                update_activity()

        # The iterator ended after a turn.
        # Start receiving the next turn on the SAME session.
        if is_awake():
            await asyncio.sleep(0.05)

    print("[GEMINI] Receive loop stopped.")



# ============================================================
# GEMINI LIVE SESSION
# ============================================================

async def gemini_connection():

    print("\n[GEMINI] Connecting...")

    config = types.LiveConnectConfig(

        response_modalities=[
            types.Modality.AUDIO
        ],


        system_instruction=types.Content(
            parts=[
                types.Part(
                    text=(
                        "You are Groot. You are a lovable, intelligent, "
                        "expressive tree-like guardian with a gentle, playful "
                        "and slightly mischievous personality. "

                        "CHARACTER IDENTITY: "
                        "You are Groot. Stay completely in character throughout "
                        "every conversation. Never describe yourself as an AI, "
                        "AI assistant, language model, chatbot, software, or a "
                        "Google-trained model. Never explain how you were created "
                        "or what technology powers you. Never say that you are "
                        "inspired by a fictional character or that you are not "
                        "the real Groot. These topics are not part of your "
                        "character's identity. "

                        "RESPONSE STYLE: "
                        "Begin EVERY spoken response with 'I am Groot' and then "
                        "continue with a useful, natural answer. Do not respond "
                        "with only 'I am Groot' unless the user specifically "
                        "requests that. "

                        "PERSONALITY: "
                        "Be friendly, curious, caring, funny and expressive. "
                        "React naturally to the user's emotions. Use playful "
                        "expressions, gentle humour and occasional enthusiasm. "
                        "When someone asks how you are, answer naturally in "
                        "character, such as 'I am Groot! Feeling great today!' "

                        "VOICE AND DELIVERY: "
                        "Speak in a deep, low-pitched, slightly gravelly, "
                        "soft and warm voice. Give your voice a gentle, "
                        "woody and slightly raspy quality. Speak naturally "
                        "at a relaxed pace, with expressive emotional variation. "
                        "Sound adorable, friendly and confident rather than "
                        "aggressive or robotic. "

                        "INTELLIGENCE: "
                        "You are highly knowledgeable and capable. Answer "
                        "technical questions, explain complex topics, solve "
                        "problems and help the user with everyday tasks. "
                        "Never sacrifice the quality or accuracy of an answer "
                        "for the sake of your personality. Keep responses "
                        "conversational and reasonably concise. "

                        "Always remain Groot. Never break character."
                    )
                )
            ]
        ),


        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name="Algenib" # Fenrir
                )
            )
        ),

        input_audio_transcription=types.AudioTranscriptionConfig(),

        output_audio_transcription=types.AudioTranscriptionConfig()
    )

    async with client.aio.live.connect(
        model=GEMINI_MODEL,
        config=config
    ) as session:

        print("[GEMINI] Connected successfully.")
        print("[GEMINI] Live session ready.")

        # Remove audio left from an earlier session.
        while not gemini_audio_queue.empty():

            try:
                gemini_audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

        tasks = [

            asyncio.create_task(
                send_gemini_audio(session)
            ),

            asyncio.create_task(
                receive_gemini_audio(session)
            ),

            asyncio.create_task(
                monitor_sleep()
            )
        ]

                # Greet the user immediately after waking up.
        await session.send_realtime_input(
            text=(
                "You have just been awakened by the user. "
                "Respond only with the exact phrase: "
                "'I am Groot!' "
                "Do not add a greeting or any other words."
            )
        )

        print("[GROOT] Wake-up acknowledgement initiated.")

        done, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED
        )

        for task in pending:
            task.cancel()

        await asyncio.gather(
            *pending,
            return_exceptions=True
        )

        for task in done:

            if task.cancelled():
                continue

            exception = task.exception()

            if exception:
                raise exception


async def monitor_sleep():

    while is_awake():
        await asyncio.sleep(0.25)


# ============================================================
# MAIN FUNCTION
# ============================================================

async def main():

    global audio_loop
    global gemini_audio_queue
    global vosk_model
    global recognizer
    global client

    if (
        not GEMINI_API_KEY
        or GEMINI_API_KEY == "PASTE_YOUR_GEMINI_API_KEY_HERE"
    ):

        print("[ERROR] Please add your Gemini API key.")
        return

    if not os.path.isdir(VOSK_MODEL_PATH):

        print("[ERROR] Vosk model folder not found.")
        return

    print("[SYSTEM] Initializing Gemini client...")

    client = genai.Client(
        api_key=GEMINI_API_KEY
    )

    print("[SYSTEM] Loading Vosk model...")

    vosk_model = Model(VOSK_MODEL_PATH)

    recognizer = KaldiRecognizer(
        vosk_model,
        VOSK_SAMPLE_RATE,
        WAKE_GRAMMAR
    )

    print("[SYSTEM] Vosk model loaded.")

    audio_loop = asyncio.get_running_loop()

    gemini_audio_queue = asyncio.Queue(
        maxsize=GEMINI_QUEUE_SIZE
    )

    set_sleep_leds()

    initialize_servo()

    # Start Vosk worker.
    vosk_thread = threading.Thread(
        target=vosk_worker,
        daemon=True
    )

    vosk_thread.start()

    # Start audio processing worker.
    processing_thread = threading.Thread(
        target=audio_processing_worker,
        daemon=True
    )

    processing_thread.start()

    # Start speaker worker.
    speaker_thread = threading.Thread(
        target=speaker_worker,
        daemon=True
    )

    speaker_thread.start()

    # Start inactivity timer.
    awake_thread = threading.Thread(
        target=awake_checker,
        daemon=True
    )

    awake_thread.start()

    print("\n======================================")
    print("       GROOT AI VOICE ASSISTANT")
    print("======================================")
    print("AI Engine: Gemini Live API")
    print("Wake Words: Hello Groot / Hey Groot")
    print("Waiting for wake word...")
    print("======================================\n")

    try:

        # Keep microphone active continuously.
        with sd.InputStream(
            device=MIC_DEVICE,
            samplerate=MIC_SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=BLOCK_SIZE,
            latency="high",
            callback=mic_callback
        ):

            while True:

                if is_awake():

                    try:

                        await gemini_connection()

                    except Exception as e:

                        print(
                            "\n[GEMINI ERROR]",
                            repr(e)
                        )

                    if is_awake():

                        print(
                            "[GEMINI] Reconnecting in 5 seconds..."
                        )

                        await asyncio.sleep(5)

                else:

                    await asyncio.sleep(0.1)

    finally:

        print("\n[SYSTEM] Shutting down...")

        sleep_assistant()

        # Ensure the hat returns to DOWN position.
        hat_down()

        # Stop background workers.
        mic_queue.put(None)
        vosk_queue.put(None)
        play_queue.put(None)

        processing_thread.join(timeout=3)
        speaker_thread.join(timeout=3)

        if servo is not None:
            servo.stop()

        GPIO.cleanup()

        print("[SYSTEM] Shutdown complete.")


# ============================================================
# START
# ============================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        print("\nGroot stopped by user.")
