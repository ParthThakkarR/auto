"""Playwright-based job application submitter."""

from __future__ import annotations

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

class ApplicationSubmitter:
    """Automates form filling and submission using Playwright."""

    def __init__(self, test_mode: bool = True):
        self.test_mode = test_mode

    async def submit_greenhouse(
        self,
        application_url: str,
        first_name: str,
        last_name: str,
        email: str,
        phone: str,
        resume_pdf_path: str,
        linkedin_url: str = ""
    ) -> dict:
        """
        Navigates to a Greenhouse application URL and submits the form.
        """
        logger.info("playwright_submission_started", url=application_url, test_mode=self.test_mode)
        
        async with async_playwright() as p:
            # Run in headless=False for testing so user can watch it
            browser = await p.chromium.launch(headless=not self.test_mode, slow_mo=50)
            context = await browser.new_context()
            page = await context.new_page()

            try:
                # 1. Navigate to the job board
                await page.goto(application_url, wait_until="networkidle")
                
                # Click "Apply" button if it exists (sometimes it scrolls down to the form)
                apply_button = page.locator('button:has-text("Apply"), a:has-text("Apply")')
                if await apply_button.count() > 0:
                    await apply_button.first.click()
                    await page.wait_for_timeout(1000)

                # Wait for the main form to be visible (Greenhouse usually uses id="application")
                await page.wait_for_selector('form#application, form', timeout=10000)

                # 2. Fill basic information
                await page.fill('input[id="first_name"], input[name*="first_name"]', first_name)
                await page.fill('input[id="last_name"], input[name*="last_name"]', last_name)
                await page.fill('input[id="email"], input[name*="email"]', email)
                await page.fill('input[id="phone"], input[name*="phone"]', phone)

                # 3. Upload Resume
                # Greenhouse usually has a file input inside #resume_fieldset
                resume_input = page.locator('input[type="file"]')
                if await resume_input.count() > 0:
                    await resume_input.set_input_files(resume_pdf_path)
                else:
                    logger.warning("playwright_resume_upload_field_not_found")
                    # Try fallback button click logic if necessary, but direct set_input_files usually works on hidden inputs

                # 4. Try to find LinkedIn URL field (Greenhouse has custom questions, we try to match label)
                linkedin_labels = ["linkedin", "linked in", "linkedin profile"]
                for label_text in linkedin_labels:
                    # Playwright's :has-text("text") is case-insensitive by default.
                    linkedin_input = page.locator(f'input[type="text"]:has-text("{label_text}")')
                    # Fallback: look for inputs near a label containing LinkedIn
                    label_el = page.locator(f'label:has-text("{label_text}")')
                    if await label_el.count() > 0:
                        input_id = await label_el.first.get_attribute("for")
                        if input_id:
                            await page.fill(f'input[id="{input_id}"]', linkedin_url)
                            break

                # 5. Submit Application
                if self.test_mode:
                    logger.info("playwright_test_mode_active", msg="Skipping final submit button click.")
                    await asyncio.sleep(5)  # Keep window open for 5 seconds to inspect
                    return {"status": "test_success", "message": "Form filled successfully (Submit skipped)."}
                else:
                    await page.click('input[type="submit"][id="submit_app"]')
                    # Wait for confirmation page
                    await page.wait_for_url("**/confirmation**", timeout=15000)
                    logger.info("playwright_submission_successful", url=application_url)
                    return {"status": "success", "message": "Application submitted successfully."}

            except Exception as e:
                logger.error("playwright_submission_failed", error=str(e), url=application_url)
                # Take a screenshot for debugging
                debug_dir = Path("output/debug")
                debug_dir.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=str(debug_dir / "submission_failed.png"))
                return {"status": "error", "error": str(e)}
            finally:
                await browser.close()
