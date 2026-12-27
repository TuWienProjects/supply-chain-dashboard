"""
findings.py - The headline of every chart.

A headline states the finding instead of describing the chart, so the message is understood at a
glance. Every sentence is true for the full data and is checked by the tests. When the data is
filtered, the card shows the research question from the project plan instead (see callbacks.py).
"""

QUESTIONS = {
    "Q1": "Which countries bring the revenue, at what margin?",
    "Q2": "How did revenue develop, and what changed?",
    "Q3": "What sells, at what margin?",
    "Q4": "Do discounts cause the losses?",
    "Q5": "Which shipments arrive late?",
}

# One headline per view (the keys are the values of the toggles).
HEADLINES = {
    "Q1": {"revenue": "Four countries bring a third of the revenue",
           "margin": "The largest countries all earn 10–15 % margin"},
    "Q2": {"total": "Revenue fell by two thirds after October 2017",
           "market": "Markets were served one after another"},
    "Q3": {"revenue": "8 categories bring 85 % of revenue",
           "margin": "No category loses money",
           "market": "The same categories lead everywhere"},
    "Q4": {"loss": "1 in 5 sales loses money at any discount",
           "profit": "Profit ratio is similar at every discount"},
    "Q5": {"mode": "First Class is always late",
           "region": "Late everywhere: regions hardly differ",
           "days": "Delays last 1 to 2.5 days"},
}
