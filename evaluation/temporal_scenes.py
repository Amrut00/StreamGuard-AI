"""Synthetic 720p contact panels. Class 1 is public ink, 2+ identify private events."""

import cv2
import numpy as np

FPS = 30
LENGTH = 66
FLASH = (1, 3, 6, 15, 30)
SCENES = ("static", "slow", "fast", "editing", "vertical", "horizontal",
          "rotation", "occlusion", "cut", "multiple", "hud",
          *(f"flash{n}" for n in FLASH))
COUNT = LENGTH * len(SCENES)
MAIL = "demo@example.org"
PHONE = "+1 202 555 0147"


def scene(index, trial):
    section, slot = divmod(index, LENGTH)
    name = SCENES[section]
    t = slot - 8 - trial
    dark = bool(section % 2) ^ (name == "cut" and t >= 24)
    labels = np.zeros((720, 1280), np.uint8)

    def text(value, x, y, kind=1, angle=0):
        ink = np.zeros((70, 900), np.uint8)
        cv2.putText(ink, value, (4, 46), 0, 1, 255, 2, cv2.LINE_AA)
        if angle:
            matrix = cv2.getRotationMatrix2D((150, 35), angle, 1)
            matrix[:, 2] += (x, y)
            labels[cv2.warpAffine(ink, matrix, (1280, 720)) > 0] = kind
        else:
            patch = labels[y:y + 70, x:x + 900]
            patch[ink[:, :patch.shape[1]] > 0] = kind

    text("Game statistics" if name == "hud" else "Team dashboard", 75, 50)
    text("Settings       Help       Sign out", 75, 610)
    if name == "hud":
        text(f"Score: {90210 + slot}    XP: 12000    Level: 15", 100, 220)
        text("FPS: 60    Ping: 32 ms    12:45:10    Coins: 250", 100, 330)
    elif name in ("slow", "fast", "editing"):
        text("Email:", 130, 300)
        if 0 <= t < 48:
            if name == "editing":
                length = min(len(MAIL), 3 + abs(t - 20))
                value = (MAIL if t <= 20 else "dev@example.org")[:length]
            else:
                value = MAIL[:1 + t // (3 if name == "slow" else 1)]
            text(value, 270, 300, 2)
    elif 0 <= t < (int(name[5:]) if name.startswith("flash") else 48):
        if name == "multiple":
            text(MAIL, 260, 180, 2)
            text(PHONE, 440, 320, 3)
            text("user@example.org", 570, 460, 4)
        elif name == "cut" and t >= 24:
            text(PHONE, 740, 450, 3)
        else:
            x = 80 + 15 * t if name == "horizontal" else 360
            y = 495 - 7 * t if name == "vertical" else 300
            angle = 0
            if name == "rotation":
                x, angle = 180 + 10 * t, t - 24
            text(MAIL, x, y, 2, angle)
            if name == "occlusion" and 14 <= t < 31:
                labels[285:390, 430:565] = 0

    image = np.full((720, 1280, 4), 32 if dark else 245, np.uint8)
    image[:, :, 3] = 255
    image[labels != 0] = (240, 240, 240, 255) if dark else (18, 18, 18, 255)
    if name == "occlusion" and 14 <= t < 31:
        image[285:390, 430:565] = (98, 120, 160, 255)
    return image, labels
