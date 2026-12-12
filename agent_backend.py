import os
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

def get_ai_client():
    api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY not found! Add it in Manage App -> Settings -> Secrets.")
        st.stop()
    return genai.Client(api_key=api_key.strip())

def extract_text_from_pdfs(uploaded_files) -> str:
    combined_text = ""
    for file in uploaded_files:
        reader = PdfReader(file)
        for page in reader.pages:
            text = page.extract_text()
            if text:
                combined_text += text + "\n"
    return combined_text[:35000]

def live_bihar_search(query: str) -> str:
    try:
        with DDGS() as ddgs:
            results = ddgs.text(f"BPSC Bihar {query}", max_results=5)
            return "\n".join([f"- {r['title']}: {r['body']} ({r['href']})" for r in results])
    except Exception:
        return "Live search temporarily unavailable."

def get_available_models(client) -> list:
    candidates = ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.0-flash"]
    try:
        for m in client.models.list():
            name = m.name.replace("models/", "")
            if "flash" in name and name not in candidates:
                candidates.append(name)
    except Exception:
        pass
    return candidates

def run_bpsc_agent(user_prompt: str, mode: str, pdf_context: str = "") -> str:
    client = get_ai_client()
    web_context = live_bihar_search(user_prompt)

    if mode == "MCQ Generator (Prelims Pattern)":
        task_instruction = (
            "Generate 5 high-yield BPSC Prelims style MCQs (4 options: A, B, C, D) on this topic. "
            "Include a realistic mix of factual Bihar-specific questions, assertion-reason, and match-the-following types "
            "matching recent BPSC CCE Prelims trends. Remind the aspirant of BPSC's 1/3rd negative marking rule. "
            "Provide a clean Answer Key and detailed explanations with Bihar context at the bottom."
        )
    elif mode == "Current Affairs & Bihar Budget Brief":
        task_instruction = (
            "Summarize the latest Bihar and National developments on this topic. "
            "Structure the output with: 1) Key Facts & Figures, 2) Bihar-Specific Impact/Schemes, "
            "and 3) Direct Link to BPSC Prelims Static Syllabus (History, Geography, Polity, or Economy)."
        )
    elif mode == "PYQ Trend & High-Yield Analysis":
        task_instruction = (
            "Analyze how BPSC asks questions from this topic in Prelims. List the most frequently repeated facts, "
            "dates, personalities, districts, or constitutional articles that aspirants must memorize, plus common traps."
        )
    else:
        task_instruction = (
            "Answer the aspirant's doubt specifically for BPSC Prelims preparation. "
            "Avoid generic textbook essays—use crisp bullet points, bold key dates/names/districts, "
            "and always highlight the Bihar-specific angle."
        )

    system_prompt = f"""
    You are a strict, exam-focused BPSC (Bihar Public Service Commission) Prelims Mentor.
    Never give generic AI filler responses. Every answer must be tailored to cracking BPSC CCE Prelims.

    [TASK INSTRUCTIONS]
    {task_instruction}

    [GROUNDING & SOURCES]
    Base your answer on the uploaded PDF notes and Live Web Search results below. Cite sources when available.

    [UPLOADED STUDY NOTES / PDF CONTEXT]
    {pdf_context if pdf_context else "No PDF uploaded for this query."}

    [LIVE BIHAR & BPSC WEB SEARCH]
    {web_context}
    """

    last_error = "No compatible model found."
    for model_name in get_available_models(client):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2
                )
            )
            return response.text
        except Exception as e:
            last_error = str(e)
            continue

    st.error(f"Gemini API Error: {last_error}")
    st.stop()

