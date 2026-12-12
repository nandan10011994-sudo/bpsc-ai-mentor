import os
import re
import urllib.request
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
def index_permanent_library() -> list:
    """Indexes every page of every PDF in 'bpsc_notes/' so you can store 200+ MB of eBooks and search accurately."""
    folder_path = "bpsc_notes"
    pages_index = []
    if not os.path.exists(folder_path):
        return pages_index

    for filename in os.listdir(folder_path):
        if filename.lower().endswith(".pdf"):
            try:
                reader = PdfReader(os.path.join(folder_path, filename))
                for page_num, page in enumerate(reader.pages, start=1):
                    text = page.extract_text()
                    if text and len(text.strip()) > 40:
                        pages_index.append({
                            "source": f"{filename} (Page {page_num})",
                            "text": text.strip()
                        })
            except Exception:
                continue
    return pages_index

def index_uploaded_pdfs(uploaded_files) -> list:
    pages_index = []
    for file in uploaded_files:
        try:
            reader = PdfReader(file)
            for page_num, page in enumerate(reader.pages, start=1):
                text = page.extract_text()
                if text and len(text.strip()) > 40:
                    pages_index.append({
                        "source": f"Uploaded: {file.name} (Page {page_num})",
                        "text": text.strip()
                    })
        except Exception:
            continue
    return pages_index

def search_relevant_pages(query: str, all_pages: list, top_k: int = 8) -> str:
    """Finds the most relevant pages across hundreds of MB of PDFs using keyword relevance scoring."""
    if not all_pages:
        return ""
    keywords = [w.lower() for w in re.findall(r"\w+", query) if len(w) > 2]
    if not keywords:
        selected = all_pages[:top_k]
        return "\n\n".join([f"--- [{p['source']}] ---\n{p['text'][:3500]}" for p in selected])

    scored_pages = []
    for page in all_pages:
        text_lower = page["text"].lower()
        score = sum(text_lower.count(kw) for kw in keywords)
        if score > 0:
            scored_pages.append((score, page))

    scored_pages.sort(key=lambda x: x[0], reverse=True)
    top_pages = [p for _, p in scored_pages[:top_k]]

    if not top_pages:
        top_pages = all_pages[:4]

    return "\n\n".join([f"--- [{p['source']}] ---\n{p['text'][:3500]}" for p in top_pages])

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_custom_url_text(url: str) -> str:
    """Fetches clean readable text directly from a user-provided article URL."""
    try:
        req = urllib.request.Request(url.strip(), headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore")
        clean = re.sub(r"<script.*?>.*?</script>|<style.*?>.*?</style>", " ", html, flags=re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", clean)
        text = re.sub(r"\s+", " ", text).strip()
        return f"\n--- CUSTOM URL SOURCE ({url}) ---\n{text[:12000]}\n"
    except Exception as e:
        return f"\n--- CUSTOM URL ({url}): Could not fetch directly ({e}) ---\n"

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

def generate_notes_from_custom_sources(selected_sources: list, target_topic: str, subject_filter: str, engine_choice: str) -> str:
    """Builds dedicated BPSC CCE Prelims notes strictly from the user's selected Custom Source Vault items."""
    compiled_source_material = ""
    for src in selected_sources:
        if src["type"] == "Website Link (URL)":
            compiled_source_material += fetch_custom_url_text(src["value"])
        else:
            compiled_source_material += f"\n--- SAVED SOURCE: {src['name']} ---\n{src['value']}\n"

    system_prompt = f"""
    You are an experienced BPSC CCE Teacher and Note-Maker.
    STRICT RULE: Generate notes ONLY from the user's selected Custom Sources provided below. Do NOT bring outside generic facts unless explaining a term directly mentioned in the source.
    Target Syllabus Subject: {subject_filter}

    Format the generated notes strictly for BPSC CCE Prelims revision:
    1. **Syllabus Classification & Exam Priority**
    2. **Teacher's Master Revision Notes (Bullet Points):** Highlight exact dates, Bihar districts, committees, figures, and schemes in **bold**.
    3. **Prelims Trap Alert:** Point out 2-3 confusing facts from this source that BPSC examiners twist in statements.
    4. **3 Practice MCQs (4 Options + Answer Key)** based strictly on these notes.

    [USER'S SELECTED CUSTOM SOURCES]
    {compiled_source_material}
    """
    prompt = f"Generate complete BPSC CCE Prelims revision notes on: {target_topic}" if target_topic.strip() else "Generate complete BPSC CCE Prelims revision notes from all selected sources."
    return call_gemini(system_prompt, prompt, engine_choice)

def run_bpsc_agent(
    user_prompt: str,
    mode: str,
    subject_filter: str,
    uploaded_pages: list = None,
    use_web: bool = True,
    search_scope: str = "Combined (Govt Portals + Top BPSC Institutes)",
    engine_choice: str = "Auto (Smart Routing)"
) -> str:
    repo_pages = index_permanent_library()
    all_pages = repo_pages + (uploaded_pages or [])
    matched_book_context = search_relevant_pages(user_prompt, all_pages, top_k=8)

    web_context = targeted_bpsc_search(user_prompt, search_scope) if use_web else "Web search turned off."

    if "Auto" in engine_choice:
        selected_engine = "Pro (Deep Analysis)" if mode in ["PYQ Trend & High-Yield Analysis", "MCQ Generator (Prelims Pattern)"] else "Flash (Fast)"
    else:
        selected_engine = engine_choice

    if mode == "Doubt Solver":
        task_instruction = (
            "Teach and clarify this topic like an expert BPSC CCE Mentor. Combine facts from the eBooks/PDFs and trusted portals. "







