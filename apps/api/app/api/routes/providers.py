from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user
from app.db.models import User
from app.schemas.provider import ProviderSummaryResponse
from app.services.providers import ProviderFactory

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("", response_model=ProviderSummaryResponse)
def get_provider_summary(
    current_user: User = Depends(get_current_user),
) -> ProviderSummaryResponse:
    return ProviderSummaryResponse(**ProviderFactory.summary())
