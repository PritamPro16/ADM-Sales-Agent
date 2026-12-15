# ADM Sales Intelligence

### AI-Powered B2B Sales Automation Platform

ADM Sales Intelligence is a Python-based sales automation platform designed to streamline lead discovery, business intelligence, personalised proposal generation and customer relationship management.

## Key Features

- Automated lead discovery from LinkedIn and public web sources
- Gemini AI-powered lead qualification
- HOT and WARM lead classification
- Automatic company website checks
- Public business email discovery
- AI-generated personalised sales proposals
- SMTP email delivery engine with portfolio attachment support
- IMAP-based customer response tracking
- SQLite CRM database
- Interactive Streamlit dashboard
- Scheduled daily automation
- Duplicate detection and recipient suppression

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend development |
| Gemini AI | Lead analysis and proposal generation |
| Streamlit | Interactive dashboard |
| SQLite | CRM and delivery records |
| DDGS | Public web discovery |
| BeautifulSoup | Website content extraction |
| SMTP | Email delivery |
| IMAP | Customer response tracking |
| APScheduler | Scheduled automation |
| GitHub | Version control |

## Initial Testing Results

| Metric | Result |
|---|---:|
| Discovered leads | 186 |
| AI-analysed leads | 182 |
| Qualified leads | 29 |
| HOT leads | 2 |
| WARM leads | 27 |

These are preliminary testing results, not confirmed customer acquisitions.

## Installation

```bash
git clone https://github.com/PritamPro16/ADM-Sales-Agent.git
cd ADM-Sales-Agent
python -m venv venv
pip install -r requirements.txt
```

Activate the virtual environment before installing dependencies and configure a local `.env` file with the required API and email credentials.

## Run Dashboard

```bash
streamlit run app.py
```

## Run Automation

```bash
python scheduler.py
```

## Execute Pipeline Immediately

```bash
python scheduler.py --run-now
```

## Security and Privacy

- Environment-based credential management
- Local CRM data storage
- Read-only mailbox access
- Recipient suppression and duplicate prevention
- External email delivery disabled by default

## Development Roadmap

- Production delivery controls
- Improved lead qualification
- Cloud deployment
- Secure dashboard authentication
- Advanced sales analytics

## Project Status

Beta — active development and testing.

## Developer

Pritam Das

## Licence

Proprietary software. All rights reserved.