from fastapi import FastAPI

from cognitive_platform.abc_val_rest import router as abc_val_router
from cognitive_platform.authoring_rest import router as authoring_router
from cognitive_platform.api.health import router as health_router
from cognitive_platform.config import APP_NAME
from cognitive_platform.domains.a_assets.a4_rest import router as a4_router
from cognitive_platform.logging_config import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)

app = FastAPI(title=APP_NAME)
app.include_router(health_router)
app.include_router(a4_router)
app.include_router(authoring_router)
app.include_router(abc_val_router)

logger.info("Application initialized")
