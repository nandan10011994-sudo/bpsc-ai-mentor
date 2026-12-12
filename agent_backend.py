import os
from datetime import datetime, timedelta
import streamlit as st
from google import genai
from google.genai import types
from duckduckgo_search import DDGS
from pypdf import PdfReader

BPSC_SYLLABUS_CATEGORIES = [
    "History of India & Bihar (Ancient, Medieval, Modern — ~30-35 Qs)",
    "General Science (Physics, Chemistry, Biology — ~30 Qs)",
    "Current Affairs (Bihar State & National — ~30 Qs)",
    "Bihar Special (History, Geography, Economy, Schemes — ~20-25 Qs)",
    "Geography of India & Bihar (Rivers, Soils, Minerals, Census)",
    "Indian Polity & Bihar Administration (Panchayati Raj, Governance)",
    "Indian Economy & Bihar Budget / Economic Survey",
    "General Mental Ability / Maths (10 Qs)"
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
    flash_models, pro_models = [], []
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

@st.cache_data(show_spinner=False)
def load_permanent_repo_notes() -> str:
    """Reads all PDFs stored inside the 'bpsc_notes' folder in your GitHub repo automatically."""
    folder_path = "bpsc_notes"
    if not os.path.exists(folder_path):
        return ""
    combined_text = ""
    for filename in os.listdir(folder_path):
        if filename.lower().endswith(".pdf"):
            try:
                reader = PdfReader(os.path.join(folder_path, filename))
                combined_text += f"\n--- REPO NOTE: {filename} ---\n"
                for page in reader.pages:
                    text = page.extract_text()
                    if text:
                        combined_text += text + "\n"
            except Exception:
                continue
    return combined_text[:25000]

def extract_text_from_pdfs(uploaded_files) -> str:
    combined_text = ""
    for file in uploaded_files:
        reader = PdfReader(file)
        combined_text += f"\n--- UPLOADED PDF: {file.name} ---\n"
        for page in reader.pages:
            text = page.extract_text()
            if text:
                combined_text += text + "\n"
    return combined_text[:25000]

@st.cache_data(ttl=3600, show_spinner=False)
def targeted_bpsc_search(query: str, search_scope: str) -> str:
    """Searches strictly within Official Bihar Govt Portals and/or Top BPSC Coaching Institutions."""
    govt_sites = "site:bpsc.bihar.gov.in OR site:state.bihar.gov.in OR site:pib.gov.in OR site:prdbihar.gov.in"
    institute_sites = "site:drishtiias.com OR site:khanglobalstudies.com OR site:perfectionias.com OR site:eduteria.co.in OR site:studyiq.com"

    if search_scope == "Only Official Govt & BPSC Portals":
        domain_filter = govt_sites
    elif search_scope == "Top BPSC Institutes (Drishti, KGS, Perfection, Eduteria)":
        domain_filter = institute_sites
    else:
        domain_filter = f"{govt_sites} OR {institute_sites}"

    restricted_query = f"(BPSC Bihar {query}) ({domain_filter})"

    try:
        with DDGS(timeout=6) as ddgs:
            results = list(ddgs.text(restricted_query, max_results=5))
            if not results:
                return "No direct public article found on the selected portals/institutes for this exact query."
            return "\n".join([f"- [{r['title']}]: {r['body']} (Source: {r['href']})" for r in results])
    except Exception:
        return "Targeted search skipped due to network timeout."

def call_gemini(system_prompt: str, user_prompt: str, engine_choice: str = "Auto (Smart Routing)") -> str:
    client = get_ai_client()
    flash_models, pro_models = get_valid_models()

    if "Pro" in engine_choice:
        models_to_try = pro_models + flash_models + ["gemini-3.8-pro", "gemini-3.8-flash"]
    else:
        models_to_try = flash_models + pro_models + ["gemini-3.8-flash", "gemini-3.8-pro"]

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
                    temperature=0.1
                )
            )
            return response.text
        except Exception as e:
            last_error = str(e)
            continue

    st.error(f"Gemini API Error: {last_error}")
    st.stop()

def run_bpsc_agent(
    user_prompt: str,
    mode: str,
    subject_filter: str,
    pdf_context: str = "",
    use_web: bool = True,
    search_scope: str = "Combined (Govt Portals + Top BPSC Institutes)",
    engine_choice: str = "Auto (Smart Routing)"
) -> str:
    repo_notes = load_permanent_repo_notes()
    combined_notes = f"{repo_notes}\n{pdf_context}".strip()
    web_context = targeted_bpsc_search(user_prompt, search_scope) if use_web else "Web search turned off."

    if "Auto" in engine_choice:
        selected_engine = "Pro (Deep Analysis)" if mode in ["PYQ Trend & High-Yield Analysis", "MCQ Generator (Prelims Pattern)"] else "Flash (Fast)"
    else:
        selected_engine = engine_choice

    if mode == "Doubt Solver":
        task_instruction = (
            "Answer strictly for BPSC CCE Prelims using the provided repository PDFs, Govt portals, and Top BPSC Institute notes. "
            "Give exact Bihar districts, dates, committees, and facts. Cite the source link or PDF name."
        )
    elif mode == "MCQ Generator (Prelims Pattern)":
        task_instruction = (
            "Generate 5 high-difficulty BPSC CCE Prelims MCQs (4 options: A, B, C, D) matching recent 69th/70th/71st BPSC patterns: "
            "include multi-statement questions, 'How many pairs are correctly matched', and Bihar-specific factual traps. "
            "Include 1/3rd negative marking warning, Answer Key, and source-backed explanations."
        )
    elif mode == "Current Affairs & Bihar Budget Brief":
        task_instruction = (
            "Extract exam-relevant facts from Bihar Govt schemes, Budget, Economic Survey, and top BPSC institute current affairs. "
            "Format: 1) Exact Figures/Allocations, 2) Target Districts/Beneficiaries, 3) Link to BPSC Static Syllabus."
        )
    elif mode == "PYQ Trend & High-Yield Analysis":
        task_instruction = (
            "Break down how BPSC CCE Prelims frames tricky questions on this topic. List repeated keywords, "
            "chronological sequences, and common elimination traps used by BPSC."
        )
    else:
        task_instruction = f"""
        Segregate the study material strictly into the BPSC CCE Prelims Syllabus:
        1. **Syllabus Tag:** (Choose from: {', '.join(BPSC_SYLLABUS_CATEGORIES)})
        2. **Prelims ROI (Return on Investment):** High / Medium / Low based on BPSC 150-question weightage.
        3. **Micro-Notes (Bullet Points):** Only hard facts, dates, Bihar districts, and articles.
        4. **3 Active-Recall Flashcards (Q&A)**
        5. **Spaced-Repetition Schedule:** Day 1, Day 3, Day 7 revision targets.
        """

    system_prompt = f"""
    You are a dedicated BPSC CCE Prelims Specialist AI.
    Target Subject Filter: {subject_filter}
    STRICT RULE: No generic internet filler. Rely ONLY on the PDFs and targeted Bihar Govt / Top BPSC Institute sources below. Always cite your source.

    [TASK]
    {task_instruction}

    [PERMANENT REPO NOTES & UPLOADED PDFs]
    {combined_notes if combined_notes else "No PDF notes loaded."}

    [TARGETED GOVT & TOP BPSC INSTITUTE SEARCH ({search_scope})]
    {web_context}
    """
    return call_gemini(system_prompt, user_prompt, selected_engine)

def create_study_alarm_ics(topic: str, subject: str, study_date, study_time, duration_mins: int = 45) -> str:
    start_dt = datetime.combine(study_date, study_time)
    end_dt = start_dt + timedelta(minutes=duration_mins)
    fmt = "%Y%m%dT%H%M%S"

    return f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//BPSC Prelims AI Mentor//Study Alarm//EN
BEGIN:VEVENT
SUMMARY:🎯 BPSC Study: {topic} ({subject})
DTSTART:{start_dt.strftime(fmt)}
DTEND:{end_dt.strftime(fmt)}
DESCRIPTION:Scheduled BPSC CCE Prelims revision & MCQ practice for {topic}.
BEGIN:VALARM
TRIGGER:-PT5M
ACTION:DISPLAY
DESCRIPTION:BPSC Study Alarm: {topic} starts in 5 minutes!
END:VALARM
END:VEVENT
END:VCALENDAR"""






