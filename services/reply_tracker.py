import os
import re
import ssl
import imaplib
import sqlite3
import hashlib

from pathlib import Path
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr

from dotenv import load_dotenv
from bs4 import BeautifulSoup

from email_sender import initialize_database


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "sales_crm.db"

load_dotenv(BASE_DIR / ".env")

IMAP_HOST = os.getenv("IMAP_HOST")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))

EMAIL = os.getenv("SMTP_EMAIL")
PASSWORD = os.getenv("SMTP_PASSWORD")


# ==========================================
# CRM DATABASE
# ==========================================

def get_connection():

    return sqlite3.connect(
        DB_FILE,
        timeout=30
    )


def initialize_reply_database():

    initialize_database()

    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS client_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reply_id TEXT UNIQUE,
                proposal_id TEXT,
                company_name TEXT,
                sender TEXT,
                subject TEXT,
                body TEXT,
                classification TEXT,
                received_at TEXT,
                processed_at TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS client_status (
                recipient TEXT PRIMARY KEY,
                company_name TEXT,
                status TEXT,
                updated_at TEXT
            )
        """)


# ==========================================
# EMAIL BODY EXTRACTION
# ==========================================

def extract_body(message):

    part = message.get_body(
        preferencelist=("plain", "html")
    )

    if part is None:
        return ""

    content = part.get_content()

    if part.get_content_type() == "text/html":

        content = BeautifulSoup(
            content,
            "html.parser"
        ).get_text("\n", strip=True)

    return str(content)


def remove_quoted_text(body):

    lines = []

    for line in body.splitlines():

        if line.startswith(">"):
            continue

        if re.match(
            r"^On .+ wrote:$",
            line.strip(),
            re.IGNORECASE
        ):
            break

        if line.strip().lower().startswith(
            (
                "-----original message-----",
                "from:",
                "________________________________"
            )
        ):
            break

        lines.append(line)

    return "\n".join(lines).strip()


# ==========================================
# RESPONSE CLASSIFICATION
# ==========================================

def classify_reply(body, subject=""):

    text = (
        subject + "\n" + body
    ).lower()

    opt_out_patterns = [

        r"\bunsubscribe\b",
        r"\bremove me\b",
        r"\bstop emailing\b",
        r"\bdo not contact\b",
        r"\bdon't contact\b",
        r"\bno more emails\b",
        r"\bopt out\b"

    ]

    for pattern in opt_out_patterns:

        if re.search(pattern, text):
            return "OPT_OUT"

    negative_patterns = [

        r"\bnot interested\b",
        r"\bno requirement\b",
        r"\bnot required\b",
        r"\bnot looking\b",
        r"\bno need\b",
        r"\bnot a fit\b",
        r"\bno thanks\b"

    ]

    for pattern in negative_patterns:

        if re.search(pattern, text):
            return "NOT_INTERESTED"

    if any(word in text for word in [

        "out of office",
        "automatic reply",
        "auto reply",
        "automated response"

    ]):

        return "AUTO_REPLY"

    meeting_patterns = [

        r"\bschedule a call\b",
        r"\barrange a meeting\b",
        r"\bbook a meeting\b",
        r"\blet's connect\b",
        r"\bavailable for a call\b",
        r"\bcan we meet\b",
        r"\bdiscuss over a call\b"

    ]

    for pattern in meeting_patterns:

        if re.search(pattern, text):
            return "MEETING_REQUESTED"

    pricing_patterns = [

        r"\bpricing\b",
        r"\bquotation\b",
        r"\bprice details\b",
        r"\bshare your rates\b",
        r"\bnegotiate\b",
        r"\bcommercials\b"

    ]

    for pattern in pricing_patterns:

        if re.search(pattern, text):
            return "NEGOTIATION"

    interested_patterns = [

        r"\bwe are interested\b",
        r"\bi am interested\b",
        r"\bshare more details\b",
        r"\bsend your portfolio\b",
        r"\bsend a proposal\b",
        r"\bwould like to discuss\b"

    ]

    for pattern in interested_patterns:

        if re.search(pattern, text):
            return "INTERESTED"

    return "RESPONSE_RECEIVED"


# ==========================================
# MATCH EXISTING SALES EMAIL
# ==========================================

def match_sales_email(message):

    sender = parseaddr(
        message.get("From", "")
    )[1].lower().strip()

    references = " ".join([

        str(message.get("In-Reply-To", "")),
        str(message.get("References", ""))

    ])

    with get_connection() as conn:

        conn.row_factory = sqlite3.Row

        records = conn.execute("""
            SELECT *
            FROM email_logs
            WHERE mode = 'production'
            AND status = 'sent'
            ORDER BY id DESC
        """).fetchall()

        for record in records:

            message_id = record["message_id"]

            if (
                sender == record["recipient"]
                and message_id
                and message_id in references
            ):

                return dict(record)

    return None


# ==========================================
# UNIQUE REPLY IDENTIFIER
# ==========================================

def get_reply_id(message, raw_email):

    message_id = str(
        message.get("Message-ID", "")
    ).strip()

    content = (
        message_id.encode("utf-8")
        if message_id
        else raw_email
    )

    return hashlib.sha256(
        content
    ).hexdigest()


def already_processed(reply_id):

    with get_connection() as conn:

        result = conn.execute("""
            SELECT id
            FROM client_replies
            WHERE reply_id = ?
        """, (reply_id,)).fetchone()

    return result is not None


# ==========================================
# SAVE REPLY AND UPDATE CRM
# ==========================================

def save_reply(message, reply_id, record, body):

    sender = parseaddr(
        message.get("From", "")
    )[1].lower().strip()

    subject = str(
        message.get("Subject", "")
    )

    classification = classify_reply(
        body,
        subject
    )

    now = datetime.now().isoformat()

    with get_connection() as conn:

        cursor = conn.execute("""
            INSERT OR IGNORE INTO client_replies (
                reply_id,
                proposal_id,
                company_name,
                sender,
                subject,
                body,
                classification,
                received_at,
                processed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (

            reply_id,
            record["proposal_id"],
            record["company_name"],
            sender,
            subject,
            body[:20000],
            classification,
            str(message.get("Date", "")),
            now

        ))

        if cursor.rowcount == 0:
            return

        if classification == "OPT_OUT":

            conn.execute("""
                INSERT OR REPLACE INTO suppression_list
                (email, reason, created_at)
                VALUES (?, ?, ?)
            """, (

                sender,
                "Email opt-out request",
                now

            ))

        # Do not overwrite an existing opt-out status.

        conn.execute("""
            INSERT INTO client_status (
                recipient,
                company_name,
                status,
                updated_at
            )
            VALUES (?, ?, ?, ?)

            ON CONFLICT(recipient)
            DO UPDATE SET
                status = excluded.status,
                updated_at = excluded.updated_at

            WHERE client_status.status != 'OPT_OUT'
        """, (

            record["recipient"],
            record["company_name"],
            classification,
            now

        ))

    print(
        f"{record['company_name']} | "
        f"{classification}"
    )


# ==========================================
# INITIAL CRM STATUS
# ==========================================

def sync_sent_clients():

    with get_connection() as conn:

        conn.execute("""
            INSERT OR IGNORE INTO client_status (
                recipient,
                company_name,
                status,
                updated_at
            )
            SELECT
                recipient,
                company_name,
                'AWAITING_REPLY',
                created_at
            FROM email_logs
            WHERE mode = 'production'
            AND status = 'sent'
        """)


# ==========================================
# IMAP REPLY TRACKING
# ==========================================

def track_replies():

    initialize_reply_database()
    sync_sent_clients()

    scanned = 0
    matched = 0
    processed = 0
    skipped = 0

    print("=" * 60)
    print("ALWAYSDIGIMEDIA LLP")
    print("AUTOMATIC CRM REPLY TRACKER")
    print("=" * 60)

    context = ssl.create_default_context()

    with imaplib.IMAP4_SSL(

        IMAP_HOST,
        IMAP_PORT,
        ssl_context=context,
        timeout=30

    ) as mailbox:

        mailbox.login(
            EMAIL,
            PASSWORD
        )

        status, _ = mailbox.select(
            "INBOX",
            readonly=True
        )

        if status != "OK":
            raise RuntimeError("Cannot access inbox")

        status, messages = mailbox.uid(
            "search",
            None,
            "ALL"
        )

        if status != "OK":
            raise RuntimeError("Mailbox search failed")

        # Scan the latest 200 inbox messages.

        message_ids = messages[0].split()[-200:]

        print(
            f"Messages available to scan: "
            f"{len(message_ids)}"
        )

        for uid in message_ids:

            scanned += 1

            status, data = mailbox.uid(

                "fetch",
                uid,
                "(BODY.PEEK[HEADER])"

            )

            if status != "OK":
                continue

            header = next(

                (
                    item[1]
                    for item in data
                    if isinstance(item, tuple)
                ),

                None

            )

            if not header:
                continue

            message = BytesParser(
                policy=policy.default
            ).parsebytes(header)

            record = match_sales_email(message)

            if not record:

                skipped += 1
                continue

            matched += 1

            status, data = mailbox.uid(

                "fetch",
                uid,
                "(BODY.PEEK[])"

            )

            if status != "OK":
                continue

            raw_email = next(

                (
                    item[1]
                    for item in data
                    if isinstance(item, tuple)
                ),

                None

            )

            if not raw_email:
                continue

            message = BytesParser(
                policy=policy.default
            ).parsebytes(raw_email)

            reply_id = get_reply_id(
                message,
                raw_email
            )

            if already_processed(reply_id):
                continue

            body = remove_quoted_text(
                extract_body(message)
            )

            save_reply(
                message,
                reply_id,
                record,
                body
            )

            processed += 1

    print("\n" + "=" * 60)
    print("CRM REPLY TRACKING SUMMARY")
    print("=" * 60)

    print(f"Messages scanned: {scanned}")
    print(f"Sales replies matched: {matched}")
    print(f"New replies processed: {processed}")
    print(f"Unrelated messages skipped: {skipped}")

    print("Automatic replies sent: 0")
    print("CRM DATABASE UPDATED")


if __name__ == "__main__":

    try:

        track_replies()

    except Exception as error:

        print(
            f"Reply tracking failed: "
            f"{type(error).__name__}: {error}"
        )