import os
import ssl
import time
import random
import smtplib
from email.message import EmailMessage
from datetime import datetime

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="Gmail Bulk Sender", layout="wide")

REQUIRED_COLS = ["email", "company_name", "owner_name"]
LOG_FILE = "sent_log.csv"

TXT_TEMPLATE_PATH = "email_template.txt"
HTML_TEMPLATE_PATH = "email_template.html"


def load_template(path: str) -> str:
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing template file: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def normalize_email(s: str) -> str:
    return str(s).strip().lower()


def ensure_log_exists():
    if not os.path.exists(LOG_FILE):
        df = pd.DataFrame(columns=["timestamp", "email", "company_name", "owner_name", "status", "error"])
        df.to_csv(LOG_FILE, index=False, encoding="utf-8")


def read_log() -> pd.DataFrame:
    ensure_log_exists()
    try:
        return pd.read_csv(LOG_FILE)
    except Exception:
        return pd.DataFrame(columns=["timestamp", "email", "company_name", "owner_name", "status", "error"])


def append_log(email: str, company_name: str, owner_name: str, status: str, error: str = ""):
    ensure_log_exists()
    row = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "email": email,
        "company_name": company_name,
        "owner_name": owner_name,
        "status": status,
        "error": error,
    }
    pd.DataFrame([row]).to_csv(LOG_FILE, mode="a", header=False, index=False, encoding="utf-8")


def clear_log():
    df = pd.DataFrame(columns=["timestamp", "email", "company_name", "owner_name", "status", "error"])
    df.to_csv(LOG_FILE, index=False, encoding="utf-8")


def trim_log(max_rows: int = 10000):
    """Keep only the last max_rows entries."""
    ensure_log_exists()
    df = read_log()
    if len(df) > max_rows:
        df.tail(max_rows).to_csv(LOG_FILE, index=False, encoding="utf-8")


def send_one_email(
    smtp: smtplib.SMTP_SSL,
    gmail_user: str,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str,
):
    msg = EmailMessage()
    msg["From"] = gmail_user
    msg["To"] = to_email
    msg["Subject"] = subject

    # Plain text fallback
    msg.set_content(body_text)

    # Styled HTML version
    msg.add_alternative(body_html, subtype="html")

    smtp.send_message(msg)


def validate_df(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower() for c in df.columns]

    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Required: {REQUIRED_COLS}")

    df = df.copy()
    df["email"] = df["email"].apply(normalize_email)
    df["company_name"] = df["company_name"].astype(str).str.strip()
    df["owner_name"] = df["owner_name"].astype(str).str.strip()

    df = df[df["email"].str.len() > 5].reset_index(drop=True)
    return df


st.title("📧 Gmail Bulk Sender (Local)")

with st.sidebar:
    st.header("⚙️ Settings")

    gmail_user = st.text_input("Gmail username", value=os.getenv("GMAIL_USER", ""))
    gmail_app_password = st.text_input("Gmail App Password", value=os.getenv("GMAIL_APP_PASSWORD", ""), type="password")
    sender_name = st.text_input("Sender name", value=os.getenv("SENDER_NAME", ""))
    email_subject = st.text_input(
        "Email subject",
        value=os.getenv("EMAIL_SUBJECT", "Let’s Reconnect and Achieve Quality Excellence!"),
    )

    st.divider()
    st.subheader("⏱️ Delay between emails")
    min_delay = st.number_input("Min delay (seconds)", min_value=5, max_value=120, value=20, step=1)
    max_delay = st.number_input("Max delay (seconds)", min_value=5, max_value=180, value=30, step=1)

    stop_after_failures = st.number_input("Stop if failures reach", min_value=1, max_value=50, value=5, step=1)

    st.divider()
    skip_sent = st.checkbox("Skip emails already marked as SENT in log", value=True)

    st.divider()
    st.subheader("🧾 Log management")
    max_log_rows = st.number_input("Keep last N log rows", min_value=500, max_value=200000, value=10000, step=500)

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Trim log now"):
            trim_log(int(max_log_rows))
            st.success("Log trimmed.")
    with col_b:
        if st.button("Clear log"):
            clear_log()
            st.success("Log cleared (duplicate-skip history reset).")

st.write("Upload an Excel/CSV with columns:", ", ".join([f"`{c}`" for c in REQUIRED_COLS]))

uploaded = st.file_uploader("Upload file", type=["csv", "xlsx"])

# Load templates (txt + html)
try:
    txt_template = load_template(TXT_TEMPLATE_PATH)
    html_template = load_template(HTML_TEMPLATE_PATH)
except Exception as e:
    st.error(str(e))
    st.stop()

log_df = read_log()
sent_emails = set(log_df.loc[log_df["status"] == "SENT", "email"].astype(str).str.lower())

if uploaded:
    try:
        if uploaded.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded)
        else:
            df = pd.read_excel(uploaded)

        df = validate_df(df)

        if skip_sent:
            df = df[~df["email"].isin(sent_emails)].reset_index(drop=True)

        st.success(f"Loaded {len(df)} rows.")
        st.dataframe(df, use_container_width=True, height=380)

        st.subheader("✅ Select recipients")
        indices = list(range(len(df)))
        selected_indices = st.multiselect(
            "Select row indexes",
            indices,
            default=indices[: min(10, len(indices))],
        )
        selected_df = df.iloc[selected_indices].reset_index(drop=True) if selected_indices else df.iloc[0:0]

        st.subheader("👀 Preview (first selected row)")
        if len(selected_df) > 0:
            r0 = selected_df.iloc[0].to_dict()

            preview_txt = txt_template.format(
                company_name=r0["company_name"],
                owner_name=r0["owner_name"],
                sender_name=sender_name,
            )
            preview_html = html_template.format(
                company_name=r0["company_name"],
                owner_name=r0["owner_name"],
                sender_name=sender_name,
            )

            st.text_area("Plain text preview", value=preview_txt, height=220)
            st.markdown("**HTML preview (rendered):**", help="This is how Gmail will display it.")
            st.components.v1.html(preview_html, height=520, scrolling=True)

        st.subheader("🚀 Send")
        col1, col2 = st.columns([1, 2])
        with col1:
            start_send = st.button("Send Selected", type="primary", disabled=(len(selected_df) == 0))
        with col2:
            st.warning("This sends real emails. Test with 1–2 rows first.")

        if start_send:
            if not gmail_user or not gmail_app_password:
                st.error("Provide Gmail username + App Password in sidebar.")
                st.stop()
            if min_delay > max_delay:
                st.error("Min delay cannot be greater than max delay.")
                st.stop()

            failures = 0
            total = len(selected_df)

            progress = st.progress(0, text="Starting...")
            status_box = st.empty()

            context = ssl.create_default_context()

            try:
                with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as smtp:
                    smtp.login(gmail_user, gmail_app_password)

                    for i, row in selected_df.iterrows():
                        to_email = normalize_email(row["email"])
                        company_name = str(row["company_name"]).strip()
                        owner_name = str(row["owner_name"]).strip()

                        body_txt = txt_template.format(
                            company_name=company_name,
                            owner_name=owner_name,
                            sender_name=sender_name,
                        )
                        body_html = html_template.format(
                            company_name=company_name,
                            owner_name=owner_name,
                            sender_name=sender_name,
                        )

                        try:
                            send_one_email(
                                smtp=smtp,
                                gmail_user=gmail_user,
                                to_email=to_email,
                                subject=email_subject,
                                body_text=body_txt,
                                body_html=body_html,
                            )
                            append_log(to_email, company_name, owner_name, "SENT", "")
                            status_box.success(f"✅ Sent to {to_email}")
                        except Exception as e:
                            failures += 1
                            append_log(to_email, company_name, owner_name, "FAILED", str(e))
                            status_box.error(f"❌ Failed for {to_email}: {e}")

                        sent_count = i + 1
                        progress_value = min(1.0, (sent_count / total))
                        progress.progress(progress_value, text=f"Progress: {sent_count}/{total} | Failures: {failures}")

                        if failures >= int(stop_after_failures):
                            st.error(f"Stopped: failures reached {failures}. Check list / throttling.")
                            break

                        # ONLY per-email delay (NO batch pause)
                        if sent_count < total:
                            delay = random.randint(int(min_delay), int(max_delay))
                            time.sleep(delay)

                # Auto-trim log so it never grows forever
                trim_log(int(max_log_rows))

                st.success("Done. Check sent_log.csv for results.")
            except smtplib.SMTPAuthenticationError:
                st.error(
                    "Authentication failed. Use Gmail App Password (requires 2-step verification). "
                    "Normal Gmail password will NOT work."
                )
            except Exception as e:
                st.error(f"Unexpected error: {e}")

        st.subheader("📄 Send Log")
        st.dataframe(read_log().tail(200), use_container_width=True, height=280)

    except Exception as e:
        st.error(str(e))