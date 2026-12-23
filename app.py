import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "vedex2026")

# --- SOLO PARA PRUEBA RÁPIDA (REVOCAR LUEGO) ---
GEMINI_API_KEY = "AQ.Ab8RN6KviRc9PPKGBFYibPomRRB6fcxOrgt1C0iI_OYr4i4zpA"
WHATSAPP_TOKEN = "EAA8gwZCP39B8BTfqZCNWAjzD9ZB250ZCnMVw8nCfnfSHqNhwcnJwSioctaiPPKNzjRkWNLs7UJLhZBHRhVZBm9UruUgB0PYu8OxlKXJqBRmDxZBW1ZBw7ZCSrmLkCRMGtPv0vmx4jT4PMhy25O1GFBoFyAeBf4dTBZBt6ibRY1e2utQlECnBugApTLJfHFs2IX9P3G3oy9qSJWMPpNvWq4CceiHMeXZBBh7U0JZAdWZCf5JoZBjCPZClUV0dgfYBZAVePgamxSZAJ8LjIncVALdnqfMaws79QJQZDZD"
PHONE_NUMBER_ID = "1500015603198523"
# ----------------------------------------------

GEMINI_MODEL = "gemini-3.5-flash-lite"
GRAPH_VERSION = "v27.0"


def generar_respuesta_gemini(texto_usuario: str) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            "Eres el asistente de vedeX. Responde breve, claro y útil "
                            f"a este mensaje de WhatsApp: {texto_usuario}"
                        )
                    }
                ]
            }
        ]
    }
    resp = requests.post(url, json=payload, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    candidatos = data.get("candidates", [])
    if not candidatos:
        return "Recibí tu mensaje en vedeX, pero no pude generar respuesta ahorita."
    partes = candidatos[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in partes).strip() or "Mensaje recibido."


def enviar_whatsapp(to_phone: str, mensaje: str) -> None:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": mensaje[:4000]},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    print("GRAPH_RESP:", resp.status_code, resp.text, flush=True)


@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")
        if mode == "subscribe" and token == VERIFY_TOKEN:
            return challenge, 200
        return "Forbidden", 403

    data = request.get_json(silent=True) or {}
    print("PAYLOAD:", data, flush=True)

    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                for msg in messages:
                    if msg.get("type") != "text":
                        continue
                    remitente = msg.get("from")
                    texto = (msg.get("text") or {}).get("body", "").strip()
                    if not remitente or not texto:
                        continue
                    respuesta = generar_respuesta_gemini(texto)
                    enviar_whatsapp(remitente, respuesta)
    except Exception as exc:
        print("ERROR_WEBHOOK:", repr(exc), flush=True)

    return jsonify({"status": "received"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)