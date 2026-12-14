import os
import imaplib
import ssl

from dotenv import load_dotenv

load_dotenv()

host = os.getenv("IMAP_HOST")
port = int(os.getenv("IMAP_PORT", "993"))
email = os.getenv("SMTP_EMAIL")
password = os.getenv("SMTP_PASSWORD")

try:
    context = ssl.create_default_context()

    with imaplib.IMAP4_SSL(
        host,
        port,
        ssl_context=context,
        timeout=30
    ) as mailbox:

        mailbox.login(email, password)

        status, data = mailbox.select(
            "INBOX",
            readonly=True
        )

        if status != "OK":
            raise RuntimeError("Cannot access inbox")

        print("=" * 50)
        print("ALWAYSDIGIMEDIA LLP")
        print("IMAP CONNECTION SUCCESSFUL")
        print("=" * 50)

        print(f"Mailbox: {email}")
        print(f"Total inbox messages: {int(data[0])}")

        status, messages = mailbox.uid(
            "search", None, "UNSEEN"
        )

        if status == "OK":
            unread = len(messages[0].split())
            print(f"Unread messages: {unread}")

        print("READ-ONLY ACCESS CONFIRMED")
        print("IMAP TEST COMPLETED")

except Exception as error:
    print(f"IMAP CONNECTION FAILED: {error}")