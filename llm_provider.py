import time
import threading
from datetime import datetime, date
import httpx
from google import genai
from google.genai import types
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.config import settings
from app.database import TokenUsageLog

# Strict sequential handoff lock so only ONE agent uses AI resources at a time
_AGENT_API_LOCK = threading.Lock()
_LAST_CALL_TIMESTAMP = 0.0


class CentralAIManager:
    """
    Central API, Dual-Key Failover, Sequential Handoff, and Token Budget Manager.
    Reads model priority chain dynamically from .env (GEMINI_MODELS).
    """

    @classmethod
    def get_gemini_models(cls) -> list[str]:
        models = [m.strip() for m in settings.GEMINI_MODELS.split(",") if m.strip()]
        return models or ["gemini-2.5-flash", "gemini-3.8-flash"]

    @classmethod
    def get_usage_summary(cls, db: Session) -> dict:
        today_start = datetime.combine(date.today(), datetime.min.time())
        month_start = datetime.today().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        daily_tokens = (
            db.query(func.coalesce(func.sum(TokenUsageLog.total_tokens), 0))
            .filter(TokenUsageLog.created_at >= today_start, TokenUsageLog.status == "SUCCESS")
            .scalar()
        )
        monthly_tokens = (
            db.query(func.coalesce(func.sum(TokenUsageLog.total_tokens), 0))
            .filter(TokenUsageLog.created_at >= month_start, TokenUsageLog.status == "SUCCESS")
            .scalar()
        )
        daily_requests = (
            db.query(func.count(TokenUsageLog.id))
            .filter(TokenUsageLog.created_at >= today_start)
            .scalar()
        )
        return {
            "daily_tokens": int(daily_tokens or 0),
            "daily_cap": settings.DAILY_TOKEN_CAP,
            "monthly_tokens": int(monthly_tokens or 0),
            "monthly_cap": settings.MONTHLY_TOKEN_CAP,
            "daily_requests": int(daily_requests or 0),
            "configured_models": cls.get_gemini_models(),
        }

    @classmethod
    def _enforce_cooldown(cls):
        global _LAST_CALL_TIMESTAMP
        now = time.time()
        elapsed = now - _LAST_CALL_TIMESTAMP
        if elapsed < settings.MIN_SECONDS_BETWEEN_CALLS:
            time.sleep(settings.MIN_SECONDS_BETWEEN_CALLS - elapsed)
        _LAST_CALL_TIMESTAMP = time.time()

    @classmethod
    def _log_usage(
        cls,
        db: Session,
        provider: str,
        model_name: str,
        agent_name: str,
        in_tok: int = 0,
        out_tok: int = 0,
        status: str = "SUCCESS",
        error_detail: str = None,
    ):
        log = TokenUsageLog(
            provider=provider,
            model_name=model_name,
            agent_name=agent_name,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=in_tok + out_tok,
            status=status,
            error_detail=error_detail,
        )
        db.add(log)
        db.commit()

    @classmethod
    def generate_analysis(
        cls,
        db: Session,
        agent_name: str,
        system_prompt: str,
        user_prompt: str,
        image_bytes: bytes = None,
        image_mime: str = "image/jpeg",
        json_mode: bool = True,
    ) -> dict:
        usage = cls.get_usage_summary(db)
        if usage["daily_tokens"] >= settings.DAILY_TOKEN_CAP:
            raise RuntimeError("Daily token cap reached. Increase DAILY_TOKEN_CAP in .env or wait until tomorrow.")

        gemini_keys = [k.strip() for k in [settings.GEMINI_API_KEY, settings.GEMINI_API_KEY_2] if k and k.strip()]
        if not gemini_keys and not settings.GROQ_API_KEY.strip():
            raise RuntimeError("No API Key configured. Add GEMINI_API_KEY in your .env file.")

        gemini_models = cls.get_gemini_models()

        with _AGENT_API_LOCK:
            last_error = "Unknown AI provider error"

            # 1. Try Primary and Secondary Gemini API Keys across configured models
            for key_idx, api_key in enumerate(gemini_keys, start=1):
                client = genai.Client(api_key=api_key)
                for model_name in gemini_models:
                    try:
                        cls._enforce_cooldown()
                        contents = [user_prompt]
                        if image_bytes:
                            contents.append(
                                types.Part.from_bytes(data=image_bytes, mime_type=image_mime)
                            )

                        cfg = types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=0.1,
                            response_mime_type="application/json" if json_mode else "text/plain",
                        )
                        response = client.models.generate_content(
                            model=model_name,
                            contents=contents,
                            config=cfg,
                        )
                        meta = getattr(response, "usage_metadata", None)
                        in_tok = getattr(meta, "prompt_token_count", 0) or 0
                        out_tok = getattr(meta, "candidates_token_count", 0) or 0

                        cls._log_usage(
                            db,
                            provider=f"Gemini-Key{key_idx}",
                            model_name=model_name,
                            agent_name=agent_name,
                            in_tok=in_tok,
                            out_tok=out_tok,
                            status="SUCCESS",
                        )
                        return {
                            "text": response.text or "",
                            "provider": f"Gemini-Key{key_idx}",
                            "model": model_name,
                            "tokens": in_tok + out_tok,
                        }
                    except Exception as exc:
                        last_error = f"Gemini-Key{key_idx} ({model_name}): {str(exc)[:220]}"
                        cls._log_usage(
                            db,
                            provider=f"Gemini-Key{key_idx}",
                            model_name=model_name,
                            agent_name=agent_name,
                            status="ERROR",
                            error_detail=last_error,
                        )
                        time.sleep(2.0)

            # 2. Fallback to Groq Free Tier (Text-only tasks)
            if settings.GROQ_API_KEY.strip() and not image_bytes:
                groq_model = settings.GROQ_MODEL.strip() or "llama-3.3-70b-versatile"
                try:
                    cls._enforce_cooldown()
                    headers = {
                        "Authorization": f"Bearer {settings.GROQ_API_KEY.strip()}",
                        "Content-Type": "application/json",
                    }
                    payload = {
                        "model": groq_model,
                        "temperature": 0.1,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    }
                    if json_mode:
                        payload["response_format"] = {"type": "json_object"}

                    with httpx.Client(timeout=30.0) as client:
                        resp = client.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
                        resp.raise_for_status()
                        data = resp.json()

                    text = data["choices"][0]["message"]["content"]
                    u = data.get("usage", {})
                    in_tok = u.get("prompt_tokens", 0)
                    out_tok = u.get("completion_tokens", 0)

                    cls._log_usage(
                        db,
                        provider="Groq",
                        model_name=groq_model,
                        agent_name=agent_name,
                        in_tok=in_tok,
                        out_tok=out_tok,
                        status="SUCCESS",
                    )
                    return {
                        "text": text,
                        "provider": "Groq",
                        "model": groq_model,
                        "tokens": in_tok + out_tok,
                    }
                except Exception as exc:
                    last_error = f"Groq ({groq_model}): {str(exc)[:220]}"
                    cls._log_usage(
                        db,
                        provider="Groq",
                        model_name=groq_model,
                        agent_name=agent_name,
                        status="ERROR",
                        error_detail=last_error,
                    )

            raise RuntimeError(f"All AI providers failed. Last error: {last_error}")
