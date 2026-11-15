
import httpx

from app.config import settings


def test_gemini():
    model = "gemini-3.5-flash-lite"

    url = (
        f"https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    headers = {
        "x-goog-api-key": settings.GEMINI_API_KEY,
        "Content-Type": "application/json"
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": "Reply with exactly: GEMINI_CONNECTION_OK"
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 32
        }
    }

    print(f"Testing model: {model}", flush=True)

    try:
        response = httpx.post(
            url,
            headers=headers,
            json=payload,
            timeout=90
        )

        print("HTTP Status:", response.status_code, flush=True)

        if response.status_code == 200:
            data = response.json()

            answer = (
                data["candidates"][0]["content"]["parts"][0]["text"]
            )

            print("Gemini response:", answer, flush=True)

        else:
            print("API Error:", response.text, flush=True)

    except httpx.TimeoutException:
        print("Request timed out after 90 seconds.", flush=True)

    except Exception as error:
        print("Unexpected error:", repr(error), flush=True)


if __name__ == "__main__":
    test_gemini()
