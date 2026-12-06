import os
import requests

# =====================================================
# CONFIG
# =====================================================

API_KEY = os.environ.get("GEMINI_API_KEY", "YOUR_API_KEY_HERE")
MODEL = "gemini-flash-latest"

# =====================================================


def test_list_models():
    print("\n" + "=" * 100)
    print("LISTING MODELS (validates the key without spending generation tokens)")
    print("=" * 100)

    url = "https://generativelanguage.googleapis.com/v1beta/models"

    try:
        response = requests.get(url, params={"key": API_KEY}, timeout=15)

        if response.status_code == 200:
            models = response.json().get("models", [])
            print(f"Key is VALID — {len(models)} models visible.\n")
            for m in models:
                methods = m.get("supportedGenerationMethods", [])
                tag = "generateContent" if "generateContent" in methods else ",".join(methods) or "no methods"
                print(f"  {m.get('name'):45s} [{tag}]")
        else:
            print(f"Key check FAILED — HTTP {response.status_code}")
            print(response.text)

    except Exception as e:
        print("Request failed")
        print(e)


def chat():
    print("\n" + "-" * 80)
    print(f"CHAT with {MODEL} — type 'exit' or 'quit' to stop")
    print("-" * 80 + "\n")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    history = []

    while True:
        try:
            user_text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_text:
            continue
        if user_text.lower() in ("exit", "quit"):
            break

        history.append({"role": "user", "parts": [{"text": user_text}]})

        try:
            response = requests.post(url, params={"key": API_KEY}, json={"contents": history}, timeout=30)

            if response.status_code == 200:
                data = response.json()
                reply = data["candidates"][0]["content"]["parts"][0]["text"]
                print(f"gemini> {reply}\n")
                history.append({"role": "model", "parts": [{"text": reply}]})
            else:
                print(f"Request FAILED — HTTP {response.status_code}")
                print(response.text)
                history.pop()  # drop the unanswered turn so history stays consistent

        except Exception as e:
            print("Request failed")
            print(e)
            history.pop()


if __name__ == "__main__":

    if API_KEY == "YOUR_API_KEY_HERE":
        print("Set GEMINI_API_KEY env var, or paste the key into API_KEY above.")
    else:
        test_list_models()
        chat()
