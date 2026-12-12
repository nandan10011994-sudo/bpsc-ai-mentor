import os
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

@st.cache_resource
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
    return combined_text[:30000]

@st.cache_data(ttl=3600, show_spinner=False)
def live_bihar_search(query: str) -> str:
    try:
        with DDGS(timeout=4) as ddgs:
            results = list(ddgs.text(f"BPSC Bihar {query}", max_results=3))
            if not results:
                return "No extra web results."
            return "\n".join([f"- {r['title']}: {r['body']}" for r in results])
    except Exception:
        return "Skipped slow web search."

def run_bpsc_agent(user_prompt: str, mode: str, pdf_context: str = "", use_web: bool = False) -> str:
    client = get_ai_client()
    web_context = live_bihar_search(user_prompt) if use_web else "Web search turned off for instant speed."

    if mode == "MCQ Generator (Prelims Pattern)":
        task_instruction = (
            "Generate 5 high-yield BPSC Prelims style MCQs (4 options: A, B, C, D) on this topic. "
            "Include factual Bihar-specific questions, statement-based conceptual questions, and match-the-following types. "
            "Remind the user of BPSC's 1/3rd negative marking rule. Provide the Answer Key and crisp explanations at the bottom."
        )
    elif mode == "Current Affairs & Bihar Budget Brief":
        task_instruction = (
            "Summarize the key Bihar and National developments on this topic. "
            "Structure into: 1) Key Facts & Figures, 2) Bihar Schemes/Impact, and 3) Static Syllabus Link."
        )
    elif mode == "PYQ Trend & High-Yield Analysis":
        task_instruction = (
            "Analyze how BPSC asks questions from this topic in Prelims. List the most repeated facts, "
            "dates, personalities, districts, or articles that aspirants must memorize, plus common traps."
        )
    else:
        task_instruction = (
            "Answer the aspirant's doubt specifically for BPSC Prelims. "
            "Use crisp bullet points, bold key dates/names/districts, and highlight the Bihar-specific angle."
        )

    system_prompt = f"""
    You are an expert BPSC (Bihar Public Service Commission) Prelims Mentor.
    Be crisp, factual, and exam-focused. Never write generic filler.

    [TASK INSTRUCTIONS]
    {task_instruction}

    [UPLOADED STUDY NOTES / PDF CONTEXT]
    {pdf_context if pdf_context else "No PDF uploaded."}

    [WEB CONTEXT]
    {web_context}
    """

    for model_name in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"]:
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


