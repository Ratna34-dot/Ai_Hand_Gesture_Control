import cv2
import mediapipe as mp
import pyautogui
import time
import os
import math
import numpy as np
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
import autopy
import subprocess
pyautogui.FAILSAFE = False

mpHands = mp.solutions.hands

hands = mpHands.Hands(
    max_num_hands=1,
    min_detection_confidence=0.7,
    min_tracking_confidence=0.7
)

mpDraw = mp.solutions.drawing_utils

# -----------------------------------
# Screenshot Folder
# -----------------------------------

if not os.path.exists("screenshots"):
    os.makedirs("screenshots")

# -----------------------------------
# Camera Setup
# -----------------------------------

wCam, hCam = 1280, 720

cap = cv2.VideoCapture(0)
cap.set(3, wCam)
cap.set(4, hCam)

# -----------------------------------
# Screenshot Variables
# -----------------------------------

last_capture_time = 0
gesture_start_time = 0

stable_count = 0
previous_count = -1

message_time = 0

# -----------------------------------
# Mode Variables
# -----------------------------------

mode = "None"

devices = AudioUtilities.GetSpeakers()

interface = devices.EndpointVolume

volume = interface

vol_range = volume.GetVolumeRange()

min_vol = vol_range[0]
max_vol = vol_range[1]

# -----------------------------------
# Mouse Variables
# -----------------------------------

frameR = 60
smoothening = 10

screenW, screenH = autopy.screen.size()

plocX, plocY = 0, 0
clocX, clocY = 0, 0

last_click = 0
click_delay = 0.5

# Volume indicator variables
prev_vol_per = 0
vol_dir = ""
vol_color = (255, 0, 255)

# FPS Variables
pTime = 0
cTime = 0

# Mode debounce (prevents pinch flicker from switching modes)
MODE_HOLD_FRAMES = 10      # frames the new gesture must stay stable
PINCH_GUARD = 70           # px, thumb-index closer than this = likely click
candidate_mode = "None"
candidate_count = 0

# -----------------------------------
# Presentation Mode Variables
# -----------------------------------

INVERT_X = True            # True because the frame is NOT mirrored
LEFT_ZONE, RIGHT_ZONE = 0.30, 0.70
TOP_ZONE, BOTTOM_ZONE = 0.25, 0.80
PRES_HOLD = 0.4            # seconds the hand must stay in a zone
PRES_COOLDOWN = 1.0

pres_zone = "CENTER"
pres_zone_start = 0
pres_armed = True          # hand must return to centre before next action
pres_last_action = 0
pres_message = ""
x_hist, y_hist = [], []

# -----------------------------------
# Launcher Mode Variables
# -----------------------------------

CORNER = 0.40              # outer 40% of each axis = a corner zone
LAUNCH_HOLD = 1.0
LAUNCH_COOLDOWN = 3.0

launch_zone = None
launch_zone_start = 0
launch_armed = True
launch_last_action = 0
launch_message = ""

APPS = {
    "TL": ("Chrome",     "start chrome"),
    "TR": ("Notepad",    "notepad.exe"),
    "BL": ("Calculator", "calc.exe"),
    "BR": ("Explorer",   "explorer.exe"),
}

def focus_powerpoint():
    # Prefer the running slideshow, otherwise any PowerPoint window
    wins = pyautogui.getWindowsWithTitle("Slide Show") or \
           pyautogui.getWindowsWithTitle("PowerPoint")
    if wins:
        w = wins[0]
        try:
            if w.isMinimized:
                w.restore()
            w.activate()
        except Exception:
            pass          # activate() can raise an error even when it works
        time.sleep(0.15)

WIN_W, WIN_H = 1000, 562        # window size: make smaller or bigger here

cv2.namedWindow("AI Gesture", cv2.WINDOW_NORMAL)
cv2.resizeWindow("AI Gesture", WIN_W, WIN_H)
cv2.moveWindow("AI Gesture", int(screenW - WIN_W - 20), int(screenH - WIN_H - 80))
cv2.setWindowProperty("AI Gesture", cv2.WND_PROP_TOPMOST, 1)

# -----------------------------------
# Main Loop
# -----------------------------------

while True:

    success, img = cap.read()

    if not success:
        break

    # Remove this line if you don't want mirror mode
    # img = cv2.flip(img, 1)

    # Convert BGR to RGB
    imgRGB = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    # Process Hand
    results = hands.process(imgRGB)

    lm_list = []

    # -----------------------------------
    # Detect Hand
    # -----------------------------------

    if results.multi_hand_landmarks:

        for hand_landmarks in results.multi_hand_landmarks:

            mpDraw.draw_landmarks(
                img,
                hand_landmarks,
                mpHands.HAND_CONNECTIONS
            )

            for idx, lm in enumerate(hand_landmarks.landmark):

                h, w, c = img.shape

                cx = int(lm.x * w)
                cy = int(lm.y * h)

                lm_list.append((idx, cx, cy))

        # -----------------------------------
        # Finger Counting
        # -----------------------------------

        if len(lm_list) != 0:

            fingers = []

            # Thumb Detection (Right & Left Hand)

            hand_label = results.multi_handedness[0].classification[0].label

            if hand_label == "Right":

                if lm_list[4][1] < lm_list[3][1]:
                    fingers.append(1)
                else:
                    fingers.append(0)

            else:

                if lm_list[4][1] > lm_list[3][1]:
                    fingers.append(1)
                else:
                    fingers.append(0)

            # Index Finger

            if lm_list[8][2] < lm_list[6][2]:
                fingers.append(1)
            else:
                fingers.append(0)

            # Middle Finger

            if lm_list[12][2] < lm_list[10][2]:
                fingers.append(1)
            else:
                fingers.append(0)

            # Ring Finger

            if lm_list[16][2] < lm_list[14][2]:
                fingers.append(1)
            else:
                fingers.append(0)

            # Pinky Finger

            if lm_list[20][2] < lm_list[18][2]:
                fingers.append(1)
            else:
                fingers.append(0)

            total_fingers = fingers.count(1)
            

            # -----------------------------------
            # Mode Selection
            # -----------------------------------

            if mode != "Volume":
                prev_vol_per = volume.GetMasterVolumeLevelScalar() * 100
                vol_dir = ""
                
            if total_fingers == 1:
                raw_mode = "Mouse"
            elif total_fingers == 2:
                raw_mode = "Volume"
            elif total_fingers == 3:
                raw_mode = "Screenshot"
            elif total_fingers == 4:
                raw_mode = "Presentation"
            elif total_fingers == 5:
                raw_mode = "Launcher"
            else:
                raw_mode = "None"

            # Thumb-index distance, used to detect a pinch in progress
            pinch_dist = math.hypot(
                lm_list[4][1] - lm_list[8][1],
                lm_list[4][2] - lm_list[8][2]
            )

            # Never leave Mouse for Volume while pinching
            if mode == "Mouse" and raw_mode == "Volume" and pinch_dist < PINCH_GUARD:
                raw_mode = "Mouse"

            # Switch only after the new gesture is held steadily
            if raw_mode == mode:
                candidate_mode = mode
                candidate_count = 0
            else:
                if raw_mode == candidate_mode:
                    candidate_count += 1
                else:
                    candidate_mode = raw_mode
                    candidate_count = 1

                if candidate_count >= MODE_HOLD_FRAMES:
                    mode = raw_mode
                    candidate_count = 0

            # Reset new-mode state when leaving those modes
            if mode != "Presentation":
                pres_zone = "CENTER"
                pres_armed = True
                x_hist.clear()
                y_hist.clear()

            if mode != "Launcher":
                launch_zone = None
                launch_armed = True

            if mode == "Volume":
                # Thumb Tip
                x1, y1 = lm_list[4][1], lm_list[4][2]

                # Index Finger Tip
                x2, y2 = lm_list[8][1], lm_list[8][2]

                # Center Point
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

                # Draw Circles
                cv2.circle(img, (x1, y1), 12, (255, 0, 255), cv2.FILLED)

                cv2.circle(img, (x2, y2), 12, (255, 0, 255), cv2.FILLED)

                # Draw Line
                cv2.line(img, (x1, y1), (x2, y2), (255, 0, 255), 3)

                # Draw Center Point
                cv2.circle(img, (cx, cy), 10, (0, 255, 0), cv2.FILLED)

                # Distance Between Fingers
                length = math.hypot(x2 - x1, y2 - y1)

                # Prevent Shaky Small Movements
                if length < 30:
                    length = 30

                # -----------------------------
                # Smooth Volume Mapping
                # -----------------------------

                vol = np.interp(
                    length,
                    [30, 200],
                    [min_vol, max_vol]
                )

                # Volume Bar
                vol_bar = np.interp(
                    length,
                    [30, 200],
                    [400, 150]
                )

                # -----------------------------
                # Smooth Volume Change
                # -----------------------------

                current_vol = volume.GetMasterVolumeLevel()

                smooth_vol = current_vol + (vol - current_vol) * 0.2

                volume.SetMasterVolumeLevel(smooth_vol, None)

                # ---- Volume flow indicator ----
                vol_per = volume.GetMasterVolumeLevelScalar() * 100
                bar_y = int(np.interp(vol_per, [0, 100], [400, 150]))

                diff = vol_per - prev_vol_per
                if diff > 0.3:
                    vol_dir = "UP"
                    vol_color = (0, 255, 0)
                elif diff < -0.3:
                    vol_dir = "DOWN"
                    vol_color = (0, 0, 255)
                prev_vol_per = vol_per

                bx = wCam - 120

                # Bar outline and fill
                cv2.rectangle(img, (bx, 150), (bx + 40, 400), (255, 255, 255), 2)
                cv2.rectangle(img, (bx, bar_y), (bx + 40, 400), vol_color, cv2.FILLED)

                # Percentage
                cv2.putText(img, f"{int(vol_per)} %", (bx - 15, 435),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

                # Direction arrow and label
                if vol_dir == "UP":
                    cv2.arrowedLine(img, (bx + 80, 300), (bx + 80, 200), vol_color, 5, tipLength=0.4)
                    cv2.putText(img, "Volume UP", (bx - 40, 130),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, vol_color, 2)
                elif vol_dir == "DOWN":
                    cv2.arrowedLine(img, (bx + 80, 200), (bx + 80, 300), vol_color, 5, tipLength=0.4)
                    cv2.putText(img, "Volume DOWN", (bx - 60, 130),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, vol_color, 2)

            # -----------------------------------
            # Mouse Mode
            # -----------------------------------

            if mode == "Mouse":

                x1, y1 = lm_list[8][1], lm_list[8][2]
                x2, y2 = lm_list[4][1], lm_list[4][2]

                cv2.circle(img, (x1, y1), 12, (255, 0, 255), cv2.FILLED)
                cv2.circle(img, (x2, y2), 12, (0, 255, 0), cv2.FILLED)

                distance = math.hypot(x2 - x1, y2 - y1)

                cv2.line(img, (x1, y1), (x2, y2), (255, 255, 0), 3)

                x3 = np.interp(
                    x1,
                    (frameR, wCam - frameR),
                    (0, screenW)
                )

                y3 = np.interp(
                    y1,
                    (frameR, hCam - frameR),
                    (0, screenH)
                )

                clocX = plocX + (x3 - plocX) / smoothening
                clocY = plocY + (y3 - plocY) / smoothening

                autopy.mouse.move(clocX, clocY)

                current_time = time.time()

                if distance < 35:

                    if current_time - last_click > click_delay:

                        autopy.mouse.click()

                        last_click = current_time

                        cv2.circle(
                            img,
                            ((x1 + x2) // 2, (y1 + y2) // 2),
                            15,
                            (0, 255, 0),
                            cv2.FILLED
                        )

                plocX, plocY = clocX, clocY

                cv2.rectangle(
                    img,
                    (frameR, frameR),
                    (wCam - frameR, hCam - frameR),
                    (255, 0, 255),
                    2
                )
                
            # -----------------------------------
            # Presentation Mode
            # -----------------------------------

            if mode == "Presentation":

                now = time.time()
                fh, fw = img.shape[:2]

                # Palm centre (landmark 9), normalised 0..1
                px = lm_list[9][1] / fw
                py = lm_list[9][2] / fh

                if INVERT_X:
                    px = 1 - px

                # Smooth over last 5 frames
                x_hist.append(px)
                y_hist.append(py)

                if len(x_hist) > 5:
                    x_hist.pop(0)
                    y_hist.pop(0)

                sx = sum(x_hist) / len(x_hist)
                sy = sum(y_hist) / len(y_hist)

                if sx > RIGHT_ZONE:
                    zone = "RIGHT"
                elif sx < LEFT_ZONE:
                    zone = "LEFT"
                elif sy < TOP_ZONE:
                    zone = "TOP"
                elif sy > BOTTOM_ZONE:
                    zone = "BOTTOM"
                else:
                    zone = "CENTER"

                if zone == "CENTER":
                    pres_armed = True
                    pres_zone = "CENTER"

                elif zone != pres_zone:
                    pres_zone = zone
                    pres_zone_start = now

                elif (pres_armed and stable_count > 8 and
                      now - pres_zone_start > PRES_HOLD and
                      now - pres_last_action > PRES_COOLDOWN):
                    focus_powerpoint()


                    if zone == "RIGHT":
                        pyautogui.press('right')
                        print("Presentation action:", pres_message)
                        pres_message = "Next Slide"
                    elif zone == "LEFT":
                        pyautogui.press('left')
                        print("Presentation action:", pres_message)
                        pres_message = "Previous Slide"
                    elif zone == "TOP":
                        pyautogui.press('f5')
                        print("Presentation action:", pres_message)
                        pres_message = "Slideshow Started"
                    elif zone == "BOTTOM":
                        pyautogui.press('esc')
                        print("Presentation action:", pres_message)
                        pres_message = "Slideshow Ended"

                    pres_last_action = now
                    pres_armed = False

                # ----- On-screen guides -----
                cv2.line(img, (int(LEFT_ZONE * fw), 0), (int(LEFT_ZONE * fw), fh), (255, 255, 0), 1)
                cv2.line(img, (int(RIGHT_ZONE * fw), 0), (int(RIGHT_ZONE * fw), fh), (255, 255, 0), 1)
                cv2.line(img, (0, int(TOP_ZONE * fh)), (fw, int(TOP_ZONE * fh)), (255, 255, 0), 1)
                cv2.line(img, (0, int(BOTTOM_ZONE * fh)), (fw, int(BOTTOM_ZONE * fh)), (255, 255, 0), 1)

                next_x = 10 if INVERT_X else fw - 120
                prev_x = fw - 120 if INVERT_X else 10

                cv2.putText(img, "NEXT", (next_x, fh // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                cv2.putText(img, "PREV", (prev_x, fh // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)

                cv2.circle(img, (lm_list[9][1], lm_list[9][2]), 12, (0, 255, 0), cv2.FILLED)

                cv2.putText(img, f"Zone: {zone}", (20, 270),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

                if now - pres_last_action < 1.5:
                    cv2.putText(img, pres_message, (20, 310),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 200, 255), 3)

            # -----------------------------------
            # Launcher Mode
            # -----------------------------------

            if mode == "Launcher":

                now = time.time()
                fh, fw = img.shape[:2]

                # Raw image coordinates, so the hand appears in the labelled corner
                px = lm_list[9][1] / fw
                py = lm_list[9][2] / fh

                if px < CORNER and py < CORNER:
                    zone = "TL"
                elif px > 1 - CORNER and py < CORNER:
                    zone = "TR"
                elif px < CORNER and py > 1 - CORNER:
                    zone = "BL"
                elif px > 1 - CORNER and py > 1 - CORNER:
                    zone = "BR"
                else:
                    zone = None          # centre/cross = safe zone, nothing happens

                if zone is None:
                    launch_zone = None
                    launch_armed = True

                elif zone != launch_zone:
                    launch_zone = zone
                    launch_zone_start = now

                elif (launch_armed and stable_count > 8 and
                      now - launch_zone_start > LAUNCH_HOLD and
                      now - launch_last_action > LAUNCH_COOLDOWN):

                    app_name, app_cmd = APPS[zone]
                    subprocess.Popen(app_cmd, shell=True)

                    launch_message = f"Opening {app_name}"
                    launch_last_action = now
                    launch_armed = False   # leave the corner to launch again

                # ----- On-screen corner boxes -----
                zx1, zx2 = int(CORNER * fw), int((1 - CORNER) * fw)
                zy1, zy2 = int(CORNER * fh), int((1 - CORNER) * fh)

                boxes = {
                    "TL": (0, 0, zx1, zy1),
                    "TR": (zx2, 0, fw, zy1),
                    "BL": (0, zy2, zx1, fh),
                    "BR": (zx2, zy2, fw, fh),
                }

                for key, (bx1, by1, bx2, by2) in boxes.items():
                    color = (0, 255, 0) if key == zone else (255, 255, 0)
                    cv2.rectangle(img, (bx1, by1), (bx2, by2), color, 2)
                    cv2.putText(img, APPS[key][0], (bx1 + 10, by2 - 15),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

                cv2.circle(img, (lm_list[9][1], lm_list[9][2]), 12, (0, 255, 0), cv2.FILLED)

                if zone is not None and launch_armed:
                    remaining = max(0, LAUNCH_HOLD - (now - launch_zone_start))
                    cv2.putText(img, f"{APPS[zone][0]} in {remaining:.1f}s", (20, 330),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

                if now - launch_last_action < 2:
                    cv2.putText(img, launch_message, (20, 370),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 200, 255), 3)

            # -----------------------------------
            # Stable Finger Detection
            # -----------------------------------

            if total_fingers == previous_count:
                stable_count += 1
            else:
                stable_count = 0

            previous_count = total_fingers

            # -----------------------------------
            # Screenshot Gesture
            # -----------------------------------

            current_time = time.time()

            if total_fingers == 3 and stable_count > 12:

                if gesture_start_time == 0:
                    gesture_start_time = current_time

                if (current_time - gesture_start_time) > 0.6 and \
                    (current_time - last_capture_time) > 1.5:

                    screenshot = pyautogui.screenshot()

                    filename = time.strftime(
                        "screenshots/Screenshot_%Y-%m-%d_%H-%M-%S.png"
                    )

                    screenshot.save(filename)

                    last_capture_time = current_time

                    print(f"Screenshot Saved: {filename}")

                    message_time = current_time
            else:
                gesture_start_time = 0

            # -----------------------------------
            # Project Title
            # -----------------------------------

            cv2.putText(
                img,
                "AI Gesture Control System",
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (255, 255, 255),
                2
            )

            cv2.line(
                img,
                (20, 45),
                (370, 45),
                (255, 255, 255),
                2
            )

            # -----------------------------------
            # Display Finger Count
            # -----------------------------------

            cv2.putText(
                img,
                f"Fingers: {total_fingers}",
                (20, 120),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                3
            )

            cv2.putText(
                img,
                f"Mode : {mode}",
                (20,85),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255,255,0),
                2
            )

            # -----------------------------------
            # Status Display
            # -----------------------------------

            status = ""

            if mode == "Mouse":
                status = "Mouse Ready"

            elif mode == "Volume":
                status = "Volume Control"

            elif mode == "Screenshot":
                status = "Screenshot Ready"

            elif mode == "Presentation":
                status = "Presentation Control"

            elif mode == "Launcher":
                status = "App Launcher"

            else:
                status = "Waiting for Gesture"

            cv2.putText(
                img,
                f"Status : {status}",
                (20,155),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (255,0,255),
                2
            )
            # -----------------------------------
            # Screenshot Message
            # -----------------------------------

            if current_time - message_time < 1:
                cv2.putText(
                    img,
                    "Screenshot Captured!",
                    (20, 230),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (0, 0, 255),
                    3
                )
            # -----------------------------------
            # FPS Counter
            # -----------------------------------

            cTime = time.time()
            fps = 1 / (cTime - pTime) if (cTime - pTime) != 0 else 0
            pTime = cTime

            cv2.putText(
                img,
                f"FPS : {int(fps)}",
                (20,190),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0,255,255),
                2
            )  
    else:
        mode = "None"
        candidate_count = 0
        pres_zone = "CENTER"
        pres_armed = True
        x_hist.clear()
        y_hist.clear()
        launch_zone = None
        launch_armed = True  

    # -----------------------------------
    # Show Window
    # -----------------------------------

    cv2.imshow("AI Gesture", img)

    # Press Q to Exit

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break


# -----------------------------------
# Cleanup
# -----------------------------------

cap.release()
cv2.destroyAllWindows()