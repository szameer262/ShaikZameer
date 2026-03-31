import os
import asyncio
import logging
import pandas as pd
from email.message import EmailMessage
import smtplib
from dotenv import load_dotenv
from playwright.async_api import async_playwright

# Load environment
load_dotenv()

EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_PASS = os.getenv("EMAIL_PASS")
EMAIL_RECEIVER = os.getenv("EMAIL_RECEIVER")

FILE_PATH = "option1_job_links.xlsx"
OUTPUT_DIR = "screenshots"

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


class JobScreenshotAgent:

    def __init__(self, file_path):
        self.file_path = file_path
        self.urls = []
        self.results = []

    def load_urls(self):
        logging.info("Loading URLs from Excel")
        df = pd.read_excel(self.file_path)
        self.urls = df["URL"].dropna().tolist()

    async def capture_single(self, browser, url, index):
        page = await browser.new_page()

        for attempt in range(2):  # retry logic
            try:
                logging.info(f"Opening: {url}")

                await page.goto(url, timeout=60000)

                path = f"{OUTPUT_DIR}/job_{index+1}.png"
                await page.screenshot(path=path, full_page=True)

                logging.info(f"Saved screenshot: {path}")

                return {
                    "url": url,
                    "status": "success",
                    "file": path
                }

            except Exception as e:
                if attempt == 1:
                    logging.error(f"Failed: {url}")
                    return {
                        "url": url,
                        "status": "failed",
                        "error": str(e)
                    }

    async def capture_all(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)

            tasks = [
                self.capture_single(browser, url, i)
                for i, url in enumerate(self.urls)
            ]

            self.results = await asyncio.gather(*tasks)

            await browser.close()

    def send_email(self):
        logging.info("Preparing email report")

        msg = EmailMessage()
        msg["Subject"] = "Job Screenshot Agent Report"
        msg["From"] = EMAIL_USER
        msg["To"] = EMAIL_RECEIVER

        success = sum(r["status"] == "success" for r in self.results)
        failed = sum(r["status"] == "failed" for r in self.results)

        body = f"""
Job Screenshot Agent Results

Total Jobs: {len(self.results)}
Successful: {success}
Failed: {failed}

Details:
"""

        for r in self.results:
            if r["status"] == "success":
                body += f"\nSUCCESS: {r['url']}"
            else:
                body += f"\nFAILED: {r['url']}\nReason: {r['error']}\n"

        msg.set_content(body)

        # Attach screenshots
        for r in self.results:
            if r["status"] == "success":
                with open(r["file"], "rb") as f:
                    msg.add_attachment(
                        f.read(),
                        maintype="image",
                        subtype="png",
                        filename=os.path.basename(r["file"])
                    )

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(EMAIL_USER, EMAIL_PASS)
            smtp.send_message(msg)

        logging.info("Email sent successfully")


async def main():
    agent = JobScreenshotAgent(FILE_PATH)

    agent.load_urls()
    await agent.capture_all()
    agent.send_email()

    logging.info("Agent finished successfully")


if __name__ == "__main__":
    asyncio.run(main())
