import ctypes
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

VK_F8 = 0x77
VK_F9 = 0x78
VK_ESCAPE = 0x1B

user32 = ctypes.windll.user32


def key_pressed_edge(vk_code, prev_state):
    """눌린 순간(엣지)만 1회 True로 반환"""
    curr = bool(user32.GetAsyncKeyState(vk_code) & 0x8000)
    triggered = curr and not prev_state
    return triggered, curr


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
    "explore": "capture_4cc68d80.png",     # 1. 탐색
    "solo": "capture_d8427df4.png",        # 2. 혼자도전
    "skill": "capture_7bfabb22.png",       # 3. 기술
    "creation": "capture_95c33ef8.png",    # 4. 천지창조
    "cont": "capture_e583a9fe.png",        # 5. 계속
    "bar_green": "capture_2e4f7cc2.png",   # 6. 초록긴바
    "bar_blue": "capture_6eb8e9af.png",    # 7. 파란긴바
    "btn_1": "capture_f880601c.png",       # 8. 1번버튼 회색
    "btn_2": "capture_f8a38b32.png",       # 9. 2번버튼 회색
    "fight": "capture_85c70d80.png",       # 10. 맞서 싸운다 (1키패드)
    "btn_3": "capture_66adae26.png",       # 11. 3번버튼 회색
    "redeploy": "capture_f132e191.png",    # 12. 복귀 후 같은 지역 재출동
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

    running = False
    last_action = 0.0
    prev_f8 = False
    prev_f9 = False
    prev_esc = False

    print("대기 중: [F8] 시작 / [F9] 일시정지 / [ESC] 종료 (비상: 마우스 좌상단)")

    while True:
        trig_f8, prev_f8 = key_pressed_edge(VK_F8, prev_f8)
        trig_f9, prev_f9 = key_pressed_edge(VK_F9, prev_f9)
        trig_esc, prev_esc = key_pressed_edge(VK_ESCAPE, prev_esc)

        if trig_esc:
            print("[종료] ESC 입력됨")
            break
        if trig_f8 and not running:
            running = True
            last_action = 0.0
            print("[실행] F8 입력됨 - 무한 루프 시작")
        if trig_f9 and running:
            running = False
            print("[정지] F9 입력됨 - 대기 상태로 전환")

        if not running:
            time.sleep(0.05)
            continue

        now = time.perf_counter()
        if now - last_action < cooldown:
            time.sleep(0.001)
            continue

        screen = grab_screen_gray()

        # 1순위: 혼자도전 클릭
        m = find_match(screen, tpls["solo"], threshold)
        if m:
            pyautogui.click(m[0], m[1])
            last_action = time.perf_counter()
            continue

        # 2순위: 탐색 / 재출동 / 기술 / 맞서 싸운다 / 계속 -> '1' 키
        acted = False
        for key in ("explore", "redeploy", "skill", "fight", "cont"):
            m = find_match(screen, tpls[key], threshold)
            if m:
                pyautogui.press("1")
                last_action = time.perf_counter()
                acted = True
                break
        if acted:
            continue

        # 3순위: 초록긴바 / 파란긴바 감지 시 회색 1 -> 2 -> 3 순서로 클릭
        green_bar = find_match(screen, tpls["bar_green"], threshold)
        blue_bar = find_match(screen, tpls["bar_blue"], threshold)
        if green_bar or blue_bar:
            clicked_btn = False
            for key in ("btn_1", "btn_2", "btn_3"):
                m = find_match(screen, tpls[key], threshold)
                if m:
                    pyautogui.click(m[0], m[1])
                    last_action = time.perf_counter()
                    clicked_btn = True
                    break
            if clicked_btn:
                continue

        # 4순위: 천지창조 카드 클릭 (회색 1·2·3보다 우선)
        m = find_match(screen, tpls["creation"], threshold)
        if m:
            pyautogui.click(m[0], m[1])
            last_action = time.perf_counter()
            continue

        # 5순위: 회색 1 -> 2 -> 3 순서 폴백 클릭
        clicked_fallback = False
        for key in ("btn_1", "btn_2", "btn_3"):
            m = find_match(screen, tpls[key], threshold)
            if m:
                pyautogui.click(m[0], m[1])
                last_action = time.perf_counter()
                clicked_fallback = True
                break
        if clicked_fallback:
            continue

        time.sleep(scan_delay)


if __name__ == "__main__":
    main()
