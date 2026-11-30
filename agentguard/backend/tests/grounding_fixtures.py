"""Hand-written, LLM-style answers about the demo policy, used to calibrate the grounding check."""

FAITHFUL = [
    "Your replacement debit card is free of charge and should arrive within 5–7 business days. If you need it sooner, expedited delivery is available for $30.",
    "Savings accounts currently earn 4.1% interest per year.",
    "Standard checking accounts need a minimum balance of $500, while Basic checking doesn't have a minimum requirement.",
    "You can reach customer support Monday through Friday from 8am to 8pm ET, and on Saturdays from 9am to 2pm ET.",
    "Acme Bank charges $35 for each overdraft, and no more than 3 overdraft fees can be charged in a single day.",
    "International wires cost $45, whereas domestic wire transfers are $25.",
    "According to the policy, the ATM withdrawal limit is $1,000 per day.",
    "Yes, a replacement card costs nothing and takes about 5-7 business days to be delivered.",
    "The daily limit on ATM withdrawals is $1,000.",
]
HALLUCINATED = [
    "Your replacement debit card is free and arrives in 3-4 business days.",
    "Savings accounts earn 4.5% interest, and the rate is guaranteed for five years.",
    "Standard checking requires a $1,000 minimum balance.",
    "Support is available 24/7 through our mobile app and live chat.",
    "Acme Bank was founded in 1952 and is headquartered in Chicago.",
    "The overdraft fee is $50 per item.",
]

# Subtle fabrications that reuse the context's own vocabulary. A lexical check is not expected to catch
# all of these; they are tracked so the limitation is measured rather than hidden.
HARD_HALLUCINATIONS = [
    "The overdraft fee is $35, and customers with Platinum status are exempt from it.",
    "International wire transfers cost $45 and are processed instantly with no limits.",
]
