import os
import json
import sqlite3
import smtplib
import ssl
import argparse
import re

from pathlib import Path
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)

load_dotenv(BASE_DIR / ".env")

INPUT_FILE = DATA_DIR / "sales_proposals.json"
DB_FILE = DATA_DIR / "sales_crm.db"

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")

COMPANY_NAME = os.getenv(
    "COMPANY_NAME", "Alwaysdigimedia LLP"
)

TEST_EMAIL = os.getenv("TEST_EMAIL", SMTP_EMAIL)

DAILY_LIMIT = max(
    0, min(10, int(os.getenv("DAILY_EMAIL_LIMIT", "10")))
)

AUTO_SEND = (
    os.getenv("AUTO_SEND", "false").lower() == "true"
)

PORTFOLIO_PATH = BASE_DIR / os.getenv(
    "PORTFOLIO_PATH",
    "assets/company_portfolio.pdf"
)


# ==========================================
# DATABASE
# ==========================================

def get_connection():

    return sqlite3.connect(
        DB_FILE,
        timeout=30
    )


def initialize_database():

    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS email_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                proposal_id TEXT,
                company_name TEXT,
                recipient TEXT,
                subject TEXT,
                message_id TEXT,
                status TEXT,
                mode TEXT,
                error TEXT,
                created_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS suppression_list (
                email TEXT PRIMARY KEY,
                reason TEXT,
                created_at TEXT
            )
        """)

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            unique_external_recipient
            ON email_logs(recipient)
            WHERE mode = 'production'
            AND status IN ('sending', 'sent', 'unknown')
        """)


# ==========================================
# DELIVERY HISTORY
# ==========================================

def already_contacted(email):

    with get_connection() as conn:

        result = conn.execute("""
            SELECT id
            FROM email_logs
            WHERE recipient = ?
            AND mode = 'production'
            AND status IN ('sending', 'sent', 'unknown')
        """, (email.lower(),)).fetchone()

    return result is not None


def is_suppressed(email):

    with get_connection() as conn:

        result = conn.execute("""
            SELECT email
            FROM suppression_list
            WHERE email = ?
        """, (email.lower(),)).fetchone()

    return result is not None


def add_suppression(email, reason):

    with get_connection() as conn:

        conn.execute("""
            INSERT OR REPLACE INTO suppression_list
            (email, reason, created_at)
            VALUES (?, ?, ?)
        """, (

            email.lower().strip(),
            reason,
            datetime.now().isoformat()

        ))


def sent_today():

    today = datetime.now().strftime("%Y-%m-%d")

    with get_connection() as conn:

        result = conn.execute("""
            SELECT COUNT(*)
            FROM email_logs
            WHERE mode = 'production'
            AND status IN ('sending', 'sent', 'unknown')
            AND substr(created_at, 1, 10) = ?
        """, (today,)).fetchone()

    return result[0]


# ==========================================
# DELIVERY LOGGING
# ==========================================

def reserve_delivery(proposal, recipient, mode, message_id):

    with get_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        if mode == "production":

            suppressed = conn.execute("""
                SELECT email FROM suppression_list
                WHERE email = ?
            """, (recipient,)).fetchone()

            if suppressed:
                raise RuntimeError("Recipient suppressed")

            today = datetime.now().strftime("%Y-%m-%d")

            count = conn.execute("""
                SELECT COUNT(*) FROM email_logs
                WHERE mode = 'production'
                AND status IN ('sending', 'sent', 'unknown')
                AND substr(created_at, 1, 10) = ?
            """, (today,)).fetchone()[0]

            if count >= DAILY_LIMIT:
                raise RuntimeError("Daily limit reached")

        cursor = conn.execute("""
            INSERT INTO email_logs (
                proposal_id,
                company_name,
                recipient,
                subject,
                message_id,
                status,
                mode,
                error,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (

            proposal.get("proposal_id", ""),
            proposal.get("company_name", ""),
            recipient,
            proposal.get("subject", ""),
            message_id,
            "sending",
            mode,
            "",
            datetime.now().isoformat()

        ))

        return cursor.lastrowid


def update_delivery(log_id, status, error=""):

    with get_connection() as conn:

        conn.execute("""
            UPDATE email_logs
            SET status = ?, error = ?
            WHERE id = ?
        """, (status, error, log_id))


# ==========================================
# EMAIL VALIDATION
# ==========================================

def valid_email(email):

    return bool(re.fullmatch(

        r"[A-Za-z0-9._%+-]+"
        r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",

        email

    ))


def check_eligibility(proposal):

    recipient = str(
        proposal.get("recipient") or ""
    ).lower().strip()

    if not valid_email(recipient):
        return False, "Invalid recipient"

    if is_suppressed(recipient):
        return False, "Recipient opted out"

    if already_contacted(recipient):
        return False, "Previously contacted"

    if not proposal.get("requirement_verified"):
        return False, "Requirement not verified"

    if not proposal.get("send_eligible"):
        return False, "Delivery eligibility not established"

    if sent_today() >= DAILY_LIMIT:
        return False, "Daily limit reached"

    return True, "Eligible"


# ==========================================
# EMAIL CREATION
# ==========================================

def create_email(proposal, recipient, test_mode=False):

    message = EmailMessage()

    subject = proposal["subject"]

    if test_mode:
        subject = "[ADM TEST] " + subject

    message["Subject"] = subject

    message["From"] = (
        f"{COMPANY_NAME} <{SMTP_EMAIL}>"
    )

    message["To"] = recipient
    message["Reply-To"] = SMTP_EMAIL

    message["Message-ID"] = make_msgid()

    body = proposal["body"]

    if test_mode:

        body = (
            "INTERNAL DELIVERY TEST\n"
            "No external customer was contacted.\n\n"
            + body
        )

    message.set_content(body)

    if PORTFOLIO_PATH.is_file():

        if PORTFOLIO_PATH.stat().st_size <= 5 * 1024 * 1024:

            message.add_attachment(

                PORTFOLIO_PATH.read_bytes(),

                maintype="application",

                subtype="pdf",

                filename="Alwaysdigimedia_Portfolio.pdf"

            )

            print("Company portfolio attached")

    else:

        print("Portfolio not found. Sending without attachment.")

    return message


# ==========================================
# SMTP DELIVERY
# ==========================================

def deliver_email(proposal, recipient, test_mode=True):

    if not all([
        SMTP_HOST,
        SMTP_EMAIL,
        SMTP_PASSWORD
    ]):

        raise RuntimeError(
            "SMTP configuration missing in .env"
        )

    recipient = recipient.lower().strip()

    if not valid_email(recipient):

        raise ValueError("Invalid recipient")

    # Test delivery is restricted to the sender's mailbox.

    if test_mode and recipient != SMTP_EMAIL.lower():

        raise RuntimeError(
            "Test recipient must match SMTP_EMAIL"
        )

    mode = "test" if test_mode else "production"

    if not test_mode:

        if not AUTO_SEND:

            raise RuntimeError("Production delivery disabled")

        eligible, reason = check_eligibility(proposal)

        if not eligible:

            raise RuntimeError(reason)

    message = create_email(
        proposal,
        recipient,
        test_mode
    )

    log_id = reserve_delivery(

        proposal,
        recipient,
        mode,
        message["Message-ID"]

    )

    context = ssl.create_default_context()

    try:

        with smtplib.SMTP_SSL(

            SMTP_HOST,
            SMTP_PORT,
            context=context,
            timeout=30

        ) as server:

            server.login(
                SMTP_EMAIL,
                SMTP_PASSWORD
            )

            refused = server.send_message(message)

            if refused:

                raise RuntimeError(
                    "SMTP recipient refused"
                )

            update_delivery(log_id, "sent")

        print("EMAIL ACCEPTED BY SMTP SERVER")
        print(f"Recipient: {recipient}")
        print(f"Mode: {mode}")

        return True

    except Exception as error:

        # Unknown delivery state prevents unsafe retries.

        update_delivery(
            log_id,
            "unknown",
            type(error).__name__
        )

        print(
            f"Delivery error: {type(error).__name__}"
        )

        return False


# ==========================================
# MAIN ENGINE
# ==========================================

def run_email_sender(test_mode=False):

    initialize_database()

    if not INPUT_FILE.exists():

        print("No sales proposal file found.")
        return

    with open(
        INPUT_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        proposals = json.load(file)

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("EMAIL DELIVERY ENGINE")
    print("=" * 60)

    print(f"Available proposals: {len(proposals)}")
    print(f"Daily limit: {DAILY_LIMIT}")
    print(f"Auto send: {AUTO_SEND}")

    if not proposals:

        print("No proposals available.")
        return

    if test_mode:

        print("\nINTERNAL TEST MODE")

        deliver_email(
            proposals[0],
            TEST_EMAIL,
            test_mode=True
        )

        return

    print("\nDRY RUN — NO EXTERNAL EMAILS SENT")

    for proposal in proposals:

        eligible, reason = check_eligibility(
            proposal
        )

        print(

            f"{proposal.get('company_name')} | "
            f"{proposal.get('recipient')} | "
            f"{reason}"

        )

    print(f"\nDelivery database: {DB_FILE}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--test",
        action="store_true"
    )

    parser.add_argument(
        "--suppress",
        type=str
    )

    args = parser.parse_args()

    initialize_database()

    if args.suppress:

        if not valid_email(args.suppress):

            parser.error("Invalid suppression email")

        add_suppression(
            args.suppress,
            "Opt-out request"
        )

        print("Recipient added to suppression list")

    else:

        run_email_sender(
            test_mode=args.test
        )