import os, json, time, hmac, hashlib, urllib.parse, base64
from datetime import datetime, timezone, timedelta
import requests

KEY = os.environ["DS_KEY"]
STEP = float(os.environ.get("ALERT_STEP", "50"))
STATE_FILE = "ds_state.json"
BAL_URL = "https://api.deepseek.com/user/balance"

DD_TOKEN = os.environ.get("DD_BOT_TOKEN", "")
DD_SECRET = os.environ.get("DD_BOT_SECRET", "")


def load_state():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {}


def save_state(s):
    json.dump(s, open(STATE_FILE, "w"))


def get_balance():
    r = requests.get(BAL_URL, headers={"Authorization": f"Bearer {KEY}"}, timeout=30)
    r.raise_for_status()
    d = r.json()
    return float(d["balance_infos"][0]["total_balance"]), d.get("is_available", False)


def send_ding(text):
    if not DD_TOKEN or not DD_SECRET:
        print("ding skipped: missing token/secret")
        return
    ts = str(round(time.time() * 1000))
    sign = urllib.parse.quote_plus(base64.b64encode(
        hmac.new(DD_SECRET.encode(), f"{ts}\n{DD_SECRET}".encode(), hashlib.sha256).digest()))
    url = f"https://oapi.dingtalk.com/robot/send?access_token={DD_TOKEN}&timestamp={ts}&sign={sign}"
    r = requests.post(url, json={"msgtype": "text", "text": {"content": text}}, timeout=15)
    print(f"ding status={r.status_code}")


def now_bj():
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def month_tag():
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m")


state = load_state()
if state.get("month_tag") != month_tag():
    state = {"month_tag": month_tag(), "base": None, "last": None, "steps": []}

bal, ok = get_balance()

if state["base"] is None:
    state["base"] = bal
    state["last"] = bal
    save_state(state)
    print(f"{now_bj()} init base={bal:.2f}")
    raise SystemExit(0)

if bal > state["last"] + 0.01:
    state["base"] += bal - state["last"]

state["last"] = bal
spent = max(state["base"] - bal, 0.0)
cur_step = int(spent // STEP)
alerted = set(state["steps"])
new_steps = [s for s in range(1, cur_step + 1) if s not in alerted]

if new_steps:
    text = (
        f"DeepSeek 消费告警\n"
        f"本月已花约 {spent:.2f} 元\n"
        f"触发：{'、'.join(f'{s*STEP:.0f}元' for s in new_steps)}\n"
        f"当前余额 {bal:.2f} 元\n"
        f"时间 {now_bj()}"
    )
    send_ding(text)
    alerted.update(new_steps)
    state["steps"] = sorted(alerted)
    print(f"{now_bj()} ALERT steps={sorted(alerted)}")
else:
    print(f"{now_bj()} ok balance={bal:.2f} spent={spent:.2f}")

save_state(state)
