# Groot AI Assistant – Christmas Desk Companion Robot 🎄

An AI-powered Groot desk companion robot built using the **D-Robotics RDK X5**. It listens for a wake word, interacts with users through Google's Gemini Live API, responds with voice, and moves its head to show when it is awake or sleeping.

The project combines AI, voice interaction, robotics, electronics, and 3D printing to create an interactive desktop companion.

## 🎥 Project Video

**YouTube Build Video:** Coming soon!

## ✨ Features

- **Wake Word Detection:** Uses Vosk for offline wake word detection.
- **AI Voice Assistant:** Uses Google's Gemini Live API for real-time voice conversations.
- **Voice Responses:** Speaks responses through the connected audio output.
- **Two Operating States:**
  - **Sleep Mode:** Waits for the wake word.
  - **Awake Mode:** Listens and responds to the user.
- **Animated LED Indicators:** Red and green LEDs indicate the robot's current state.
- **Moving Head:** A servo motor moves Groot's head when the assistant wakes up or goes to sleep.
- **Automatic Startup:** Starts the assistant automatically when the RDK X5 boots.

## 🧠 How It Works

The RDK X5 acts as the main computing and AI platform. Vosk continuously listens for the wake word locally. Once the wake word is detected, the robot activates the Gemini Live API for voice interaction.

The servo and LEDs provide physical feedback based on the assistant's state.

### System Architecture

```text
                 USB Microphone
                       |
                       v
                Vosk Wake Word
                  Detection
                       |
                Wake Word Found
                       |
                       v
                Gemini Live API
                       |
                       v
                 AI Voice Response
                       |
                       v
                 Audio Speaker

                 RDK X5
                    |
          +---------+---------+
          |                   |
          v                   v
       Green LED           Servo Motor
       Red LED             (Head Movement)
```

## 🧰 Hardware Requirements

| Component | Purpose |
|---|---|
| D-Robotics RDK X5 | Main computing and AI platform |
| RDK X5 40-pin GPIO interface | LED and servo connections |
| USB Microphone | Voice input |
| Speaker / Audio Output | AI voice responses |
| MG90S Servo Motor | Groot head movement |
| Red LED | Sleep mode indicator |
| Green LED | Awake mode indicator |
| LED Resistors | Current limiting for LEDs |
| Jumper Wires | Electrical connections |
| 3D-Printed Groot Parts | Robot body and enclosure |
| Power Supply | Power for the RDK X5 and peripherals |

**Additional requirements:**
- A working internet connection for Gemini Live API.
- A Google Gemini API key.
- A microSD card or storage device for the RDK X5 operating system and project files.

## 🔌 Wiring and Connections

The following connections are used in this build.

### RDK X5 GPIO Connections

| Component | RDK X5 Physical Pin | GPIO / Function |
|---|---:|---|
| Red LED | 29 | BCM GPIO 5 |
| Green LED | 31 | BCM GPIO 6 |
| MG90S Servo Signal | 32 | PWM6 |
| Servo VCC | 5V | 5V Power |
| Servo GND | GND | Common Ground |

### LED Connections

- Connect the red LED to physical pin 29 through a suitable current-limiting resistor.
- Connect the green LED to physical pin 31 through a suitable current-limiting resistor.
- Connect the LED cathodes to GND.

### Servo Connections

| Servo Wire | Connection |
|---|---|
| Signal (Orange/Yellow) | Physical pin 32 |
| VCC (Red) | 5V |
| GND (Brown/Black) | GND |

**Important:** Ensure that the servo and RDK X5 share a common ground. If the servo causes power instability or excessive current draw, use a separate regulated 5V supply for the servo, with its ground connected to the RDK X5 ground.

## 🖨️ 3D Models

The repository includes the 3D files used to build the Groot robot.

- **STL:** Ready for 3D printing.
- **STEP:** Editable CAD geometry for modifications.

You can find the files inside the `3d-models` directory.

## 🚀 Getting Started

### 1. Set Up the RDK X5

First, set up your RDK X5 Developer Board with Ubuntu 22.04.

If you are new to the RDK X5 platform, these videos provide an introduction to the board and its software environment:

- [RDK X5 Introduction and Demonstration](https://youtu.be/mKs4PMVIh3Y)
- [Getting Started with RDK Studio](https://youtu.be/BDjmQBQjuLo)

### 2. Install RDK Studio

RDK Studio is the desktop development environment for working with D-Robotics boards. It provides tools such as terminal access, remote desktop, file management, and IDE integration.

Follow the RDK Studio video above for an introduction to its setup and features.

### 3. Update the System and Install Dependencies

Open a terminal on the RDK X5 and run:

```bash
sudo apt update
sudo apt upgrade -y
```

Install the required system packages:

```bash
sudo apt install -y \
    python3 \
    python3-pip \
    python3-venv \
    python3-dev \
    git \
    portaudio19-dev \
    libportaudio2 \
    alsa-utils \
    unzip \
    wget
```

### 4. Clone the Repository

Create the project directory and clone the repository:

```bash
sudo mkdir -p /root/my_projects
cd /root/my_projects

sudo git clone https://github.com/proknowdiy/groot_ai_assistant.git 

cd /root/my_projects/groot_ai_assistant
```

### 5. Install Python Dependencies

Install the required Python packages:

```bash
pip3 install -r requirements.txt
```

The project uses `Hobot.GPIO`, which is provided by the RDK X5 software environment. It is not included in `requirements.txt`.

### 6. Download the Vosk Speech Recognition Model

Vosk is used for offline wake word detection.

Download the small English model:

```bash
wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
```

Extract it:

```bash
unzip vosk-model-small-en-us-0.15.zip
```

Remove the downloaded archive after extraction:

```bash
rm vosk-model-small-en-us-0.15.zip
```

The project directory should now contain:

```text
groot_ai_assistant/
├── groot_ai_assistant.py
└── vosk-model-small-en-us-0.15/
```

### 7. Configure the Gemini API Key

The project uses Google's Gemini Live API for AI-powered voice conversations.

1. Visit [Google AI Studio](https://aistudio.google.com/apikey).
2. Sign in with your Google account.
3. Generate your Gemini API key.
4. Open the Python script:

```bash
nano groot_ai_assistant.py
```

5. Find the following line:

```python
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```

6. Replace the placeholder with your own API key:

```python
GEMINI_API_KEY = "paste_your_api_key_here"
```

7. Save the file.

**Important:** Never upload your actual API key to a public GitHub repository. Keep the placeholder in the published version of the script and enter your own key locally.

### 8. Configure Audio Devices

The project uses a USB microphone for audio input and the RDK X5 audio output for voice responses.

To check available audio devices:

```bash
python3 -c "import sounddevice as sd; print(sd.query_devices())"
```

In the original setup, the audio configuration was:

| Device | Device Index | Sample Rate |
|---|---:|---:|
| USB PnP Microphone | 0 | 44,100 Hz |
| ES8326 Audio Output | 1 | 48,000 Hz |

The application handles audio sample-rate conversion for Vosk and Gemini.

**Note:** Audio device indices can vary depending on the connected hardware and operating system configuration. Check your device list and update the corresponding settings in `groot_ai_assistant.py` if necessary.

### 9. Run the Project

After completing the setup, start the assistant:

If you are not in the Project Folder, Run:

```bash
sudo python3 groot_ai_assistant.py
```

Say one of the supported wake phrases:

- Hello Groot
- Hey Groot
- Hi Groot

Groot will wake up, move its head, and start interacting with you.

## ⚙️ Automatic Startup on Boot

You can configure Groot to start automatically whenever the RDK X5 boots.

The repository includes a `groot-ai.service` systemd service file for this purpose.

### 1. Install the Service

From the project directory, run:

```bash
sudo cp groot-ai.service /etc/systemd/system/groot-ai.service
```

Reload systemd:

```bash
sudo systemctl daemon-reload
```

### 2. Enable Automatic Startup

Run:

```bash
sudo systemctl enable groot-ai.service
```

This configures the assistant to start automatically on future boots.

### 3. Start the Service

Start Groot immediately:

```bash
sudo systemctl start groot-ai.service
```

You can now reboot the RDK X5 and Groot should start automatically.

### 4. Service Management Commands

Use these commands to control the assistant:

| Operation | Command |
|---|---|
| Start Groot | `sudo systemctl start groot-ai` |
| Stop Groot | `sudo systemctl stop groot-ai` |
| Restart Groot | `sudo systemctl restart groot-ai` |
| Check service status | `sudo systemctl status groot-ai` |
| Check if running | `systemctl is-active groot-ai` |
| Check boot startup | `systemctl is-enabled groot-ai` |
| Enable automatic startup | `sudo systemctl enable groot-ai` |
| Disable automatic startup | `sudo systemctl disable groot-ai` |

### 5. View Logs

To monitor the assistant in real time:

```bash
sudo journalctl -u groot-ai -f
```

To view the last 250 log lines:

```bash
sudo journalctl -u groot-ai -n 250 --no-pager
```

To view logs from the current boot:

```bash
sudo journalctl -u groot-ai -b --no-pager
```

**Understanding Service Status:**

- `active`: Groot is currently running.
- `inactive`: Groot is currently stopped.
- `failed`: The service encountered an error.
- `enabled`: Groot is configured to start automatically during boot.
- `disabled`: Automatic startup is disabled.

**Note:** Stopping the service does not disable automatic startup. Similarly, pressing `Ctrl+C` while viewing live logs only exits the log viewer; it does not stop the Groot service.

## 📁 Repository Structure

```text
groot_ai_assistant/
│
├── README.md
├── groot_ai_assistant.py
├── requirements.txt
├── groot-ai.service
│
├── 3d-models/
│   ├── STL/
│   └── STEP/
│
└── images/
    ├── groot-front.jpg
    ├── groot-side.jpg
    ├── groot-back.jpg
    └── wiring.jpg
```

The Vosk model directory is downloaded separately during setup and is not included in the repository.

## 🛠️ Technologies Used

- **D-Robotics RDK X5:** Main computing platform.
- **Python:** Application development.
- **Vosk:** Offline wake word detection.
- **Google Gemini Live API:** Real-time AI voice interaction.
- **SoundDevice:** Audio input and output.
- **NumPy and SciPy:** Audio processing and sample-rate conversion.
- **Hobot.GPIO:** GPIO and PWM control.
- **Systemd:** Automatic startup and service management.
- **3D Printing:** Custom robot body and components.

## 🙌 Acknowledgements

This project was created as part of the D-Robotics community's Christmas Robots Build initiative.

Check out some of my other RDK projects:

- [Candy Hunter Pumpkin](https://github.com/proknowdiy/candy-hunter-pumpkin)
- [RDK X5 Autonomous Vehicle](https://github.com/proknowdiy/RDK-X5-Autonomous-Vehicle/tree/main)

## 📜 License

Add your preferred open-source license to this repository before publishing. Make sure the license you choose is compatible with any third-party models, libraries, and assets included in the project.

---

**Built with ❤️ by Pro Know**
