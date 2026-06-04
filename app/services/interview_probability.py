"""Calculates the probability of landing an interview based on heuristics."""

from app.models.job import Job
from app.models.company_intelligence import CompanyIntelligence
from app.config import get_static_config

class InterviewProbabilityEngine:
    """Uses a rule-based 4-factor formula to estimate interview chances."""

    def __init__(self):
        self.config = get_static_config().interview_prob_weights

    def calculate_probability(
        self, 
        job: Job, 
        company_intel: CompanyIntelligence | None = None
    ) -> float:
        """
        Formula based on configured weights.
        """
        skill_score = (job.skill_match_score or 0.0) * self.config.get("skill_weight", 0.40)
        project_score = (job.project_match_score or 0.0) * self.config.get("project_weight", 0.30)
        
        # Company Intelligence: base score if no data, otherwise scale by response rate
        # We assign half the weight as base score, scaling up to full weight based on response rate.
        base_company_score = (self.config.get("company_weight", 0.20) * 100) / 2
        company_score = base_company_score
        if company_intel and company_intel.applications_sent > 0:
            response_rate = company_intel.interviews_received / company_intel.applications_sent
            # Scale up to full weight based on response rate (max 20 points if weight is 0.20)
            company_score = min(response_rate * 100 * self.config.get("company_weight", 0.20), self.config.get("company_weight", 0.20) * 100)
            
        freshness_score = (job.freshness_score or 0.0) * self.config.get("freshness_weight", 0.10)
        
        prob = skill_score + project_score + company_score + freshness_score
        
        return round(min(prob, 100.0), 2)
