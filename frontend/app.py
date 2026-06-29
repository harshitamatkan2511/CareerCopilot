import streamlit as st
import httpx
import json
import os

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="CareerCopilot AI",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Cookie-based session persistence ────────────────────────────────────────
try:
    from streamlit_cookies_controller import CookieController
    _cookies = CookieController()
    # Restore token from cookie on page load
    if not st.session_state.get("token"):
        saved_token = _cookies.get("cc_token")
        saved_email = _cookies.get("cc_email")
        if saved_token:
            st.session_state["token"] = saved_token
        if saved_email:
            st.session_state["email"] = saved_email
except Exception:
    _cookies = None


def _save_session(token: str, email: str):
    st.session_state["token"] = token
    st.session_state["email"] = email
    if _cookies:
        try:
            _cookies.set("cc_token", token, max_age=86400)   # 24h
            _cookies.set("cc_email", email, max_age=86400)
        except Exception:
            pass


def _clear_session():
    st.session_state.clear()
    if _cookies:
        try:
            _cookies.remove("cc_token")
            _cookies.remove("cc_email")
        except Exception:
            pass


# ── Auth helpers ────────────────────────────────────────────────────────────

def _headers() -> dict:
    token = st.session_state.get("token", "")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _api(method: str, path: str, timeout: int = 60, **kwargs):
    try:
        response = httpx.request(method, f"{API_URL}{path}", headers=_headers(), timeout=timeout, **kwargs)
        return response
    except httpx.RequestError as e:
        st.error(f"Connection error: {e}")
        return None


def _error_msg(r, default: str) -> str:
    try:
        return r.json().get("detail", default)
    except Exception:
        return f"{default} (status {r.status_code}: {r.text[:200]})"


def _is_logged_in() -> bool:
    return bool(st.session_state.get("token"))


# ── Pages ────────────────────────────────────────────────────────────────────

def page_login():
    st.title("CareerCopilot AI")
    st.caption("Agentic Career Intelligence Platform")

    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", width="stretch")

        if submitted:
            r = _api("POST", "/auth/login", json={"email": email, "password": password})
            if r and r.status_code == 200:
                _save_session(r.json()["access_token"], email)
                st.rerun()
            elif r:
                st.error(_error_msg(r, "Login failed"))

    with tab_register:
        with st.form("register_form"):
            email = st.text_input("Email", key="reg_email")
            password = st.text_input("Password", type="password", key="reg_pass")
            submitted = st.form_submit_button("Create Account", width="stretch")

        if submitted:
            r = _api("POST", "/auth/register", json={"email": email, "password": password})
            if r and r.status_code == 200:
                _save_session(r.json()["access_token"], email)
                st.rerun()
            elif r:
                st.error(_error_msg(r, "Registration failed"))


def page_upload():
    st.header("Upload Resume")
    st.caption("Upload your PDF resume to extract your profile and start matching jobs.")

    # Show existing profile if already uploaded
    existing = _api("GET", "/profile/me")
    if existing and existing.status_code == 200:
        profile = existing.json()
        parsed = json.loads(profile.get("parsed_json", "{}"))
        st.success("Profile loaded from database.")
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Skills")
            st.write(", ".join(parsed.get("skills", [])))
            st.subheader("Domains")
            st.write(", ".join(parsed.get("domains", [])))
        with col2:
            st.subheader("Experience")
            for exp in parsed.get("experience", []):
                st.write(f"**{exp.get('role')}** at {exp.get('company')} ({exp.get('years')} yrs)")
            st.subheader("Preferred Locations")
            locs = parsed.get("preferred_locations", [])
            st.write(", ".join(locs) if locs else "Not specified")
        st.divider()
        st.caption("Want to update your profile? Upload a new PDF below.")

    uploaded = st.file_uploader("Choose a PDF file", type=["pdf"])

    if uploaded:
        with st.spinner("Extracting your profile with Claude (first run downloads embedding model ~90MB)..."):
            r = _api("POST", "/profile/upload", timeout=300, files={"file": (uploaded.name, uploaded.getvalue(), "application/pdf")})

        if r and r.status_code == 200:
            st.success("Profile extracted successfully!")
            profile = r.json()
            parsed = json.loads(profile.get("parsed_json", "{}"))

            col1, col2 = st.columns(2)
            with col1:
                st.subheader("Skills")
                skills = parsed.get("skills", [])
                st.write(", ".join(skills) if skills else "None found")
                st.subheader("Domains")
                st.write(", ".join(parsed.get("domains", [])))
            with col2:
                st.subheader("Experience")
                for exp in parsed.get("experience", []):
                    st.write(f"**{exp.get('role')}** at {exp.get('company')} ({exp.get('years')} yrs)")
                st.subheader("Preferred Locations")
                locs = parsed.get("preferred_locations", [])
                st.write(", ".join(locs) if locs else "Not specified")
        elif r:
            st.error(_error_msg(r, "Upload failed"))


def page_jobs():
    st.header("Matched Jobs")

    r = _api("GET", "/jobs?limit=30")
    if not r or r.status_code != 200:
        if r and r.status_code == 404:
            st.info("No jobs found yet. Your profile will be matched against jobs in the next discovery cycle.")
        return

    jobs = r.json()
    if not jobs:
        st.info("No matched jobs yet. Check back after the next discovery cycle.")
        return

    # Pre-populate which jobs already have generated docs (1 API call instead of N)
    if "docs_checked" not in st.session_state:
        r_all_docs = _api("GET", "/applications/docs/available")
        if r_all_docs and r_all_docs.status_code == 200:
            for job_id in r_all_docs.json():
                st.session_state[f"docs_ready_{job_id}"] = True
        st.session_state["docs_checked"] = True

    # Filter: only show meaningful matches
    filtered = [
        j for j in jobs
        if j.get("final_score", 0) >= 35 or j.get("growth_score", 0) >= 70
    ]

    if not filtered:
        st.info("No strong matches yet. The system will re-score jobs in the next cycle.")
        return

    st.caption(f"Showing {len(filtered)} quality matches (score ≥ 35% or growth ≥ 70%), ranked by final score.")

    for item in filtered:
        job = item["job"]
        risk = item["risk_label"]
        risk_color = {
            "Low Risk Apply": "🟢",
            "Medium Risk Apply": "🟡",
            "High Risk Apply": "🟠",
            "Skip": "🔴",
        }.get(risk, "⚪")

        with st.expander(
            f"{risk_color} **{job['title']}** at {job['company']} | "
            f"Score: {item['final_score']:.0f}  |  {risk}"
        ):
            col1, col2, col3 = st.columns(3)
            col1.metric("Match Score", f"{item['match_score']:.0f}%")
            col2.metric("Growth Score", f"{item['growth_score']:.0f}%")
            col3.metric("Final Score", f"{item['final_score']:.0f}%")

            explain = item.get("explainability", {})
            if explain.get("recommendation"):
                st.info(explain["recommendation"])

            # Skills breakdown — from explainability
            skills_matched = explain.get("skills_matched", [])
            skills_missing = explain.get("skills_missing", [])
            if skills_matched or skills_missing:
                sc1, sc2 = st.columns(2)
                with sc1:
                    if skills_matched:
                        st.markdown("**✅ Skills Matched**")
                        st.write(", ".join(skills_matched[:8]))
                with sc2:
                    if skills_missing:
                        st.markdown("**📚 Skills to Learn**")
                        st.write(", ".join(skills_missing[:6]))

            if job.get("salary_min") or job.get("salary_max"):
                salary = f"${job.get('salary_min', 0):,.0f} – ${job.get('salary_max', 0):,.0f}"
                st.write(f"**Salary:** {salary}")

            if job.get("url"):
                st.markdown(f"[View on Adzuna]({job['url']})")

            col_save, col_apply, col_ignore, col_gen = st.columns(4)
            job_id = job["id"]

            if col_save.button("Save", key=f"save_{job_id}"):
                r_save = _api("POST", f"/applications/{job_id}/save")
                if r_save and r_save.status_code == 200:
                    st.toast("Saved to your list!")

            if col_apply.button("Apply", key=f"apply_{job_id}"):
                r_apply = _api("POST", f"/applications/{job_id}/apply")
                if r_apply and r_apply.status_code == 200:
                    st.toast("Marked as applied!")

            if col_ignore.button("Ignore", key=f"ignore_{job_id}"):
                _api("POST", f"/applications/{job_id}/ignore")
                st.toast("Job ignored and removed.")
                st.rerun()

            if col_gen.button("Generate Package", key=f"gen_{job_id}", type="primary"):
                with st.spinner("Generating resume, cover letter, and interview prep..."):
                    r2 = _api("POST", f"/applications/{job_id}/generate", timeout=600)
                if r2 and r2.status_code == 200:
                    result = r2.json()
                    st.success(
                        f"Package generated! Email {'sent' if result.get('notification_sent') else 'pending'}."
                    )
                    if result.get("validation_flags"):
                        st.warning(f"Validation flags resolved: {', '.join(result['validation_flags'])}")
                    # Mark docs as available for this job
                    st.session_state[f"docs_ready_{job_id}"] = True
                elif r2:
                    st.error(_error_msg(r2, "Generation failed"))

            # Show generated docs only if already generated (avoids 26 API calls on page load)
            if st.session_state.get(f"docs_ready_{job_id}"):
                r_docs = _api("GET", f"/applications/{job_id}/docs")
                if r_docs and r_docs.status_code == 200:
                    docs = r_docs.json()
                    if docs:
                        st.markdown("---")
                        doc_tabs = st.tabs([d["type"].replace("_", " ").title() for d in docs])
                    for tab, doc in zip(doc_tabs, docs):
                        with tab:
                            if doc["type"] == "interview_prep":
                                try:
                                    data = json.loads(doc["content"])
                                    st.subheader("Technical Questions")
                                    for q in data.get("technical_questions", []):
                                        st.write(f"**Q:** {q['question']}")
                                        if q.get("guidance"):
                                            st.caption(f"Hint: {q['guidance']}")
                                    st.subheader("Behavioural Questions")
                                    for q in data.get("behavioural_questions", []):
                                        st.write(f"**Q:** {q['question']}")
                                    st.subheader("Project Questions")
                                    for q in data.get("project_questions", []):
                                        st.write(f"**Q:** {q['question']}")
                                    if data.get("weak_areas"):
                                        st.subheader("Weak Areas")
                                        st.write(", ".join(data["weak_areas"]))
                                except Exception:
                                    st.text_area("Document content", value=doc["content"], height=400, label_visibility="collapsed")
                            else:
                                st.text_area("Document content", value=doc["content"], height=500, label_visibility="collapsed")
                                # PDF download button
                                pdf_r = _api("GET", f"/applications/{job_id}/docs/{doc['type']}/pdf", timeout=30)
                                if pdf_r and pdf_r.status_code == 200:
                                    st.download_button(
                                        label=f"Download {doc['type'].replace('_', ' ').title()} PDF",
                                        data=pdf_r.content,
                                        file_name=f"{doc['type']}_{job_id[:8]}.pdf",
                                        mime="application/pdf",
                                    )


def page_docs(job_id: str = None):
    st.header("Generated Documents")

    if not job_id:
        st.info("Select a job from the Jobs page and click 'Generate Package' to see documents here.")
        return

    r = _api("GET", f"/applications/{job_id}/docs")
    if not r or r.status_code != 200:
        st.info("No documents generated for this job yet.")
        return

    docs = r.json()
    tabs = st.tabs([d["type"].replace("_", " ").title() for d in docs])

    for tab, doc in zip(tabs, docs):
        with tab:
            if doc["type"] == "interview_prep":
                data = json.loads(doc["content"])
                st.subheader("Technical Questions")
                for q in data.get("technical_questions", []):
                    st.write(f"**Q:** {q['question']}")
                    if q.get("guidance"):
                        st.caption(f"Hint: {q['guidance']}")

                st.subheader("Behavioural Questions")
                for q in data.get("behavioural_questions", []):
                    st.write(f"**Q:** {q['question']}")

                st.subheader("Project Questions")
                for q in data.get("project_questions", []):
                    st.write(f"**Q:** {q['question']}")

                if data.get("weak_areas"):
                    st.subheader("Weak Areas to Prepare")
                    st.write(", ".join(data["weak_areas"]))
            else:
                st.text_area("Document content", value=doc["content"], height=500, label_visibility="collapsed")

            if doc.get("validation_flags_json"):
                flags = json.loads(doc["validation_flags_json"])
                if flags:
                    st.warning(f"Validation flags resolved during generation: {', '.join(flags)}")


def page_career_coach():
    st.header("Career Coach")
    st.caption("Personalised learning roadmap from aggregated job market data.")

    r = _api("GET", "/career-coach")
    if not r or r.status_code != 200:
        if r and r.status_code == 404:
            st.info(
                "No career coach analysis yet. Upload your resume and the system will analyse "
                "your top matched jobs in the next discovery cycle."
            )
        return

    data = r.json()

    st.metric("Jobs Analysed", data.get("top_jobs_analysed", 0))
    st.write(data.get("summary", ""))

    st.subheader("Skill Gaps Across Your Top Jobs")
    gaps = data.get("skill_gaps", [])
    if gaps:
        import pandas as pd
        df = pd.DataFrame(gaps)
        st.bar_chart(df.set_index("skill")["frequency"])
        st.dataframe(df, width="stretch")

    st.subheader("Learning Roadmap")
    for i, item in enumerate(data.get("learning_roadmap", []), 1):
        with st.expander(
            f"{i}. {item['skill']} — {item['learning_weeks']} week(s) | "
            f"Unlocks {item['jobs_unlocked_pct']}% of top jobs"
        ):
            for resource in item.get("suggested_resources", []):
                st.write(f"- {resource}")


def page_agent_logs():
    st.header("Agent Observability")
    st.caption("Full audit trail of every agent run — inputs, outputs, duration, token usage.")

    r = _api("GET", "/agent-logs")
    if not r or r.status_code != 200:
        st.info("No agent logs yet.")
        return

    logs = r.json()
    if not logs:
        st.info("No agent runs recorded yet.")
        return

    import pandas as pd
    df = pd.DataFrame(logs)
    df["created_at"] = pd.to_datetime(df["created_at"]).dt.strftime("%Y-%m-%d %H:%M:%S")
    df["duration_s"] = (df["duration_ms"] / 1000).round(2)

    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Agent Runs", len(df))
    col2.metric("Total Tokens Used", f"{df['token_count'].sum():,}")
    col3.metric("Avg Duration", f"{df['duration_s'].mean():.1f}s")
    col4.metric("Success Rate", f"{(df['status']=='success').mean()*100:.0f}%")

    st.divider()

    # Filter by agent
    agents = ["All"] + sorted(df["agent_name"].unique().tolist())
    selected = st.selectbox("Filter by agent", agents)
    if selected != "All":
        df = df[df["agent_name"] == selected]

    # Display table
    st.dataframe(
        df[["created_at", "agent_name", "duration_s", "token_count", "status", "input_summary", "output_summary"]]
        .rename(columns={
            "created_at": "Time",
            "agent_name": "Agent",
            "duration_s": "Duration (s)",
            "token_count": "Tokens",
            "status": "Status",
            "input_summary": "Input",
            "output_summary": "Output",
        }),
        width="stretch",
        height=500,
    )


# ── Sidebar + routing ────────────────────────────────────────────────────────

def main():
    if not _is_logged_in():
        page_login()
        return

    with st.sidebar:
        st.title("CareerCopilot")
        st.caption(st.session_state.get("email", ""))
        st.divider()

        page = st.radio(
            "Navigate",
            ["Upload Resume", "Matched Jobs", "Career Coach", "Agent Logs"],
            label_visibility="collapsed",
        )

        st.divider()
        if st.button("Logout", width="stretch"):
            _clear_session()
            st.rerun()

    if page == "Upload Resume":
        page_upload()
    elif page == "Matched Jobs":
        page_jobs()
    elif page == "Career Coach":
        page_career_coach()
    elif page == "Agent Logs":
        page_agent_logs()


if __name__ == "__main__":
    main()
