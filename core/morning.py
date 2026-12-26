"""아침 알림 — 서버가 켜져 있는 동안 설정한 시각(기본 07:00)에 오늘의 코디를 짜고 알린다.

cron · systemd 같은 상주 작업은 만들지 않는다. 서버 안의 스레드 하나다.
알림: PC 데스크톱 알림 + 열어 둔 사이트(폰 포함)의 브라우저 알림.
NTFY_TOPIC 환경변수를 넣었을 때만 ntfy.sh 로 폰 푸시도 보낸다(바깥 서비스라 기본은 끔).
"""

import datetime as dt
import os
import subprocess
import threading
import time
import urllib.request

from core import features, store

state = {"running": False, "last": "", "error": ""}


def notify(title, body):
    try:
        if os.name == "nt":
            ps = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]|Out-Null;"
                  "$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(1);"
                  "$x=$t.GetElementsByTagName('text');$x.Item(0).AppendChild($t.CreateTextNode($env:SM_T))|Out-Null;"
                  "$x.Item(1).AppendChild($t.CreateTextNode($env:SM_B))|Out-Null;"
                  "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('stylemake').Show("
                  "[Windows.UI.Notifications.ToastNotification]::new($t))")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "SM_T": title, "SM_B": body},
                           timeout=15, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            subprocess.run(["notify-send", "-a", "stylemake", title, body], timeout=10, capture_output=True)
    except Exception:  # noqa: BLE001
        pass
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if topic:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", body.encode("utf-8"),
                                         headers={"Title": "stylemake"})
            urllib.request.urlopen(req, timeout=15).close()
        except Exception:  # noqa: BLE001
            pass


def message(plan):
    names = {i["id"]: i for i in store.items()}
    picks = [(names[x["id"]].get("name") or names[x["id"]].get("category")) for x in plan.get("items", []) if x["id"] in names]
    w = plan.get("weather") or {}
    head = f"{w.get('sky', '')} {w.get('tmin', '')}~{w.get('tmax', '')}℃ · " if w else ""
    return head + (plan.get("summary") or "") + ("\n" + " + ".join(picks) if picks else "")


def run_today():
    if state["running"]:
        return None
    state["running"] = True
    try:
        plan = features.daily_plan()
        notify("오늘의 스타일", message(plan))
        state["last"], state["error"] = plan["date"], ""
        return plan
    except Exception as e:  # noqa: BLE001
        state["error"] = str(e)
        raise
    finally:
        state["running"] = False


def _due(now, hhmm):
    try:
        h, m = (int(x) for x in hhmm.split(":"))
    except ValueError:
        h, m = 7, 0
    at = now.replace(hour=h, minute=m, second=0, microsecond=0)
    # 서버를 늦게 켰어도 정오 전이면 그날 것은 만든다
    return at <= now < at.replace(hour=12, minute=0) if h < 12 else at <= now


def loop():
    while True:
        now = dt.datetime.now()
        today = now.date().isoformat()
        if state["last"] != today and _due(now, store.settings().get("notify_time", "07:00")):
            if store.plan(today):
                state["last"] = today  # 손으로 미리 만든 것이 있으면 알림만
                notify("오늘의 스타일", message(store.plan(today)))
            else:
                try:
                    run_today()
                except Exception:  # noqa: BLE001
                    state["last"] = today  # 실패해도 같은 날 계속 다시 돌지 않게
        time.sleep(30)


def start():
    threading.Thread(target=loop, daemon=True, name="morning").start()
