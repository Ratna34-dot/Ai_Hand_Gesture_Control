# AI Hand Gesture Control System

Control your computer with hand gestures using a webcam. Built with Python, OpenCV and MediaPipe.

## Gestures

| Fingers | Mode | What it does |
|---|---|---|
| 0 | Idle | Nothing |
| 1 | Mouse | Index finger moves the cursor, thumb-index pinch clicks |
| 2 | Volume | Thumb-index distance sets the system volume, with a live volume bar |
| 3 | Screenshot | Hold the gesture steady to capture a screenshot |
| 4 | Presentation | Hand left/right = previous/next slide, top = start (F5), bottom = end (Esc) |
| 5 | Launcher | Hold your palm in a corner to open Chrome, Notepad, Calculator or Explorer |

## Tech stack

Python, OpenCV, MediaPipe, PyAutoGUI, Autopy, Pycaw, NumPy

## Setup

1. Install Python 3.x. This project is Windows-only, because Pycaw controls Windows audio. It was tested on Windows with Python 3.13.
2. Install the libraries: `pip install -r requirements.txt`
3. Run: `python hand_gestures.py`
4. Press `Q` in the camera window to quit.

## How it works

MediaPipe tracks 21 hand landmarks, and the number of raised fingers selects the mode. Each mode uses cooldowns and stability checks to avoid accidental triggers, and mode changes are debounced so a pinch click doesn't switch modes.

## Author

Ratna · [GitHub](https://github.com/Ratna34-dot)