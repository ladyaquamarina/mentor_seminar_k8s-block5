"""Audit-сервис, v1: принимает строки журнала от калькулятора.

POST /record {"line": "..."}  -> записать строку, {"stored": true}
GET  /count                   -> сколько записей принято
GET  /last                    -> последние 20 записей
GET  /health                  -> {"status": "ok"}

Хранилище — память процесса: для опытов с NetworkPolicy достаточно,
а перезапуск пода обнуляет счётчик (это заметно и обсуждается в задании 2).
"""
import os
import socket

from flask import Flask, jsonify, request

app = Flask(__name__)

RECORDS = []


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/record", methods=["POST"])
def record():
    payload = request.get_json(silent=True) or {}
    line = payload.get("line", "")
    RECORDS.append(line)
    return jsonify(stored=True, count=len(RECORDS))


@app.route("/count")
def count():
    return jsonify(hostname=socket.gethostname(), count=len(RECORDS))


@app.route("/last")
def last():
    return jsonify(last=RECORDS[-20:])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), threaded=True)
