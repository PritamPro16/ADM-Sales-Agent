import os
import ssl
import smtplib

from dotenv import load_dotenv
from email.message import EmailMessage

# Load configuration
load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")

# Validate configuration
if not all([SMTP_HOST, SMTP_EMAIL, SMTP_PASSWORD]):
    print("ERROR: Missing SMTP configuration in .env")
    exit(1)

if SMTP_PASSWORD == "YOUR_EMAIL_PASSWORD":
    print("ERROR: Update your password in .env")
    exit(1)

# Create test email
msg = EmailMessage()

msg["From"] = f"Alwaysdigimedia LLP <{SMTP_EMAIL}>"
msg["To"] = SMTP_EMAIL
msg["Cc"] = "alwaysthere882@gmail.com"
msg["Subject"] = "ADM AI Sales Agent - Test Email"

msg.set_content("""
Dear Team,

This is a test email from the Alwaysdigimedia AI Sales Agent.

Our automated email system is working successfully.

Regards,
Alwaysdigimedia LLP
Website: https://www.alwaysdigimedia.com
Contact: +91 8210200564
""")

# Connect and send email
try:
    print("Connecting to SMTP server...")

    with smtplib.SMTP_SSL(
        SMTP_HOST,
        SMTP_PORT,
        context=ssl.create_default_context(),
        timeout=30
    ) as server:

        print("SMTP connection successful!")

        server.login(SMTP_EMAIL, SMTP_PASSWORD)

        print("Authentication successful!")

        server.send_message(msg)

        print("Email sent successfully!")

except smtplib.SMTPAuthenticationError:
    print("ERROR: Authentication failed.")
    print("Check your email, password and SMTP settings.")

except Exception as e:
    print(f"ERROR: {e}")