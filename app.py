import streamlit as st
import pandas as pd
import os
from datetime import datetime
from playwright.sync_api import sync_playwright

st.set_page_config(
    page_title="Sawtooth Survey QC Automation",
    layout="wide"
)

st.title("🧪 Sawtooth Survey Link QC Automation")
st.markdown(
    "Automated quality checks for Sawtooth survey links "
    "(screener, routing, mandatory checks, termination)."
)

survey_url = st.text_input("🔗 Enter Sawtooth Survey Link")
device = st.selectbox("📱 Select Device", ["Desktop", "Mobile"])
test_case_file = st.file_uploader("📄 Upload Test Case Excel", type=["xlsx"])

if st.button("▶ Run QC"):

    if not survey_url or not test_case_file:
        st.error("Please enter survey link and upload test case file.")
        st.stop()

    os.makedirs("reports/screenshots", exist_ok=True)
    df = pd.read_excel(test_case_file)
    results = []

    with st.spinner("Running automated QC..."):

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 375, "height": 667} if device == "Mobile" else None
            )
            page = context.new_page()

            for _, row in df.iterrows():
                status = "PASS"
                reason = ""

                try:
                    page.goto(survey_url, timeout=15000)

                    q_type = row["Question_Type"]
                    value = str(row["Input_Value"])

                    # Sawtooth input handling
                    if q_type == "Single":
                        page.check(f"input[value='{value}']")
                    elif q_type == "Multi":
                        for v in value.split(","):
                            page.check(f"input[value='{v.strip()}']")
                    elif q_type == "Numeric":
                        page.fill("input[type='text'], input[type='number']", value)
                    elif q_type == "OE":
                        page.fill("textarea", value)

                    page.click("text=Next")
                    page.wait_for_timeout(2000)

                    # Termination check
                    if row["Expected_Term"] == "Yes":
                        page_text = page.content().lower()
                        if not any(x in page_text for x in ["thank", "not eligible", "screened"]):
                            status = "FAIL"
                            reason = "Expected termination not triggered"

                    # Next question check
                    if row["Expected_Next_Q"] != "TERM":
                        if row["Expected_Next_Q"] not in page.content():
                            status = "FAIL"
                            reason = f"Expected {row['Expected_Next_Q']} not found"

                except Exception as e:
                    status = "FAIL"
                    reason = str(e)

                screenshot_path = f"reports/screenshots/{row['Test_ID']}.png"
                page.screenshot(path=screenshot_path)

                results.append({
                    "Test_ID": row["Test_ID"],
                    "Question_ID": row["Question_ID"],
                    "Status": status,
                    "Reason": reason,
                    "Screenshot": screenshot_path,
                    "Timestamp": datetime.now()
                })

            browser.close()

    result_df = pd.DataFrame(results)
    report_path = "reports/Sawtooth_QC_Report.xlsx"
    result_df.to_excel(report_path, index=False)

    st.success("QC completed successfully")
    st.dataframe(result_df, use_container_width=True)

    with open(report_path, "rb") as f:
        st.download_button(
            "⬇ Download QC Report",
            data=f,
            file_name="Sawtooth_QC_Report.xlsx"
        )
