"""Rule-based expense categorization with explainable keyword evidence."""
from __future__ import annotations

import re
from dataclasses import dataclass

CATEGORIES: dict[str, str] = {
    "raw_materials": "Raw materials",
    "packaging": "Packaging",
    "transportation": "Transportation and logistics",
    "salaries": "Salaries and wages",
    "utilities": "Utilities",
    "rent": "Rent",
    "maintenance": "Repairs and maintenance",
    "professional_services": "Professional services",
    "office_supplies": "Office supplies",
    "other": "Other",
}

KEYWORDS: dict[str, list[str]] = {
    "raw_materials": ["fabric", "cotton", "denim", "twill", "thread", "yarn", "textile", "polyester", "elastic",
                      "zipper", "zip", "button", "dye", "lining", "lace", "raw material", "silk", "linen"],
    "packaging": ["packaging", "pack", "carton", "corrugated", "box", "poly bag", "garment bag", "hang tag",
                  "label", "tape", "wrapping", "bubble"],
    "transportation": ["logistics", "freight", "transport", "courier", "shipping", "delivery", "loading",
                       "cargo", "tempo", "truck"],
    "salaries": ["salary", "salaries", "wages", "payroll", "stipend", "bonus"],
    "utilities": ["electricity", "power", "water", "internet", "broadband", "telecom", "gas bill", "utility"],
    "rent": ["rent", "lease", "premises"],
    "maintenance": ["repair", "maintenance", "servicing", "spare part", "amc"],
    "professional_services": ["consulting", "audit fee", "legal", "accounting", "professional fee", "ca fee"],
    "office_supplies": ["stationery", "printer", "toner", "office supplies", "paper ream"],
}


@dataclass
class CategoryDecision:
    category: str
    confidence: float
    rationale: str
    evidence: list[str]

    @property
    def needs_review(self) -> bool:
        return self.confidence < 0.6


def categorize(texts: list[str]) -> CategoryDecision:
    corpus = " ".join(t.lower() for t in texts if t)
    scores: dict[str, list[str]] = {}
    for cat, words in KEYWORDS.items():
        hits = [w for w in words if re.search(r"\b" + re.escape(w) + r"s?\b", corpus)]
        if hits:
            scores[cat] = hits
    if not scores:
        return CategoryDecision("other", 0.3, "No category keywords matched the vendor name or line items.", [])
    ranked = sorted(scores.items(), key=lambda kv: len(kv[1]), reverse=True)
    best, best_hits = ranked[0]
    runner_up = len(ranked[1][1]) if len(ranked) > 1 else 0
    margin = len(best_hits) - runner_up
    confidence = 0.95 if margin >= 2 else 0.8 if margin == 1 else 0.5
    rationale = f"Matched {CATEGORIES[best].lower()} terms: {', '.join(best_hits[:5])}."
    if runner_up and margin < 2:
        rationale += f" Also matched {CATEGORIES[ranked[1][0]].lower()} terms: {', '.join(ranked[1][1][:3])}."
    return CategoryDecision(best, confidence, rationale, best_hits)
