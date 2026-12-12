import os
from datetime import datetime, timedelta
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

BPSC_SYLLABUS_CATEGORIES = [
    "History of India & Bihar (Ancient, Medieval, Modern)",
    "Geography of India & Bihar (Rivers, Soils, Minerals, Census)",
    "Indian Polity & Bihar Administration (Panchayati Raj, Governance)",
    "Indian Economy & Bihar Budget / Economic Survey",
    "General Science (Physics, Chemistry, Biology)",
    "Current Affairs (Bihar State & National)",
    "General Mental Ability / Maths"
]

@st.cache_resource
def get_ai_client():
    api_key = st.secrets.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        st.error("GEMINI_API_KEY not found! Add it in Manage App -> Settings -> Secrets.")
        st.stop()
    return genai.Client(api_key=api_key.strip())

@st.cache_data(ttl=86400, show_spinner=False)
def get_valid_models():
    client = get_ai_client()
    flash_models = []
    pro_models = []
    try:
        for m in client.models.list():
            name = m.name.replace("models/", "")
            methods = getattr(m, "supported_generation_methods", None) or getattr(m, "supported_actions", []) or []
            if not methods or "generateContent" in methods:
                if "flash" in name and "image" not in name and "audio" not in name:
                    flash_models.append(name)
                elif "pro" in name and "image" not in name:
                    pro_models.append(name)
    except Exception:
        pass
    return flash_models, pro_models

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

def call_gemini(system_prompt: str, user_prompt: str, engine_choice: str = "Auto (Smart Routing)") -> str:
    client = get_ai_client()
    flash_models, pro_models = get_valid_models()

    if "Pro" in engine_choice:
        models_to_try = pro_models + flash_models + ["gemini-3.8-pro", "gemini-3.8-flash"]
    else:
        models_to_try = flash_models + pro_models + ["gemini-3.8-flash", "gemini-3.8-pro"]

    # Remove duplicates while preserving order
    seen = set()
    ordered_models = [x for x in models_to_try if not (x in seen or seen.add(x))]

    last_error = "No compatible model found."
    for model_name in ordered_models:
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

def run_bpsc_agent(user_prompt: str, mode: str, subject_filter: str, pdf_context: str = "", use_web: bool = False, engine_choice: str = "Auto (Smart Routing)") -> str:
    web_context = live_bihar_search(user_prompt) if use_web else "Web search turned off."

    if "Auto" in engine_choice:
        if mode in ["PYQ Trend & High-Yield Analysis", "MCQ Generator (Prelims Pattern)"]:
            selected_engine = "Pro (Deep Analysis)"
        else:
            selected_engine = "Flash (Fast)"
    else:
        selected_engine = engine_choice

    if mode == "Doubt Solver":
        task_instruction = (
            "Answer the aspirant's doubt clearly and concisely for BPSC Prelims. "
            "Use crisp bullet points, bold key dates/names/districts, and always highlight the Bihar-specific angle."
        )
    elif mode == "MCQ Generator (Prelims Pattern)":
        task_instruction = (
            "Generate 5 high-yield BPSC Prelims style MCQs (4 options: A, B, C, D) on this topic. "
            "Include factual Bihar-specific questions, assertion-reason, and match-the-following types matching recent BPSC CCE Prelims trends. "
            "Remind the user of BPSC's 1/3rd negative marking rule. Provide a clean Answer Key and detailed explanations at the bottom."
        )
    elif mode == "Current Affairs & Bihar Budget Brief":
        task_instruction = (
            "Summarize the latest Bihar and National developments on this topic. "
            "Structure into: 1) Key Facts & Figures, 2) Bihar-Specific Schemes/Impact, "
            "and 3) Direct Link to BPSC Prelims Static Syllabus (History, Geography, Polity, or Economy)."
        )
    elif mode == "PYQ Trend & High-Yield Analysis":
        task_instruction = (
            "Analyze how BPSC asks questions from this topic in Prelims. List the most repeated facts, "
            "dates, personalities, districts, or articles that aspirants must memorize, plus common traps."
        )
    else:
        task_instruction = f"""
        Analyze the user's pasted notes or uploaded PDF content and segregate it strictly according to the official BPSC Prelims Syllabus.
        Provide the output in this structured format:
        1. **Primary BPSC Syllabus Subject & Sub-Topic:** (Classify under one of: {', '.join(BPSC_SYLLABUS_CATEGORIES)})
        2. **Exam Weightage & Priority:** (High / Medium / Low based on recent BPSC Prelims trends)
        3. **Segregated Study Notes (Crisp Bullet Points):** Extract and organize key facts, dates, Bihar-specific links, and definitions.
        4. **3 Quick Revision Flashcards (Q&A):** For rapid mobile review.
        5. **Recommended Spaced-Repetition Follow-Up Plan:** Tell the aspirant exactly when to revise this topic next (Day 1, Day 3, Day 7).
        """

    system_prompt = f"""
    You are an expert BPSC (Bihar Public Service Commission) Prelims Mentor and Syllabus Organizer.
    Target Syllabus Category Selected by User: {subject_filter}
    Be crisp, factual, and exam-focused. Never write generic filler.

    [TASK INSTRUCTIONS]
    {task_instruction}

    [UPLOADED PDF / NOTES CONTEXT]
    {pdf_context if pdf_context else "No PDF uploaded."}

    [WEB CONTEXT]
    {web_context}
    """
    return call_gemini(system_prompt, user_prompt, selected_engine)

def create_study_alarm_ics(topic: str, subject: str, study_date, study_time, duration_mins: int = 45) -> str:
    start_dt = datetime.combine(study_date, study_time)
    end_dt = start_dt + timedelta(minutes=duration_mins)
    fmt = "%Y%m%dT%H%M%S"

    ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//BPSC Prelims AI Mentor//Study Alarm//EN
BEGIN:VEVENT
SUMMARY:🎯 BPSC Study: {topic} ({subject})
DTSTART:{start_dt.strftime(fmt)}
DTEND:{end_dt.strftime(fmt)}
DESCRIPTION:Scheduled BPSC Prelims revision & MCQ practice for {topic}. Stay consistent!
BEGIN:VALARM
TRIGGER:-PT5M
ACTION:DISPLAY
DESCRIPTION:BPSC Study Alarm: {topic} starts in 5 minutes!
END:VALARM
END:VEVENT
END:VCALENDAR"""
    return ics_content





