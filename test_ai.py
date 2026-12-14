import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.1-flash-lite"
)

if not api_key:
    raise ValueError("Gemini API key not found")

client = genai.Client(api_key=api_key)

try:
    print("Connecting to Gemini AI...")

    response = client.models.generate_content(
        model=model,
        contents=(
            "Explain in two sentences how "
            "Alwaysdigimedia LLP can help "
            "a real estate company with "
            "social media management."
        )
    )

    print("AI CONNECTION SUCCESSFUL")
    print(response.text)

except Exception as e:
    print(f"AI ERROR: {e}")