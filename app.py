import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, timedelta
import time
import matplotlib.pyplot as plt
import numpy as np

# ----------------- App Setup -----------------
st.set_page_config(page_title="Smart Community Solver", page_icon="🌍", layout="wide")

# ----------------- CATEGORY ICONS & NEXT_STEPS -----------------
CATEGORY_ICONS = {"Sanitation": "🗑", "Water": "🚰", "Electricity": "💡", "Traffic": "🚦", "Other": "📌"}
NEXT_STEPS = {
    "Pending": "⏳ Awaiting assignment to the concerned department.",
    "In Progress": "👷 Workers are scheduled to visit the site soon.",
    "Escalated": "📢 Escalated to higher authorities for urgent action.",
    "Resolved": "✅ Issue has been cleared. No further action required."
}

# ----------------- Ticket ID Generator -----------------
def generate_ticket_id():
    today = datetime.now().strftime("%Y%m%d")
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM tickets")
        cnt = cursor.fetchone()[0] or 0
    except:
        cnt = 0
    counter = cnt + 1
    return f"TKT-{today}-{counter:03d}"

# ----------------- Custom CSS -----------------
st.markdown("""
    <style>
        body { background-color: #e9f0f7; }
        section[data-testid="stSidebar"] { background: linear-gradient(180deg, #4e54c8 0%, #8f94fb 100%); color: white; }
        div.stButton > button { border-radius: 10px; background: linear-gradient(to right, #6A5ACD, #836FFF); color: white; font-weight: bold; border: none; transition: 0.3s; }
        div.stButton > button:hover { background: linear-gradient(to right, #483D8B, #6A5ACD); }
        .issue-card { background-color: white; padding: 15px; border-radius: 12px; border: 1px solid #d1d9e6; box-shadow: 0px 3px 12px rgba(0,0,0,0.12); margin-bottom: 15px; transition: 0.2s ease-in-out; color: #222; }
        .issue-card h4 { color: #111; font-weight: 700; }
        .issue-card p, .issue-card b { color: #333; font-size: 15px; }
        .issue-card:hover { transform: scale(1.01); box-shadow: 0px 6px 16px rgba(0,0,0,0.2); }
        .badge { padding: 4px 8px; border-radius: 8px; color: white; font-weight: bold; font-size: 0.85rem; }
        .high { background-color: #ff4d4d; }
        .medium { background-color: #ffcc00; color: black; }
        .low { background-color: #2ecc71; }
        .status-pending { background-color: #ff4d4d; }
        .status-progress { background-color: #ff9800; }
        .status-escalated { background-color: #ff5722; }
        .status-resolved { background-color: #2ecc71; }
    </style>
""", unsafe_allow_html=True)

# ----------------- Header -----------------
st.markdown("<h1 style='text-align:center;'>🌍 Smart Community Problem-Solver</h1>", unsafe_allow_html=True)
st.markdown("<h4 style='text-align:center;'>🤝 Collaborative Civic AI for Smarter Communities</h4>", unsafe_allow_html=True)

# ----------------- SQLite DB Setup -----------------
DB_FILE = "community_solver.db"
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    issue TEXT,
    category TEXT,
    urgency TEXT,
    location TEXT,
    status TEXT,
    created_at TEXT,
    resolved_at TEXT
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT,
    timestamp TEXT,
    message TEXT
)
""")
conn.commit()

# ----------------- Helper DB Functions -----------------
def insert_ticket_db(ticket):
    cursor.execute(
        "INSERT OR REPLACE INTO tickets (ticket_id, issue, category, urgency, location, status, created_at, resolved_at) VALUES (?,?,?,?,?,?,?,?)",
        (ticket["ticket_id"], ticket["issue"], ticket["category"], ticket["urgency"], ticket["location"], ticket["status"], ticket["time"], None)
    )
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute("INSERT INTO logs (ticket_id, timestamp, message) VALUES (?,?,?)",
                   (ticket["ticket_id"], ts, f"Ticket created with urgency {ticket['urgency']}."))
    cursor.execute("INSERT INTO logs (ticket_id, timestamp, message) VALUES (?,?,?)",
                   (ticket["ticket_id"], ts, f"✅ Your ticket has been submitted. Next step: {NEXT_STEPS[ticket['status']]}"))
    conn.commit()

def get_tickets_from_db():
    rows = cursor.execute("SELECT ticket_id, issue, category, urgency, location, status, created_at, resolved_at FROM tickets ORDER BY created_at").fetchall()
    if not rows:
        return pd.DataFrame(columns=["ticket_id","issue","category","urgency","location","status","time","resolved_at"])
    df = pd.DataFrame(rows, columns=["ticket_id","issue","category","urgency","location","status","time","resolved_at"])
    return df

def get_logs_from_db(ticket_id=None, limit=50):
    if ticket_id:
        rows = cursor.execute("SELECT timestamp, message FROM logs WHERE ticket_id=? ORDER BY timestamp DESC LIMIT ?", (ticket_id, limit)).fetchall()
    else:
        rows = cursor.execute("SELECT ticket_id, timestamp, message FROM logs ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
    if not rows:
        if ticket_id:
            return pd.DataFrame(columns=["timestamp","message"])
        else:
            return pd.DataFrame(columns=["ticket_id","timestamp","message"])
    if ticket_id:
        return pd.DataFrame(rows, columns=["timestamp","message"])
    else:
        return pd.DataFrame(rows, columns=["ticket_id","timestamp","message"])

def add_log_db(ticket_id, message):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute("INSERT INTO logs (ticket_id, timestamp, message) VALUES (?,?,?)", (ticket_id, ts, message))
    conn.commit()

def check_duplicate_db(issue, location):
    r = cursor.execute("SELECT ticket_id FROM tickets WHERE issue=? AND location=? AND status!='Resolved' LIMIT 1", (issue, location)).fetchone()
    return r[0] if r else None

def update_status_db(ticket_id, new_status):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    resolved_at = ts if new_status == "Resolved" else None
    cursor.execute("UPDATE tickets SET status=?, resolved_at=? WHERE ticket_id=?", (new_status, resolved_at, ticket_id))
    add_log_db(ticket_id, f"Status changed to {new_status}. Next: {NEXT_STEPS.get(new_status,'')}")
    conn.commit()

def auto_escalate_db():
    cutoff = datetime.now() - timedelta(hours=48)
    rows = cursor.execute("SELECT ticket_id, created_at FROM tickets WHERE status='Pending'").fetchall()
    for ticket_id, created_at in rows:
        if not created_at:
            continue
        try:
            created_dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M")
        except:
            try:
                created_dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
            except:
                continue
        if created_dt < cutoff:
            update_status_db(ticket_id, "Escalated")
            add_log_db(ticket_id, "⚠ Your issue was escalated after 48 hours of no action (auto-escalation).")

# ----------------- Session State Default Reports -----------------
if "reports" not in st.session_state:
    st.session_state["reports"] = [
        {"ticket_id": "TKT-20250916-001", "issue": "Garbage overflow", "category": "Sanitation", "location": "Main Street", "urgency": "High", "status": "Pending", "time": "2025-09-16 10:30"},
        {"ticket_id": "TKT-20250916-002", "issue": "Water supply cut", "category": "Water", "location": "Lakeview Colony", "urgency": "Medium", "status": "In Progress", "time": "2025-09-16 08:10"},
        {"ticket_id": "TKT-20250915-003", "issue": "Traffic jam", "category": "Traffic", "location": "MG Road", "urgency": "High", "status": "Escalated", "time": "2025-09-15 19:20"},
        {"ticket_id": "TKT-20250915-004", "issue": "Streetlight not working", "category": "Electricity", "location": "Park Avenue", "urgency": "Low", "status": "Resolved", "time": "2025-09-15 21:00"}
    ]

# Sync session_state reports into DB
for r in st.session_state["reports"]:
    exists = cursor.execute("SELECT 1 FROM tickets WHERE ticket_id=? LIMIT 1", (r["ticket_id"],)).fetchone()
    if not exists:
        ticket = {
            "ticket_id": r["ticket_id"],
            "issue": r["issue"],
            "category": r["category"],
            "urgency": r["urgency"],
            "location": r["location"],
            "status": r["status"],
            "time": r["time"]
        }
        insert_ticket_db(ticket)

# Auto-escalate on load
auto_escalate_db()

# Load canonical data
df_all = get_tickets_from_db()

# ----------------- Sidebar -----------------
st.sidebar.title("🏠 Navigation")
pages = ["📋 Report & Dashboard", "📊 Reports & Urgency", "📢 Issue Status & Next Steps"]
if "selected_page" not in st.session_state:
    st.session_state.selected_page = pages[0]
st.session_state.selected_page = st.sidebar.radio("Go to", pages, index=pages.index(st.session_state.selected_page))

st.sidebar.markdown("---")
st.sidebar.subheader("🔎 Filters")
df_all_disp = df_all.copy()
df_all_disp["location_masked"] = df_all_disp["location"].apply(lambda x: f"Near {str(x).split()[0]}" if pd.notna(x) and x!="" else "")
category_filter = st.sidebar.multiselect("Filter by Category", df_all_disp["category"].unique(), default=list(df_all_disp["category"].unique()))
urgency_filter = st.sidebar.multiselect("Filter by Urgency", df_all_disp["urgency"].unique(), default=list(df_all_disp["urgency"].unique()))
df = df_all_disp[df_all_disp["category"].isin(category_filter) & df_all_disp["urgency"].isin(urgency_filter)]

st.sidebar.markdown("---")
st.sidebar.subheader("💡 Quick Stats")
st.sidebar.metric("📋 Total Reports", len(df_all_disp))
st.sidebar.metric("⚠ High Urgency", (df_all_disp["urgency"] == "High").sum())
st.sidebar.metric("📍 Unique Locations", df_all_disp["location"].nunique())

# ----------------- Rest of your pages remain unchanged -----------------
# Page 1, Page 2, Page 3 code continues as in your original script
# ----------------- Page 1: Report & Dashboard -----------------
if st.session_state.selected_page == "📋 Report & Dashboard":
    st.markdown("### 📝 Report a New Problem")
    user_issue = st.text_area("🖊 Describe the problem:", placeholder="e.g. Overflowing garbage near my house")
    col1, col2 = st.columns(2)
    with col1:
        category = st.selectbox("🏷 Select Category", list(CATEGORY_ICONS.keys()))
    with col2:
        urgency = st.radio("⚡ Urgency", ["High","Medium","Low"], horizontal=True)
    location = st.text_input("📍 Enter Location", placeholder="e.g. Main Street")

    if st.button("🚀 Submit Report"):
        if user_issue and location:
            dup = check_duplicate_db(user_issue.strip(), location.strip())
            if dup:
                st.warning(f"⚠ Duplicate detected — ticket {dup} is still open.")
                add_log_db(dup, "Duplicate submission attempted.")
            else:
                ticket_id = f"TKT-{datetime.now().strftime('%Y%m%d')}-{len(df_all)+1:03d}"
                new_ticket = {"ticket_id":ticket_id,"issue":user_issue.strip(),"category":category,"urgency":urgency,"location":location.strip(),"status":"Pending","time":datetime.now().strftime("%Y-%m-%d %H:%M")}
                insert_ticket_db(new_ticket)
                st.success(f"✅ Report submitted! Ticket ID: {ticket_id}")
        else:
            st.warning("⚠ Provide both issue and location.")
# ----------------- Page 2: Reports & Urgency (Analytics using Matplotlib) -----------------
elif st.session_state.selected_page == "📊 Reports & Urgency":
    st.markdown("### 📊 Reports & Urgency Overview")

    # Use canonical df_all for analytics
    df_all = get_tickets_from_db()
    if df_all.empty:
        st.warning("⚠ No reports found.")
    else:
        st.subheader("🟢 Reports by Category")
        cat_counts = df_all["category"].value_counts()
        fig1, ax1 = plt.subplots(figsize=(6,3))
        ax1.bar(cat_counts.index, cat_counts.values)
        ax1.set_ylabel("Count")
        ax1.set_title("Reports by Category")
        plt.xticks(rotation=45)
        st.pyplot(fig1)

        st.subheader("⚡ Reports by Urgency")
        urg_counts = df_all["urgency"].value_counts()
        fig2, ax2 = plt.subplots(figsize=(6,3))
        ax2.bar(urg_counts.index, urg_counts.values)
        ax2.set_ylabel("Count")
        ax2.set_title("Reports by Urgency")
        st.pyplot(fig2)

        st.subheader("📅 Reports Over Time")
        df_all["date_only"] = df_all["time"].astype(str).str[:10]
        time_counts = df_all["date_only"].value_counts().sort_index()
        fig3, ax3 = plt.subplots(figsize=(8,3))
        ax3.plot(time_counts.index, time_counts.values, marker='o')
        ax3.set_xticklabels(time_counts.index, rotation=45)
        ax3.set_title("Reports Over Time")
        ax3.set_ylabel("Count")
        st.pyplot(fig3)

        st.subheader("🔥 Heatmap-like: Category × Urgency")
        heat = pd.crosstab(df_all["category"], df_all["urgency"]).reindex(index=df_all["category"].unique(), fill_value=0)
        # create heatmap via imshow
        fig4, ax4 = plt.subplots(figsize=(6,4))
        im = ax4.imshow(heat.values, cmap="Oranges")
        ax4.set_xticks(np.arange(len(heat.columns)))
        ax4.set_yticks(np.arange(len(heat.index)))
        ax4.set_xticklabels(heat.columns)
        ax4.set_yticklabels(heat.index)
        plt.setp(ax4.get_xticklabels(), rotation=45, ha="right")
        # annotate
        for i in range(len(heat.index)):
            for j in range(len(heat.columns)):
                ax4.text(j, i, heat.values[i, j], ha="center", va="center", color="black")
        ax4.set_title("Category × Urgency")
        st.pyplot(fig4)

        st.subheader("⏱ Average Resolution Time (hrs)")
        df_resolved = df_all[df_all["resolved_at"].notnull()].copy()
        if not df_resolved.empty:
            df_resolved["created_dt"] = pd.to_datetime(df_resolved["time"], errors="coerce")
            df_resolved["resolved_dt"] = pd.to_datetime(df_resolved["resolved_at"], errors="coerce")
            df_resolved["resolution_hours"] = (df_resolved["resolved_dt"] - df_resolved["created_dt"]).dt.total_seconds() / 3600
            st.metric("Average Resolution Time (hrs)", round(df_resolved["resolution_hours"].mean(),2))
        else:
            st.info("ℹ No resolved tickets to compute average resolution time yet.")

        st.subheader("📌 Issues by Location (top locations)")
        loc_counts = df_all.groupby("location").size().sort_values(ascending=False).head(20)
        fig5, ax5 = plt.subplots(figsize=(8,3))
        ax5.bar(loc_counts.index, loc_counts.values)
        ax5.set_xticklabels(loc_counts.index, rotation=45, ha="right")
        ax5.set_title("Issues by Location (top)")
        st.pyplot(fig5)

# ----------------- Page 3: Issue Status & Next Steps (citizen logs + masking) -----------------
elif st.session_state.selected_page == "📢 Issue Status & Next Steps":
    st.markdown("### 📢 Issue Status & Next Steps")

    df_all = get_tickets_from_db()
    if df_all.empty:
        st.warning("⚠ No reports available.")
    else:
        df_disp = df_all.copy()
        df_disp["location_masked"] = df_disp["location"].apply(lambda x: f"Near {str(x).split()[0]}" if pd.notna(x) and x!="" else "")
        for _, row in df_disp.iterrows():
            status_class = row['status'].replace(" ","")
            masked_loc = row.get("location_masked", row["location"])
            st.markdown(f"""
            <div class="issue-card">
                <b>🎟 Ticket:</b> {row['ticket_id']} <br>
                <h4>{CATEGORY_ICONS.get(row['category'],'📌')} {row['issue']}</h4>
                <p>📍 <b>{masked_loc}</b><br>
                🏷 <b>{row['category']}</b> | ⚡ <span class="badge {row['urgency'].lower()}">{row['urgency']}</span><br>
                ⏰ <b>{row['time']}</b></p>
                <p><b>Status:</b> <span class="badge status-{status_class}">{row['status']}</span></p>
                <p><b>Next Step:</b> {NEXT_STEPS.get(row['status'],'')}</p>
            </div>
            """, unsafe_allow_html=True)

            # show citizen-facing logs for this ticket
            logs = get_logs_from_db(row['ticket_id'], limit=10)
            if not logs.empty:
                st.markdown("📜 Recent Activity / Citizen Logs**")
                for _, lg in logs.iterrows():
                    st.info(f"{lg['timestamp']} — {lg['message']}")
            else:
                st.info("No logs yet for this ticket.")

# ----------------- End -----------------
# (DB connection left open for app lifetime; it will close when process ends)