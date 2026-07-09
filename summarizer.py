
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client=genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

PROMPTS={
"Short Summary":"Summarize in 8-10 short bullet points.",
"Detailed Summary":"Provide a detailed explanation with headings and bullet points.",
"Exam Notes":"Create exam-ready notes with headings, definitions and important points.",
"Bullet Points":"Convert the document into concise bullet points only.",
"Key Concepts":"List the important concepts with a 2-3 line explanation for each.",
"Explain Like I'm 10":"Explain the content in very simple English as if teaching a 10-year-old."
}

def summarize_text(text,style="Short Summary"):
    instruction=PROMPTS.get(style,PROMPTS["Short Summary"])

    prompt=f"""
You are an expert study assistant.

{instruction}

Rules:
- Return plain text only.
- No Markdown.
- Use the • symbol for bullet points where appropriate.

Document:
{text}
"""
    try:
        response=client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        result=response.text
        for x in ["**","__","```","#"]:
            result=result.replace(x,"")
        result=result.replace("* ","• ").replace("*","")
        return result.strip()

    except Exception as e:
        return f"Error: {e}"
