"""HTTP-обёртка над калькулятором, v5: отправка записей в audit-сервис.

GET /calc?op=add&a=2&b=3  -> {"result": 5}, запись в историю + отправка
                             копии записи в audit-сервис (если задан AUDIT_URL)
GET /history              -> последние 20 вычислений + их число
GET /audit-status         -> куда шлём записи и что ответил audit в последний раз
GET /stats                -> hostname, путь к файлу, сколько записей
GET /health               -> {"status": "ok"}
GET /crash                -> аварийное завершение процесса

Переменные окружения:
  DATA_DIR   каталог для history.log (по умолчанию /data).
  AUDIT_URL  адрес audit-сервиса, например http://calc-audit:5000/record.
             Пустое значение — отправка выключена. Ошибка доставки
             НЕ роняет вычисление: результат возвращается всегда,
             а сбой виден в /audit-status.
"""
import datetime
import json
import os
import socket
import urllib.request

from flask import Flask, jsonify, request

import calculator

app = Flask(__name__)

DATA_DIR = os.getenv("DATA_DIR", "/data")
HISTORY_FILE = os.path.join(DATA_DIR, "history.log")
AUDIT_URL = os.getenv("AUDIT_URL", "")

OPS = {
    "add": calculator.add,
    "sub": calculator.sub,
    "mul": calculator.mul,
    "div": calculator.div,
}

# последний итог отправки в audit — для диагностики сети
last_audit = {"url": AUDIT_URL, "ok": None, "detail": "ещё не отправляли"}


def append_history(line):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def read_history():
    if not os.path.exists(HISTORY_FILE):
        return []
    with open(HISTORY_FILE, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f]


def send_audit(line):
    """Отправить строку в audit-сервис; результат запомнить."""
    if not AUDIT_URL:
        last_audit.update(ok=None, detail="AUDIT_URL не задан, отправка выключена")
        return
    try:
        data = json.dumps({"line": line}).encode()
        req = urllib.request.Request(
            AUDIT_URL, data=data, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            last_audit.update(ok=True, detail=f"HTTP {resp.status}")
    except Exception as e:
        last_audit.update(ok=False, detail=str(e))


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/crash")
def crash():
    os._exit(1)


@app.route("/history")
def history():
    lines = read_history()
    return jsonify(count=len(lines), last=lines[-20:])


@app.route("/audit-status")
def audit_status():
    return jsonify(
        hostname=socket.gethostname(),
        audit_url=AUDIT_URL or None,
        last_delivery_ok=last_audit["ok"],
        detail=last_audit["detail"],
    )


@app.route("/stats")
def stats():
    return jsonify(
        hostname=socket.gethostname(),
        data_dir=DATA_DIR,
        history_file=HISTORY_FILE,
        file_exists=os.path.exists(HISTORY_FILE),
        count=len(read_history()),
    )


@app.route("/calc")
def calc():
    op = request.args.get("op", "add")
    if op not in OPS:
        return jsonify(error=f"unknown op: {op}"), 400
    try:
        a = float(request.args["a"])
        b = float(request.args["b"])
        result = round(OPS[op](a, b), 4)
    except (KeyError, ValueError) as e:
        return jsonify(error=str(e)), 400
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    line = f"{ts} {socket.gethostname()} {op} {a} {b} = {result}"
    append_history(line)
    send_audit(line)
    return jsonify(hostname=socket.gethostname(), result=result)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
