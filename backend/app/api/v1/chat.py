from fastapi import APIRouter
from app.schemas.chat import ChatRequest, ChatResponse, Citation
from app.ai.agent import run_adk_chat
from app.ai.tools import get_current_air_quality

router = APIRouter()

@router.post("/chat", response_model=ChatResponse)
async def chat_with_agent(req: ChatRequest):
    lat = req.latitude or 13.0827
    lon = req.longitude or 80.2707
    location_name = req.location_name or "Chennai"
    city_name = req.city_name or req.location_name or "Chennai"

    # 1. Primary execution via Google ADK Agent (with Google Search & custom tools)
    adk_response = await run_adk_chat(
        user_message=req.message,
        lat=lat,
        lon=lon,
        location_name=location_name,
        city_name=city_name,
        history=req.conversation_history,
    )
    if adk_response:
        return adk_response

    # 2. Resilient zero-dependency fallback (pure Google ADK stack, no LangGraph needed)
    aq_data = get_current_air_quality(latitude=lat, longitude=lon)
    fallback_text = (
        f"**Live Environmental Advisory for {location_name}**:\n\n"
        f"Current AQI is **{aq_data.get('aqi', 'N/A')}** ({aq_data.get('category', 'Moderate')}) "
        f"with PM2.5 at **{aq_data.get('pm25_ug_m3', 'N/A')} µg/m³** and temperature at {aq_data.get('temperature_celsius', 'N/A')}°C.\n\n"
        f"For outdoor exercise, consider scheduling activities during periods of optimal atmospheric boundary layer ventilation. "
        f"If AQI exceeds 150, shift workouts indoors or use HEPA-filtered spaces."
    )

    return ChatResponse(
        response=fallback_text,
        citations=[
            Citation(
                title="BreatheWise Live Telemetry",
                source="Open-Meteo Air Quality Network",
                snippet=f"Real-time observation for coordinates ({lat}, {lon}).",
            )
        ],
        tools_used=["get_current_air_quality"],
        suggested_actions=[
            "Check today's best exercise window",
            "Calculate my jogging pollution exposure",
            "What mask protects best against PM2.5?",
        ],
    )
