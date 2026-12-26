
import os
import logging

from flask import Flask, request, jsonify
from flask_cors import CORS
from openai import OpenAI

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)

app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

api_key = os.environ.get("OPENAI_API_KEY")

client = OpenAI(api_key=api_key) if api_key else None


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "name": "ULTIMATE HIM TECHNOLOGY OF AI",
        "status": "online"
    })


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "online",
        "ai_configured": client is not None
    })


@app.route("/chat", methods=["POST"])
def chat():
    if not client:
        return jsonify({
            "error": "AI API key is not configured."
        }), 503

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()

    if not message:
        return jsonify({
            "error": "Please enter a message."
        }), 400

    try:
        response = client.responses.create(
            model="gpt-4.1-mini",
            instructions=(
                "You are ULTIMATE HIM TECHNOLOGY OF AI, "
                "a helpful and intelligent AI assistant. "
                "Answer clearly and accurately. "
                "Reply in the language used by the user."
            ),
            input=message
        )

        return jsonify({
            "reply": response.output_text
        })

    except Exception as error:
        app.logger.exception("AI request failed")

        return jsonify({
            "error": "AI service unavailable. Please try again later."
        }), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
