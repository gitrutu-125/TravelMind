
import httpx
from app.config import settings

url = "https://generativelanguage.googleapis.com/v1beta/models"

headers = {
    "x-goog-api-key": settings.GEMINI_API_KEY
}

try:
    print("Checking available Gemini models...", flush=True)

    response = httpx.get(
        url,
        headers=headers,
        timeout=30
    )

    print("HTTP Status:", response.status_code)

    if response.status_code == 200:
        data = response.json()

        for model in data.get("models", []):
            methods = model.get("supportedGenerationMethods", [])

            if "generateContent" in methods:
                print(model.get("name"))

    else:
        print(response.text)

except Exception as error:
    print("ERROR:", repr(error))
