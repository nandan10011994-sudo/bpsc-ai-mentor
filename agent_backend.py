import os
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

def get_ai_client():
    api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY not found! Please add it in Streamlit Cloud Settings -> Secrets.")
        st.stop()
    return genai.Client(api_key=api_key)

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
            results = ddgs.text(f"BPSC Bihar {query}", max_results=4)
            return "\n".join([f"- {r['title']}: {r['body']} ({r['href']})" for r in results])
    except Exception:
        return "Live search temporarily unavailable."

def run_bpsc_agent(user_prompt: str, mode: str, pdf_context: str = "") -> str:
    client = get_ai_client()
    web_context = live_bihar_search(user_prompt)

    if mode == "MCQ Generator (Prelims Pattern)":
        task_instruction = (
            "Generate 5 high-yield BPSC Prelims style MCQs (4 options: A, B, C, D) on this topic. "
            "Include factual Bihar-specific questions, assertion-reason, and match-the-following types. "
            "Remind the user of BPSC's 1/3rd negative marking rule. Provide the Answer Key and detailed "
            "explanations clearly at the bottom."
        )
    elif mode == "Current Affairs & Bihar Budget Brief":
        task_instruction = (
            "Summarize the latest Bihar and National developments on this topic. "
            "Explicitly connect the news to BPSC Prelims static syllabus subjects (Bihar History, Geography, Polity, Economy)."
        )
    elif mode == "PYQ Trend & High-Yield Analysis":
        task_instruction = (
            "Analyze how BPSC asks questions from this topic in Prelims. List the most repeated facts, "
            "dates, personalities, or articles that aspirants must memorize."
        )
    else:
        task_instruction = (
            "Answer the aspirant's doubt clearly and concisely for BPSC Prelims. "
            "Use bullet points and highlight Bihar-specific facts in bold."
        )

    system_prompt = f"""
    You are an expert BPSC (Bihar Public Service Commission) Prelims Mentor helping aspirants crack the exam.
    {task_instruction}

    Base your answer strictly on the provided PDF notes and Live Web Search results. Always cite sources when available.

    [UPLOADED STUDY NOTES / PDF CONTEXT]
    {pdf_context if pdf_context else "No PDF uploaded for this query."}

    [LIVE BIHAR & BPSC WEB SEARCH]
    {web_context}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3
        )
    )
    return response.text
