"""
Ranking Engine — pure function, no LLM.
Computes final scores and returns top N jobs sorted by final score.
"""

import json
from backend.db.models import Match
from backend.utils.scoring import compute_final_score


def run_ranking_engine(matches: list[Match], top_n: int = 50) -> list[Match]:
    for match in matches:
        match.final_score = round(
            compute_final_score(match.match_score, match.growth_score), 1
        )

    ranked = sorted(matches, key=lambda m: m.final_score, reverse=True)
    return ranked[:top_n]
