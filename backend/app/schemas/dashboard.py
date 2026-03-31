from pydantic import BaseModel


class DashboardConfig(BaseModel):
    layout: dict
    theme: str
    widgets: dict
