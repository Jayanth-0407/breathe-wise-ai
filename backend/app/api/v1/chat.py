from fastapi import APIRouter
from app.schemas.chat import ChatRequest, ChatResponse, Citation
from app.ai.agent import run_adk_chat
from app.ai.tools import (
    get_current_air_quality,
    get_best_exercise_windows,
    calculate_inhaled_dose,
    search_who_guidelines,
)

router = APIRouter()

@router.post("/chat", response_model=ChatResponse)
async def chat_with_agent(req: ChatRequest):
    lat = req.latitude or 13.0827
    lon = req.longitude or 80.2707
    location_name = req.location_name or "Chennai"
    city_name = req.city_name or req.location_name or "Chennai"
    msg_lower = req.message.lower()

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

    # 2. Resilient dynamic fallback when ADK agent is offline or configuring API key
    tools_used = []
    citations = []
    parts = []

    if any(w in msg_lower for w in ["best time", "when", "window", "jog", "run", "cycle", "schedule"]):
        ew = get_best_exercise_windows(latitude=lat, longitude=lon, duration_minutes=45)
        tools_used.append("get_best_exercise_windows")
        windows = ew.get("windows", [])
        if windows:
            top_w = windows[0]
            parts.append(
                f"**Optimal Exercise Window for {location_name}**:\n"
                f"Safest recommended slot: **{top_w.get('window_start')} – {top_w.get('window_end')}** "
                f"({top_w.get('suitability')}, Avg AQI ~{top_w.get('avg_aqi')}).\n"
                f"*{top_w.get('reason')}*"
            )
            citations.append(
                Citation(
                    title="Atmospheric Boundary Layer Model",
                    source="Open-Meteo 24h Hourly Forecast",
                    snippet=f"Diurnal inversion analysis for ({lat}, {lon}).",
                )
            )

    if any(w in msg_lower for w in ["exposure", "inhale", "dose", "lungs", "pm2.5", "absorb"]):
        dose = calculate_inhaled_dose(activity_type="jogging", duration_minutes=30, ambient_aqi=150)
        tools_used.append("calculate_inhaled_dose")
        parts.append(
            f"**Physiological Inhaled Dose Assessment**:\n"
            f"Estimated intake: **{dose.get('estimated_inhaled_pm25_ug')} µg** of PM2.5 "
            f"({dose.get('exposure_tier')} Tier) for a 30-min session.\n"
            f"{dose.get('health_impact')}"
        )

    if any(w in msg_lower for w in ["who", "limit", "standard", "guideline", "mask", "n95", "cloth", "grap"]):
        guidelines = search_who_guidelines(query=req.message)
        tools_used.append("search_who_guidelines")
        docs = guidelines.get("results", [])
        if docs:
            top_d = docs[0]
            parts.append(f"**Environmental Standards & Guidelines**:\n{top_d.get('content')}")
            citations.append(
                Citation(
                    title=top_d.get("title", "WHO 2021"),
                    source=top_d.get("source", "WHO"),
                    snippet=top_d.get("content", "")[:200],
                )
            )

    if not parts:
        aq_data = get_current_air_quality(latitude=lat, longitude=lon)
        tools_used.append("get_current_air_quality")
        parts.append(
            f"**Live Environmental Advisory for {location_name}**:\n\n"
            f"Current AQI is **{aq_data.get('aqi', 'N/A')}** ({aq_data.get('category', 'Moderate')}) "
            f"with PM2.5 at **{aq_data.get('pm25_ug_m3', 'N/A')} µg/m³** and temperature at {aq_data.get('temperature_celsius', 'N/A')}°C.\n\n"
            f"For outdoor exercise, consider scheduling activities during periods of optimal atmospheric boundary layer ventilation. "
            f"If AQI exceeds 150, shift workouts indoors or use HEPA-filtered spaces."
        )
        citations.append(
            Citation(
                title="BreatheWise Live Telemetry",
                source="Open-Meteo Air Quality Network",
                snippet=f"Real-time observation for coordinates ({lat}, {lon}).",
            )
        )

    return ChatResponse(
        response="\n\n".join(parts),
        citations=citations,
        tools_used=tools_used,
        suggested_actions=[
            "Check today's best exercise window",
            "Calculate my jogging pollution exposure",
            "What mask protects best against PM2.5?",
        ],
    )
