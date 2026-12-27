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


def log(msg):
    print(msg, flush=True)


def key_pressed_edge(vk_code, prev_state):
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
    cfg = {
        "threshold": 0.82,
        "fishing_threshold": 0.08,
        "fishing_cooldown": 0.08,
        "cooldown": 0.25,
        "scan_delay": 0.01,
        "log_interval": 1.0,
        "verbose_scores": True,
        "choice_keys": ["1", "2", "3"],
        "verify_delay": 0.25,
        "diff_threshold": 0.015,
        "retry_wait": 0.5,
    }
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
    "explore": "capture_4cc68d80.png",
    "solo": "capture_d8427df4.png",
    "skill": "capture_7bfabb22.png",
    "creation": "capture_95c33ef8.png",
    "cont": "capture_e583a9fe.png",
    "bar_green": "capture_2e4f7cc2.png",
    "bar_blue": "capture_6eb8e9af.png",
    "btn_1": "capture_f880601c.png",
    "btn_2": "capture_f8a38b32.png",
    "fight": "capture_85c70d80.png",
    "btn_3": "capture_66adae26.png",
    "redeploy": "capture_f132e191.png",
    "fishing_start": "1798396549271.jpg",
    "fishing_wait": "1798396548150.jpg",
}

FISHING_KEYS = ("fishing_start", "fishing_wait")
BTN_KEY_MAP = (
    ("btn_1", "1"),
    ("btn_2", "2"),
    ("btn_3", "3"),
)


def load_templates():
    tpls = {}
    loaded_count = 0
    for key, filename in IMG.items():
        path = resolve_asset(filename)
        if not os.path.exists(path):
            log(f"[경고] 파일 없음: {key} -> {filename}")
            tpls[key] = None
            continue
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            log(f"[경고] 이미지 읽기 실패: {key} -> {filename}")
            tpls[key] = None
            continue
        tpls[key] = img
        loaded_count += 1
    log(f"[초기화] 템플릿 {loaded_count}/{len(IMG)}개 로드 완료 (경로: {APP_DIR})")
    return tpls


def grab_screen_gray():
    rgb = np.array(pyautogui.screenshot())
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def match_template_score(screen_gray, tpl_gray):
    if tpl_gray is None:
        return None
    sh, sw = screen_gray.shape[:2]
    th, tw = tpl_gray.shape[:2]
    if sh < th or sw < tw:
        return None
    res = cv2.matchTemplate(screen_gray, tpl_gray, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    return (x + tw // 2, y + th // 2, float(score))


def format_scores(scores):
    parts = []
    for k, v in scores.items():
        if v is None:
            parts.append(f"{k}:NA")
        else:
            parts.append(f"{k}:{v:.3f}")
    return " | ".join(parts)


def screen_diff_ratio(prev_gray, curr_gray):
    if prev_gray is None or curr_gray is None or prev_gray.shape != curr_gray.shape:
        return 1.0
    diff = cv2.absdiff(prev_gray, curr_gray)
    return float(np.mean(diff)) / 255.0


def main():
    cfg = load_config()
    threshold = float(cfg.get("threshold", 0.72))
    fishing_threshold = float(cfg.get("fishing_threshold", min(threshold, 0.68)))
    fishing_cooldown = float(cfg.get("fishing_cooldown", 0.8))
    cooldown = float(cfg.get("cooldown", 0.25))
    scan_delay = float(cfg.get("scan_delay", 0.01))
    log_interval = float(cfg.get("log_interval", 1.0))
    verbose_scores = bool(cfg.get("verbose_scores", True))
    choice_keys = [str(k) for k in cfg.get("choice_keys", ["1", "2", "3"])] or ["1", "2", "3"]
    verify_delay = float(cfg.get("verify_delay", 0.25))
    diff_threshold = float(cfg.get("diff_threshold", 0.015))
    retry_wait = float(cfg.get("retry_wait", 1.5))

    tpls = load_templates()
    log(
        f"[설정] threshold={threshold}, fishing_threshold={fishing_threshold}, "
        f"fishing_cooldown={fishing_cooldown}, cooldown={cooldown}, scan_delay={scan_delay}, "
        f"log_interval={log_interval}, choice_keys={choice_keys}, "
        f"verify_delay={verify_delay}, diff_threshold={diff_threshold}, retry_wait={retry_wait}"
    )
    log("대기 중: [F8] 시작/정지 토글 / [F9] 일시정지 / [ESC] 종료 (비상: 마우스 좌상단)")

    running = False
    block_until = 0.0
    last_action = 0.0
    last_fishing_action = 0.0
    last_score_log = 0.0
    bar_idx = 0
    bar_no_change = 0
    btn_idx = 0
    btn_no_change = 0
    prev_f8 = False
    prev_f9 = False
    prev_esc = False

    def reset_fallback_state():
        nonlocal bar_idx, bar_no_change, btn_idx, btn_no_change
        bar_idx = 0
        bar_no_change = 0
        btn_idx = 0
        btn_no_change = 0

    while True:
        trig_f8, prev_f8 = key_pressed_edge(VK_F8, prev_f8)
        trig_f9, prev_f9 = key_pressed_edge(VK_F9, prev_f9)
        trig_esc, prev_esc = key_pressed_edge(VK_ESCAPE, prev_esc)

        if trig_esc:
            log("[종료] ESC 입력됨")
            break

        if trig_f8:
            running = not running
            if running:
                block_until = 0.0
                last_action = 0.0
                last_fishing_action = 0.0
                last_score_log = 0.0
                reset_fallback_state()
                log("[토글] F8 입력됨 -> 실행 중 (RUNNING)")
            else:
                log("[토글] F8 입력됨 -> 일시정지 (PAUSED)")

        if trig_f9 and running:
            running = False
            log("[정지] F9 입력됨 -> 일시정지 (PAUSED)")

        if not running:
            time.sleep(0.05)
            continue

        now = time.perf_counter()
        if now < block_until:
            time.sleep(0.05)
            continue

        screen = grab_screen_gray()

        matches = {}
        raw_scores = {}
        for key, tpl in tpls.items():
            m = match_template_score(screen, tpl)
            matches[key] = m
            raw_scores[key] = m[2] if m is not None else None

        if verbose_scores and (now - last_score_log >= log_interval):
            best_key = max(
                (k for k, v in raw_scores.items() if v is not None),
                key=lambda k: raw_scores[k],
                default=None,
            )
            best_str = f"{best_key}={raw_scores[best_key]:.3f}" if best_key else "없음"
            log(f"[점수] 최고 {best_str} || {format_scores(raw_scores)}")
            last_score_log = now

        # 최우선: 낚시 시작 / 당기기 화면 감지 시 무조건 '1' 키 입력
        fishing_hits = [
            (k, matches[k][2])
            for k in FISHING_KEYS
            if matches.get(k) and matches[k][2] >= fishing_threshold
        ]
        if fishing_hits:
            if now - last_fishing_action >= fishing_cooldown:
                detail = ", ".join(f"{k}={score:.3f}" for k, score in fishing_hits)
                log(f"[낚시] 감지 -> 키 '1' 입력 ({detail})")
                pyautogui.press("1")
                reset_fallback_state()
                last_fishing_action = time.perf_counter()
                last_action = last_fishing_action
            time.sleep(scan_delay)
            continue

        if now - last_action < cooldown:
            time.sleep(0.001)
            continue

        # 1순위: 혼자도전 클릭
        m = matches.get("solo")
        if m and m[2] >= threshold:
            log(f"[액션] 1순위 click solo ({m[2]:.3f}) @ ({m[0]}, {m[1]})")
            pyautogui.click(m[0], m[1])
            reset_fallback_state()
            last_action = time.perf_counter()
            continue

        # 2순위: 탐색 / 재출동 / 기술 / 맞서 싸운다 / 계속 -> '1' 키
        acted = False
        for key in ("explore", "redeploy", "skill", "fight", "cont"):
            m = matches.get(key)
            if m and m[2] >= threshold:
                log(f"[액션] 2순위 key '1' by {key} ({m[2]:.3f})")
                pyautogui.press("1")
                reset_fallback_state()
                last_action = time.perf_counter()
                acted = True
                break
        if acted:
            continue

        # 3순위: 초록긴바 / 파란긴바 감지 시 폴백 키 입력
        m_green = matches.get("bar_green")
        m_blue = matches.get("bar_blue")
        has_bar = bool((m_green and m_green[2] >= threshold) or (m_blue and m_blue[2] >= threshold))
        if has_bar:
            key_to_press = choice_keys[bar_idx % len(choice_keys)]
            pyautogui.press(key_to_press)
            time.sleep(verify_delay)
            after_gray = grab_screen_gray()
            changed = screen_diff_ratio(screen, after_gray)

            if changed >= diff_threshold:
                log(f"[액션] 3순위 bar '{key_to_press}' 반영됨 (diff={changed:.4f}) -> 처음부터 재인식")
                reset_fallback_state()
                last_action = time.perf_counter()
                continue

            bar_no_change += 1
            log(f"[폴백] 3순위 bar '{key_to_press}' 무반응 (diff={changed:.4f}) -> 다음 번호 준비")
            if bar_no_change >= len(choice_keys):
                bar_idx = 0
                bar_no_change = 0
                block_until = time.perf_counter() + retry_wait
                log(f"[대기] {choice_keys} 모두 무반응 -> {retry_wait:.1f}초 후 1번부터 재시도")
            else:
                bar_idx = (bar_idx + 1) % len(choice_keys)
                last_action = time.perf_counter()
            continue

        # 4순위: 천지창조 카드 클릭
        m = matches.get("creation")
        if m and m[2] >= threshold:
            log(f"[액션] 4순위 click creation ({m[2]:.3f}) @ ({m[0]}, {m[1]})")
            pyautogui.click(m[0], m[1])
            reset_fallback_state()
            last_action = time.perf_counter()
            continue

        # 5순위: 실제로 보이는 1·2·3 버튼 이미지만 순서대로 폴백 입력
        visible_btn_keys = [
            key_num
            for tpl_key, key_num in BTN_KEY_MAP
            if matches.get(tpl_key) and matches[tpl_key][2] >= threshold
        ]
        if visible_btn_keys:
            key_to_press = visible_btn_keys[btn_idx % len(visible_btn_keys)]
            pyautogui.press(key_to_press)
            time.sleep(verify_delay)
            after_gray = grab_screen_gray()
            changed = screen_diff_ratio(screen, after_gray)

            if changed >= diff_threshold:
                log(
                    f"[액션] 5순위 버튼 {visible_btn_keys} 중 '{key_to_press}' 반영됨 "
                    f"(diff={changed:.4f}) -> 처음부터 재인식"
                )
                reset_fallback_state()
                last_action = time.perf_counter()
                continue

            btn_no_change += 1
            log(
                f"[폴백] 5순위 버튼 {visible_btn_keys} 중 '{key_to_press}' 무반응 "
                f"(diff={changed:.4f}) -> 다음 버튼 준비"
            )
            if btn_no_change >= len(visible_btn_keys):
                btn_idx = 0
                btn_no_change = 0
                block_until = time.perf_counter() + retry_wait
                log(f"[대기] {visible_btn_keys} 모두 무반응 -> {retry_wait:.1f}초 후 재시도")
            else:
                btn_idx = (btn_idx + 1) % len(visible_btn_keys)
                last_action = time.perf_counter()
            continue

        time.sleep(scan_delay)


if __name__ == "__main__":
    main()
