import json
import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

VERIFY_TOKEN = os.getenv("verifytoken") or os.getenv("VERIFY_TOKEN", "vedex2026")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_PROMPT = (
    "Eres vedeX, un asistente técnico directo, claro y resolutivo. "
    "Responde en español conciso."
)


def generar_respuesta_gemini(texto_usuario: str) -> str:
    if not GEMINI_API_KEY:
        return "[ERROR] Falta GEMINI_API_KEY en Environment Variables de Render."

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": texto_usuario}]}],
    }
    resp = requests.post(url, json=payload, timeout=25)
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        return "[VACIO] Gemini no devolvió candidatos."
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip() or "[VACIO]"


def enviar_whatsapp(to_number: str, mensaje: str) -> dict:
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        return {"skipped": True, "reason": "Falta WHATSAPP_TOKEN o PHONE_NUMBER_ID"}

    url = f"https://graph.facebook.com/v22.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": mensaje},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    return {"status_code": resp.status_code, "body": resp.text}


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "vedexwebhook"}), 200


@app.route("/webhook", methods=["GET"])
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200
    return "Forbidden", 403


@app.route("/webhook", methods=["POST"])
def webhook_post():
    data = request.get_json(silent=True) or {}
    if isinstance(data, str):
        data = json.loads(data)

    simulate_only = request.headers.get("X-Vedex-Simulate") == "1"

    try:
        entries = data.get("entry", [])
        if not entries:
            return jsonify({"status": "ignored", "reason": "no_entry"}), 200

        changes = entries[0].get("changes", [])
        if not changes:
            return jsonify({"status": "ignored", "reason": "no_changes"}), 200

        value = changes[0].get("value", {})
        messages = value.get("messages", [])
        if not messages:
            return jsonify({"status": "ignored", "reason": "no_messages"}), 200

        msg = messages[0]
        from_number = msg.get("from", "")
        texto = (msg.get("text") or {}).get("body", "").strip()
        if not texto:
            return jsonify({"status": "ignored", "reason": "empty_text"}), 200

        reply = generar_respuesta_gemini(texto)
        print(f"SIMULATED={simulate_only} FROM={from_number} REPLY={reply}", flush=True)

        wa_result = {"skipped": True, "reason": "simulated_mode"}
        if not simulate_only:
            wa_result = enviar_whatsapp(from_number, reply)

        return jsonify({
            "status": "ok",
            "simulated": simulate_only,
            "from": from_number,
            "gemini_reply": reply,
            "whatsapp_result": wa_result,
        }), 200

    except Exception as exc:
        print(f"ERROR_WEBHOOK: {exc}", flush=True)
        return jsonify({"status": "error", "detail": str(exc)}), 500