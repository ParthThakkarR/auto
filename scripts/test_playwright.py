"""Test script to verify Playwright Auto-Submitter on a sample Greenhouse job."""

import asyncio
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.application_submitter import ApplicationSubmitter
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

async def test_greenhouse_submission():
    print("==================================================")
    print("   🤖 AutoApply Playwright Submitter Test 🤖")
    print("==================================================")
    print("\n⚠️ NOTE: You must have run 'playwright install' before this will work.")
    print("\nThis test will open a real Chromium browser window so you can watch.")
    print("It runs in TEST MODE = True, so it will NOT actually click submit.\n")
    
    # We need a real Greenhouse URL to test against. 
    # Usually we can find an open OpenAI or Stripe job.
    # We will use a dummy test URL if none is provided, but it's best to supply a real one.
    test_url = input("Enter a Greenhouse job application URL (or press enter for a random one): ").strip()
    if not test_url:
        # Fallback to a known active Anthropic job board URL
        test_url = "https://job-boards.greenhouse.io/anthropic/jobs/4461450008"
        print(f"Using default URL: {test_url}")

    # Create dummy resume
    os.makedirs("output", exist_ok=True)
    resume_path = "output/test_resume.pdf"
    with open(resume_path, "w") as f:
        f.write("This is a test PDF.")

    submitter = ApplicationSubmitter(test_mode=True)
    
    print("\n🚀 Launching Playwright...")
    try:
        result = await submitter.submit_greenhouse(
            application_url=test_url,
            first_name="Test",
            last_name="User",
            email="test@example.com",
            phone="555-0199",
            resume_pdf_path=resume_path,
            linkedin_url="https://linkedin.com/in/testuser"
        )
        print("\n✅ Result:", result)
    except Exception as e:
        print(f"\n❌ Failed: {e}")
        print("\nIf you got an 'Executable doesn't exist' error, open a terminal and run:")
        print("  playwright install")

if __name__ == "__main__":
    asyncio.run(test_greenhouse_submission())
