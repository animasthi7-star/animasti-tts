# app.py
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import os
from io import BytesIO
from dotenv import load_dotenv
from google.cloud import texttospeech

# Optional: Razorpay
try:
    import razorpay
except Exception:
    razorpay = None

# Load environment variables from .env
load_dotenv()

# Create Google credentials file from environment variable
GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON")
if GOOGLE_CREDS_JSON:
    with open("google-credentials.json", "w", encoding="utf-8") as f:
        f.write(GOOGLE_CREDS_JSON)
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.path.abspath("google-credentials.json")

# Initialize Flask
app = Flask(__name__)
CORS(app)

# Initialize Google TTS client
try:
    tts_client = texttospeech.TextToSpeechClient()
except Exception as e:
    print("Failed to initialize Google TTS client:", e)
    tts_client = None

# Initialize Razorpay client (if credentials exist)
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
if razorpay and RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
    razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
else:
    razorpay_client = None

# Map voice options
VOICE_MAP = {
    "NEUTRAL": {"ssmlGender": texttospeech.SsmlVoiceGender.NEUTRAL, "name": None},
    "MALE": {"ssmlGender": texttospeech.SsmlVoiceGender.MALE, "name": None},
    "FEMALE": {"ssmlGender": texttospeech.SsmlVoiceGender.FEMALE, "name": None},
}

def _escape(s: str) -> str:
    # Minimal SSML escaping
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;"))

@app.route("/api/test", methods=["GET"])
def api_test():
    return jsonify({"message": "Backend is working!"})

@app.route("/api/speak", methods=["POST"])
def speak():
    if not tts_client:
        return jsonify({"error": "TTS client not initialized"}), 500

    try:
        data = request.get_json(force=True)
    except Exception as e:
        return jsonify({"error": "Invalid JSON payload", "details": str(e)}), 400

    text = (data.get("text") or "").strip()
    language = data.get("language", "en-US")
    voice_type = data.get("voice", "NEUTRAL")  # NEUTRAL, MALE, FEMALE, CHILD
    pitch = float(data.get("pitch", 0.0))
    speaking_rate = float(data.get("speed", 1.0))

    if not text:
        return jsonify({"error": "No text provided"}), 400

    # Handle child voice with SSML
    if voice_type.upper() == "CHILD":
        ssml_text = f"""<speak><prosody pitch="+8st" rate="1.15">{_escape(text)}</prosody></speak>"""
        synthesis_input = texttospeech.SynthesisInput(ssml=ssml_text)
        selected_gender = texttospeech.SsmlVoiceGender.NEUTRAL
    else:
        synthesis_input = texttospeech.SynthesisInput(text=text)
        selected_gender = VOICE_MAP.get(voice_type.upper(), VOICE_MAP["NEUTRAL"])["ssmlGender"]

    voice_params = texttospeech.VoiceSelectionParams(
        language_code=language,
        ssml_gender=selected_gender
    )

    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.MP3,
        pitch=pitch,
        speaking_rate=speaking_rate
    )

    try:
        response = tts_client.synthesize_speech(
            input=synthesis_input,
            voice=voice_params,
            audio_config=audio_config
        )
    except Exception as e:
        print("Google TTS error:", repr(e))
        return jsonify({"error": "Google TTS failed", "details": str(e)}), 500

    return send_file(BytesIO(response.audio_content), mimetype="audio/mpeg", as_attachment=False,
                     download_name="output.mp3")

@app.route("/api/create_order", methods=["POST"])
def create_order():
    if not razorpay_client:
        return jsonify({"error": "Razorpay not configured"}), 500
    try:
        data = request.get_json(force=True)
    except Exception as e:
        return jsonify({"error": "Invalid JSON", "details": str(e)}), 400

    amount_rupees = int(data.get("amount", 10))
    amount_paise = amount_rupees * 100
    order = razorpay_client.order.create(dict(amount=amount_paise, currency="INR", payment_capture="1"))
    return jsonify(order)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Animasti TTS backend on 0.0.0.0:{port}")
    print("Google creds path:", os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
    app.run(host="0.0.0.0", port=port, debug=True)
