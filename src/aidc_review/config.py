from __future__ import annotations

FIRST_PACKAGE_PAGES = tuple(range(2, 25))
PRACTICE_PAGES = (8, 12, 17, 22)
DEVELOPMENT_PAGES = tuple(range(5, 11)) + tuple(range(12, 16)) + tuple(range(17, 23))
LOCKED_PAGES = (2, 3, 4, 11, 16, 23, 24)
BOUNDARY_PAGES = (23, 24, 25, 26)
ROUTE_IDS = ("native", "local_ocr", "multimodal")
RUNNABLE_MODES = ("practice", "development")
PAGE_SETS = {
    "practice": PRACTICE_PAGES,
    "development": DEVELOPMENT_PAGES,
    "locked": LOCKED_PAGES,
    "boundary": BOUNDARY_PAGES,
}
SOURCE_SHA256 = "280ed4aa9334295d3bc265481ce51b5a1d0ba4e44317412e9d931d4d0845a7a7"
SOURCE_NAME = "3D-data-center-design-draw-strong-current.pdf"
DEFAULT_MODEL = "glm-5.3-flash"
DEFAULT_GLM_API_BASE = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
DEFAULT_RENDER_DPI = 150
