import os
import sys
import time
import logging
import subprocess
import argparse
import threading

from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler
from logging.handlers import RotatingFileHandler


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
SERVICES_DIR = BASE_DIR / "services"
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

load_dotenv(BASE_DIR / ".env")

TIMEZONE = ZoneInfo(
    os.getenv(
        "SCHEDULER_TIMEZONE",
        "Asia/Kolkata"
    )
)

DAILY_HOUR = int(
    os.getenv("DAILY_RUN_HOUR", "8")
)

DAILY_MINUTE = int(
    os.getenv("DAILY_RUN_MINUTE", "0")
)

REPLY_INTERVAL = max(
    5,
    int(os.getenv("REPLY_CHECK_INTERVAL", "30"))
)

RUN_ON_STARTUP = (
    os.getenv("RUN_ON_STARTUP", "false").lower()
    == "true"
)

pipeline_lock = threading.Lock()


# ==========================================
# LOGGING
# ==========================================

logger = logging.getLogger("ADM_Scheduler")
logger.setLevel(logging.INFO)

formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s"
)

file_handler = RotatingFileHandler(

    LOG_DIR / "scheduler.log",

    maxBytes=5 * 1024 * 1024,

    backupCount=5,

    encoding="utf-8"

)

file_handler.setFormatter(formatter)

console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)


# ==========================================
# AUTOMATION PIPELINE
# ==========================================

PIPELINE = [

    (
        "Lead Discovery",
        "company_search.py"
    ),

    (
        "AI Qualification",
        "ai_lead_analyzer.py"
    ),

    (
        "Website Verification",
        "ai_company_enricher.py"
    ),

    (
        "Business Email Discovery",
        "email_finder.py"
    ),

    (
        "AI Proposal Generation",
        "proposal_generator.py"
    ),

    (
        "Email Eligibility Dry Run",
        "email_sender.py"
    )

]


# ==========================================
# EXECUTE INDIVIDUAL MODULE
# ==========================================

def run_module(name, filename):

    script = SERVICES_DIR / filename

    if not script.exists():

        logger.error(
            "Module missing: %s",
            script
        )

        return False

    logger.info(
        "STARTING: %s",
        name
    )

    started = time.monotonic()

    try:

        result = subprocess.run(

            [
                sys.executable,
                "-u",
                str(script)
            ],

            cwd=str(BASE_DIR),

            capture_output=True,

            text=True,

            encoding="utf-8",

            errors="replace",

            timeout=3600,

            env={

                **os.environ,

                "PYTHONIOENCODING": "utf-8",

                "AUTO_SEND": "false",

                "AUTO_REPLY": "false"

            }

        )

        if result.stdout:

            logger.info(
                "%s OUTPUT:\n%s",
                name,
                result.stdout.strip()
            )

        if result.stderr:

            logger.warning(
                "%s STDERR:\n%s",
                name,
                result.stderr.strip()
            )

        if result.returncode != 0:

            logger.error(
                "%s failed with exit code %s",
                name,
                result.returncode
            )

            return False

        # Detect known failure messages from
        # modules that catch their own exceptions.

        failure_messages = [

            "AI processing stopped:",
            "Generation failed:",
            "Reply tracking failed:",
            "Input file missing.",
            "Verified leads file missing.",
            "Gemini configuration missing",
            "Contact leads file not found.",
            "No sales proposal file found."

        ]

        output = result.stdout or ""

        if any(

            message.lower() in output.lower()

            for message in failure_messages

        ):

            logger.error(
                "%s reported an internal failure",
                name
            )

            return False

        elapsed = round(
            time.monotonic() - started,
            2
        )

        logger.info(
            "COMPLETED: %s | %s seconds",
            name,
            elapsed
        )

        return True

    except subprocess.TimeoutExpired:

        logger.error(
            "%s exceeded execution timeout",
            name
        )

        return False

    except Exception as error:

        logger.error(
            "%s failed: %s",
            name,
            type(error).__name__
        )

        return False


# ==========================================
# DAILY SALES AUTOMATION
# ==========================================

def run_daily_pipeline():

    if not pipeline_lock.acquire(
        blocking=False
    ):

        logger.warning(
            "Another scheduler job is running. "
            "Pipeline skipped."
        )

        return False

    try:

        logger.info("=" * 60)
        logger.info("ALWAYSDIGIMEDIA LLP")
        logger.info("DAILY SALES AUTOMATION STARTED")
        logger.info("=" * 60)

        for name, filename in PIPELINE:

            success = run_module(
                name,
                filename
            )

            if not success:

                logger.error(
                    "Pipeline stopped at: %s",
                    name
                )

                return False

        logger.info(
            "DAILY SALES PIPELINE COMPLETED"
        )

        logger.info(
            "External emails sent: 0"
        )

        return True

    finally:

        pipeline_lock.release()


# ==========================================
# CUSTOMER REPLY AUTOMATION
# ==========================================

def run_reply_tracking():

    if not pipeline_lock.acquire(
        blocking=False
    ):

        logger.info(
            "Reply tracking deferred: "
            "another scheduler job is running."
        )

        return False

    try:

        logger.info(
            "CHECKING CUSTOMER REPLIES"
        )

        return run_module(

            "Reply Tracking",

            "reply_tracker.py"

        )

    finally:

        pipeline_lock.release()


# ==========================================
# SCHEDULER
# ==========================================

def start_scheduler():

    scheduler = BlockingScheduler(
        timezone=TIMEZONE
    )

    scheduler.add_job(

        run_daily_pipeline,

        trigger="cron",

        hour=DAILY_HOUR,

        minute=DAILY_MINUTE,

        id="daily_sales_pipeline",

        name="Daily Sales Automation",

        max_instances=1,

        coalesce=True,

        misfire_grace_time=3600

    )

    scheduler.add_job(

        run_reply_tracking,

        trigger="interval",

        minutes=REPLY_INTERVAL,

        id="customer_reply_tracking",

        name="Customer Reply Tracking",

        max_instances=1,

        coalesce=True,

        misfire_grace_time=300

    )

    if RUN_ON_STARTUP:

        scheduler.add_job(

            run_daily_pipeline,

            trigger="date",

            run_date=datetime.now(TIMEZONE),

            id="startup_pipeline"

        )

    logger.info("=" * 60)
    logger.info("ADM AUTOMATION SCHEDULER")
    logger.info("=" * 60)

    logger.info(
        "Timezone: %s",
        TIMEZONE
    )

    logger.info(

        "Daily pipeline: %02d:%02d",

        DAILY_HOUR,

        DAILY_MINUTE

    )

    logger.info(

        "Reply tracking: every %s minutes",

        REPLY_INTERVAL

    )

    logger.info(
        "External delivery: DISABLED"
    )

    logger.info(
        "SCHEDULER IS RUNNING"
    )

    try:

        scheduler.start()

    except (KeyboardInterrupt, SystemExit):

        logger.info(
            "Scheduler stopped"
        )


# ==========================================
# COMMAND LINE
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--run-now",

        action="store_true",

        help="Run the sales pipeline immediately"

    )

    parser.add_argument(

        "--check-replies",

        action="store_true",

        help="Check customer replies immediately"

    )

    args = parser.parse_args()

    if args.run_now:

        sys.exit(
            0 if run_daily_pipeline() else 1
        )

    elif args.check_replies:

        sys.exit(
            0 if run_reply_tracking() else 1
        )

    else:

        start_scheduler()