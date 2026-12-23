"""외부 API 호출: Gemini(선별·작성)와 텔레그램(발송)."""
import json, os, time

import requests

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def ask(cfg, prompt, schema):
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json",
                                 "responseSchema": schema}}
    for n in range(3):
        try:
            r = requests.post(GEMINI.format(cfg["model"]), json=body, timeout=90,
                              headers={"x-goog-api-key": os.environ["AI_API_KEY"]})
        except requests.RequestException as e:
            err = type(e).__name__
        else:
            if r.ok:
                parts = r.json()["candidates"][0]["content"]["parts"]
                return json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
            err = f"{r.status_code} {r.text[:300]}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        if n < 2:
            time.sleep(15 * (n + 1))
    raise RuntimeError(f"Gemini 호출 실패: {err}")


def send(text, cfg, link=""):
    """sent / unknown(응답만 못 받음, 중복을 막으려 발송된 것으로 간주) / 예외."""
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    # 기사 사진 카드. 구글뉴스 링크는 기사 사진 대신 구글 화면이 나와서 끈다
    card = cfg.get("photo_card") and link and "news.google.com" not in link
    preview = {"url": link, "prefer_large_media": True} if card else {"is_disabled": True}
    for _ in range(3):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30, json={
                "chat_id": os.environ.get("TELEGRAM_CHAT_ID") or "@" + cfg["channel_handle"], "text": text,
                "parse_mode": "HTML",
                "link_preview_options": preview})
        except requests.ConnectTimeout:
            continue
        except requests.RequestException:      # 오류문에 토큰이 든 주소가 있어 출력하지 않는다
            return "unknown"
        d = r.json()
        if d.get("ok"):
            return "sent"
        if r.status_code == 429:
            time.sleep(min(60, d.get("parameters", {}).get("retry_after", 5) + 1))
            continue
        raise RuntimeError(f"텔레그램 오류: {d.get('description')}")
    raise RuntimeError("텔레그램 발송 실패")
