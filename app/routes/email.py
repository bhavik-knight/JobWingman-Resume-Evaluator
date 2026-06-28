import logging

from fastapi import APIRouter

from app.core.agents import query_llm
from app.schemas.alignment import EmailRequest, EmailResponse
from app.core.prompts import read_prompt

logger = logging.getLogger("jobwingman-resume-evaluator.routes.email")
router = APIRouter(prefix="/api/v1")


@router.post("/generate-email", response_model=EmailResponse)
async def generate_email(payload: EmailRequest):
    logger.info(
        f"Generating follow-up email draft for: {payload.title} at {payload.company}"
    )

    system_prompt = read_prompt("email_generator.md")
    user_prompt = (
        f"Company: {payload.company}\n"
        f"Role: {payload.title}\n"
        f"Job Description: {payload.jobDescription}\n"
        f"Candidate Resume Summary: {payload.resume[:500]}..."
    )

    llm_output = query_llm(system_prompt, user_prompt)

    if llm_output:
        subject = f"Following up: {payload.title} application at {payload.company}"
        body = llm_output
        if "Subject:" in llm_output:
            lines = llm_output.split("\n")
            for line in lines:
                if line.startswith("Subject:"):
                    subject = line.replace("Subject:", "").strip()
                    body = "\n".join(
                        [
                            line_item
                            for line_item in lines
                            if not line_item.startswith("Subject:")
                        ]
                    ).strip()
                    break
        return EmailResponse(subject=subject, body=body)

    # Local fallback draft writer
    fallback_subject = f"Follow up: {payload.title} application at {payload.company}"
    fallback_body = (
        f"Hi {payload.company} Recruitment Team,\n\n"
        f"I hope you're having a productive week.\n\n"
        f"I'm following up on my application for the {payload.title} position that I submitted last week. "
        f"I remain very interested in the opportunity to join your team.\n\n"
        f"Please let me know if there are any updates or if you require any additional materials "
        f"from my side. Thank you for your time and consideration!\n\n"
        f"Best regards,\n"
        f"John Doe"
    )
    return EmailResponse(subject=fallback_subject, body=fallback_body)
