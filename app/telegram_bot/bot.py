"""Telegram bot — daily digest, job commands, and file delivery.

Uses python-telegram-bot v20+ with JobQueue for scheduled notifications.
"""

from __future__ import annotations

import asyncio
from datetime import time, timezone, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application as TGApplication,
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

from app.config import Settings
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)


class TelegramBot:
    """Telegram bot for daily job digests and application management."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.app: TGApplication | None = None

    async def start(self) -> None:
        """Initialize and start the Telegram bot."""
        if not self.settings.TELEGRAM_BOT_TOKEN:
            logger.warning("telegram_bot_disabled", reason="No TELEGRAM_BOT_TOKEN set")
            return

        self.app = (
            ApplicationBuilder()
            .token(self.settings.TELEGRAM_BOT_TOKEN)
            .build()
        )

        # Register command handlers
        self.app.add_handler(CommandHandler("start", self._cmd_start))
        self.app.add_handler(CommandHandler("jobs", self._cmd_jobs))
        self.app.add_handler(CommandHandler("status", self._cmd_status))
        self.app.add_handler(CommandHandler("report", self._cmd_report))
        self.app.add_handler(CommandHandler("help", self._cmd_help))
        self.app.add_handler(CallbackQueryHandler(self._handle_callback))

        # Schedule daily digest
        tz = timezone(timedelta(hours=5, minutes=30))  # IST
        if self.app.job_queue:
            self.app.job_queue.run_daily(
                self._daily_digest,
                time(
                    hour=self.settings.DAILY_NOTIFICATION_HOUR,
                    minute=self.settings.DAILY_NOTIFICATION_MINUTE,
                    tzinfo=tz,
                ),
                name="daily_digest",
            )
            logger.info(
                "telegram_daily_digest_scheduled",
                hour=self.settings.DAILY_NOTIFICATION_HOUR,
                minute=self.settings.DAILY_NOTIFICATION_MINUTE,
            )

        # Start polling in background
        await self.app.initialize()
        await self.app.start()
        logger.info("telegram_bot_started")

    async def stop(self) -> None:
        """Stop the Telegram bot."""
        if self.app:
            await self.app.stop()
            await self.app.shutdown()
            logger.info("telegram_bot_stopped")

    async def send_message(self, text: str, parse_mode: str = "HTML") -> None:
        """Send a message to the configured chat."""
        if self.app and self.chat_id:
            await self.app.bot.send_message(
                chat_id=self.chat_id,
                text=text,
                parse_mode=parse_mode,
            )

    async def send_document(self, file_path: str, caption: str = "") -> None:
        """Send a file to the configured chat."""
        if self.app and self.chat_id:
            with open(file_path, "rb") as f:
                await self.app.bot.send_document(
                    chat_id=self.chat_id,
                    document=f,
                    caption=caption,
                )

    # ── Command Handlers ──────────────────────────────────────

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command."""
        await update.message.reply_text(
            "🚀 <b>AutoApply Bot</b>\n\n"
            "I'll send you daily job matches with tailored resumes, "
            "cover letters, and recruiter messages.\n\n"
            "<b>Commands:</b>\n"
            "/jobs — Today's top matches\n"
            "/status — Application tracker\n"
            "/report — Weekly career report\n"
            "/help — All commands",
            parse_mode="HTML",
        )

    async def _cmd_jobs(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /jobs command — show today's top matches."""
        # This will be connected to the actual DB in the main app
        await update.message.reply_text(
            "📋 <b>Top Job Matches</b>\n\n"
            "Run the scraper first to discover new jobs.\n"
            "Use the API: POST /api/v1/jobs/scrape",
            parse_mode="HTML",
        )

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /status command — show application stats."""
        await update.message.reply_text(
            "📊 <b>Application Status</b>\n\n"
            "Use the API: GET /api/v1/applications/stats",
            parse_mode="HTML",
        )

    async def _cmd_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /report command — trigger weekly report."""
        await update.message.reply_text(
            "📈 Generating weekly report...\n"
            "Use the API: POST /api/v1/analytics/report",
            parse_mode="HTML",
        )

    async def _cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command."""
        await update.message.reply_text(
            "📖 <b>AutoApply Commands</b>\n\n"
            "/start — Welcome message\n"
            "/jobs — Today's top job matches\n"
            "/status — Application pipeline stats\n"
            "/report — Generate weekly career report\n"
            "/help — This help message\n\n"
            "💡 I'll automatically send daily digests at 9 AM IST.",
            parse_mode="HTML",
        )

    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle inline button callbacks."""
        query = update.callback_query
        await query.answer()
        data = query.data

        if data.startswith("resume_"):
            job_id = data.replace("resume_", "")
            await query.edit_message_text(f"📄 Sending resume for job #{job_id}...")
        elif data.startswith("cover_"):
            job_id = data.replace("cover_", "")
            await query.edit_message_text(f"✉️ Sending cover letter for job #{job_id}...")
        elif data.startswith("msg_"):
            job_id = data.replace("msg_", "")
            await query.edit_message_text(f"💬 Sending recruiter message for job #{job_id}...")

    # ── Scheduled Jobs ────────────────────────────────────────

    async def _daily_digest(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Send daily job digest at 9 AM IST."""
        logger.info("daily_digest_triggered")
        # Placeholder — will be connected to the pipeline
        await context.bot.send_message(
            chat_id=self.chat_id,
            text="☀️ <b>Daily Job Digest</b>\n\nScanning for new matches...",
            parse_mode="HTML",
        )

    def format_job_card(self, job_data: dict) -> tuple[str, InlineKeyboardMarkup]:
        """Format a job as a rich Telegram card with action buttons."""
        job_id = job_data.get("id", 0)
        company = job_data.get("company", "Unknown")
        role = job_data.get("role", "Unknown")
        score = job_data.get("final_score", 0)
        priority = job_data.get("priority", "low")
        location = job_data.get("location", "Remote")
        url = job_data.get("application_url", "")

        priority_emoji = {"high": "🟢", "medium": "🟡", "low": "🔴"}.get(priority, "⚪")

        text = (
            f"{priority_emoji} <b>{company}</b>\n"
            f"📋 {role}\n"
            f"📍 {location}\n"
            f"📊 Match: <b>{score}%</b>\n"
            f"🔗 <a href=\"{url}\">Apply</a>"
        )

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("📄 Resume", callback_data=f"resume_{job_id}"),
                InlineKeyboardButton("✉️ Cover Letter", callback_data=f"cover_{job_id}"),
                InlineKeyboardButton("💬 Message", callback_data=f"msg_{job_id}"),
            ]
        ])

        return text, keyboard
