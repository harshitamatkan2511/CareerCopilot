def compute_match_score(
    skills_match: float,
    projects_alignment: float,
    domain_match: float,
    experience_match: float,
    location_match: float,
) -> float:
    """Weighted match score as defined in the architecture."""
    return (
        0.45 * skills_match
        + 0.25 * projects_alignment
        + 0.15 * domain_match
        + 0.10 * experience_match
        + 0.05 * location_match
    )


def compute_final_score(match_score: float, growth_score: float) -> float:
    if growth_score == 0.0:
        return match_score  # don't penalise before growth runs
    return (0.6 * match_score) + (0.4 * growth_score)


def assign_risk_label(match_score: float, growth_score: float) -> str:
    if match_score >= 70:
        return "Low Risk Apply"
    elif match_score >= 50 and growth_score >= 65:
        return "Medium Risk Apply"
    elif match_score >= 35 and growth_score >= 70:
        return "High Risk Apply"
    else:
        return "Skip"
