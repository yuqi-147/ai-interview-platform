"""预置面试官目录接口。
功能：返回平台当前已启用的专业面试官，供用户在开始面试前选择岗位。"""

from fastapi import APIRouter

from app.agent.interviewer_profiles import list_interviewer_profiles
from app.schemas.interviewer_profile import InterviewerProfileResponse

router = APIRouter(prefix="/interviewer-profiles", tags=["interviewer-profiles"])


@router.get("", response_model=list[InterviewerProfileResponse])
def list_profiles() -> list[InterviewerProfileResponse]:
    """列出可选择的预置专业面试官，不暴露内部提示词。"""

    return [
        InterviewerProfileResponse(
            code=profile.code,
            name=profile.name,
            description=profile.description,
            competencies=list(profile.competencies),
        )
        for profile in list_interviewer_profiles()
    ]
