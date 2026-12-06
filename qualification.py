"""Explainable TradeIntel audience fit. Contact authorization is evaluated separately."""
import html
import re
from urllib.parse import urlsplit

BLOCKED = (
    'threads.com', 'blog.google', 'facebook.com', 'instagram.com', 'linkedin.com',
    'youtube.com', 'reddit.com', 'x.com', 'justdial.com', 'tradeintelai.in',
)
DOCUMENT = re.compile(r'\.(?:pdf|docx?|xlsx?|pptx?|zip|csv)(?:$|/)', re.I)
MARKET = re.compile(r'\b(?:stock markets?|financial markets?|capital markets?|equity markets?|share markets?|investment banking courses?|equity research|stock trading|proprietary trading|stock brokers?|mutual funds?|stock investing|investing|investment club|investor education|nifty|sensex)\b', re.I)
AUDIENCE = re.compile(r'\b(?:academ(?:y|ies)|courses?|students?|workshops?|training|investor learning|education|learners?|financial literacy|newsletters?|podcasts?|webinars?|clubs?|communities|community|institute)\b', re.I)
DIRECT = re.compile(r'\b(?:financial literacy|financial education|investor education|investing courses?|trading courses?|trading academy|market training|investment club)\b', re.I)
OPERATOR = re.compile(r'\b(?:we teach|our courses|enrol|enroll|our students|our workshops|our curriculum|sign up|learn to|learn about|register for)\b', re.I)


def source_allowed(url):
    try:
        p = urlsplit(url)
        host = p.hostname or ''
        return bool(p.scheme in ('http', 'https') and host and not p.username and not p.password
                    and not DOCUMENT.search(p.path)
                    and not any(host == domain or host.endswith('.' + domain) for domain in BLOCKED))
    except ValueError:
        return False


def assess(text, source):
    text = html.unescape(re.sub('<[^>]*>', '', text))
    checks = [
        (MARKET, 40, 'Market or investing topic'),
        (AUDIENCE, 30, 'Learning audience or programme'),
        (DIRECT, 20, 'Direct education or club match'),
        (OPERATOR, 10, 'Evidence of an active offering'),
    ]
    evidence = [(label, weight) for pattern, weight, label in checks if pattern.search(text)]
    score = sum(weight for _, weight in evidence)
    relevant = bool((MARKET.search(text) and AUDIENCE.search(text)) or DIRECT.search(text))
    if not source_allowed(source):
        return dict(score=0, verdict='Excluded source', evidence=['Social profile, document, or unsuitable host'])
    return dict(score=score, verdict='Likely fit' if relevant else 'Weak fit',
                evidence=[label for label, _ in evidence])
