import json
import os
import sys
import time
import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0
pyautogui.MINIMUM_DURATION = 0
pyautogui.MINIMUM_SLEEP = 0


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = base_dir()
CONFIG_PATH = os.path.join(APP_DIR, "macro_config.json")


def load_config():
    cfg = {"threshold": 0.80, "cooldown": 0.05, "scan_delay": 0.005}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def resolve_asset(filename):
    sub = os.path.join(APP_DIR, "macro_assets", filename)
    if os.path.exists(sub):
        return sub
    return os.path.join(APP_DIR, filename)


IMG = {
    "solo": "1000015179.png",
    "redeploy": "1000015206.png",
    "cont_1": "1000015175.png",
    "cont_2": "1000015190.png",
    "skill_btn": "1000015185.png",
    "explore": "1000015207.png",
    "skill_card": "1000015204.png",
    "bar_mint": "1000015180.png",
    "bar_blue": "1000015188.png",
    "badge_1": "1000015208.png",
    "badge_2": "1000015209.png",
}


def load_templates():
    tpls = {}
    for key, filename in IMG.items():
        path = resolve_asset(filename)
        if not os.path.exists(path):
            print(f"[경고] 파일 없음: {filename}")
            tpls[key] = None
            continue
        tpls[key] = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    return tpls


def grab_screen_gray():
    rgb = np.array(pyautogui.screenshot())
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def find_match(screen_gray, tpl_gray, threshold):
    if tpl_gray is None:
        return None
    sh, sw = screen_gray.shape[:2]
    th, tw = tpl_gray.shape[:2]
    if sh < th or sw < tw:
        return None
    res = cv2.matchTemplate(screen_gray, tpl_gray, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    if score >= threshold:
        return (x + tw // 2, y + th // 2, float(score))
    return None


def main():
    cfg = load_config()
    threshold = float(cfg.get("threshold", 0.80))
    cooldown = float(cfg.get("cooldown", 0.05))
    scan_delay = float(cfg.get("scan_delay", 0.005))
    tpls = load_templates()

    print("3초 후 시작합니다. (중단: 마우스 좌상단 이동 또는 Ctrl+C)")
    time.sleep(3)

    last_action = 0.0
    while True:
        now = time.perf_counter()
        if now - last_action < cooldown:
            time.sleep(0.001)
            continue

        screen = grab_screen_gray()

        # 1순위: 혼자 도전 최우선 클릭
        m = find_match(screen, tpls["solo"], threshold)
        if m:
            pyautogui.click(m[0], m[1])
            last_action = time.perf_counter()
            continue

        # 2순위: 재출동 / 계속 / 기술 / 탐색 -> '1' 키
        acted = False
        for key in ("redeploy", "cont_1", "cont_2", "skill_btn", "explore"):
            m = find_match(screen, tpls[key], threshold)
            if m:
                pyautogui.press("1")
                last_action = time.perf_counter()
                acted = True
                break
        if acted:
            continue

        # 3순위: 선택지 분기
        mint_bar = find_match(screen, tpls["bar_mint"], threshold)
        if mint_bar:
            pyautogui.press("1")
            last_action = time.perf_counter()
            continue

        blue_bar = find_match(screen, tpls["bar_blue"], threshold)
        b2 = find_match(screen, tpls["badge_2"], threshold)
        if blue_bar and b2:
            pyautogui.click(b2[0], b2[1])
            last_action = time.perf_counter()
            continue

        b1 = find_match(screen, tpls["badge_1"], threshold)
        if b1 and not b2:
            pyautogui.press("1")
            last_action = time.perf_counter()
            continue

        # 4순위: 천지창조 부적 카드 클릭
        m = find_match(screen, tpls["skill_card"], threshold)
        if m:
            pyautogui.click(m[0], m[1])
            last_action = time.perf_counter()
            continue

        time.sleep(scan_delay)


if __name__ == "__main__":
    main()
