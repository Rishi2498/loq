"""
LLM Service
-----------

Central communication layer between LoqAI and Ollama.

Responsibilities
----------------
✓ Connect to Ollama
✓ Build messages
✓ Handle retries
✓ Handle streaming
✓ Handle JSON mode
✓ Measure response time
✓ Centralize all model communication

Every AI Agent must use this service.
"""

import time
from typing import List, Dict, Optional
from urllib import response

import ollama
from typing import Optional, List, Dict
from config.settings import settings
from utils.logger import logger
from utils.logger import LoggerService
from services import ai_providers, provider_config

logger = LoggerService.get_logger("LLM")

logger.info("Calling model: qwen3:8b")

class LLMService:

    def __init__(self):

        self.client = ollama.Client(
            host=settings.OLLAMA_HOST
        )

        logger.info("LLM Service initialized.")

    # ==========================================================
    # Provider routing (Settings -> AI Providers)
    # ==========================================================

    def _route(self, model: Optional[str]):
        """Return (provider, model, api_key) for this call.

        No saved default, or Ollama as default: Ollama behaviour is unchanged.
        Per-agent model names are preserved; only calls that use the default
        model name follow a model the user selected for Ollama.
        For a cloud provider every call uses that provider's selected model
        (per-agent Ollama model names do not exist there).
        """
        active = provider_config.get_active()

        if active is None or active.provider == "ollama":
            if active and active.model and model in (None, settings.DEFAULT_MODEL):
                model = active.model
            return "ollama", model or settings.DEFAULT_MODEL, None

        return active.provider, active.model, active.api_key

    # ==========================================================
    # Build Messages
    # ==========================================================

    def _build_messages(
        self,
        system_prompt: str,
        user_prompt: str,
        history: Optional[List[Dict]] = None,
    ) -> List[Dict]:

        messages = []

        # System Prompt

        messages.append(
            {
                "role": "system",
                "content": system_prompt
            }
        )

        # Conversation History

        if history:

            messages.extend(history)

        # Current User Prompt

        messages.append(
            {
                "role": "user",
                "content": user_prompt
            }
        )

        return messages

    # ==========================================================
    # Generic Generate Method
    # ==========================================================


    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        history: Optional[List[Dict]] = None,
        json_mode: bool = False,
        json_schema: Optional[Dict] = None,
        temperature: float = 0.2,
        think: Optional[bool] = None,
    ):

        provider, model, api_key = self._route(model)

        logger.info(f"Calling {provider} model: {model}")

        if provider != "ollama":
            return ai_providers.generate(
                provider,
                api_key,
                model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=json_mode or bool(json_schema),
                temperature=temperature,
            )

        messages = self._build_messages(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
        )

        extra = {} if think is None else {"think": think}

        response = self.client.chat(
            model=model,
            messages=messages,
            stream=False,
            format=(
                json_schema
                if json_schema
                else ("json" if json_mode else "")
            ),
            options={
                "temperature": temperature,
            },
            **extra,
        )

        return response["message"]["content"]

    def generate_stream(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        history: Optional[List[Dict]] = None,
        json_mode: bool = False,
        temperature: float = 0.2,
        think: Optional[bool] = None,
    ):

        provider, model, api_key = self._route(model)

        logger.info(f"Calling {provider} model: {model}")

        if provider != "ollama":
            yield from ai_providers.generate_stream(
                provider,
                api_key,
                model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=json_mode,
                temperature=temperature,
            )
            return

        messages = self._build_messages(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
        )

        extra = {} if think is None else {"think": think}

        response = self.client.chat(
            model=model,
            messages=messages,
            stream=True,
            format="json" if json_mode else "",
            options={
                "temperature": temperature,
            },
            **extra,
        )

        for chunk in response:

            if "message" in chunk:

                yield chunk["message"]["content"]

    # ==========================================================
    # Planner Model
    # ==========================================================

    def planner(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
    json_schema=None,
):

        if stream:
            return self.generate_stream(
                model=settings.PLANNER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=True,
                temperature=settings.PLANNER_TEMPERATURE,
            )
        
        return self.generate(
            model=settings.PLANNER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=True,
            json_schema=json_schema,
            temperature=settings.PLANNER_TEMPERATURE,
        )

    # ==========================================================
    # Coding Model
    # ==========================================================

    def coder(
        self,
        system_prompt: str,
        user_prompt: str,
        history=None,
        stream=False,
    ):

        if stream:
            return self.generate_stream(
                model=settings.CODER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=False,
                temperature=settings.CODER_TEMPERATURE,
            )

        return self.generate(
            model=settings.CODER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=False,
            temperature=settings.CODER_TEMPERATURE,
        )

    # ==========================================================
    # Reviewer Model
    # ==========================================================

    def reviewer(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
):

        if stream:
            return self.generate_stream(
                model=settings.REVIEWER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=True,
                temperature=settings.REVIEWER_TEMPERATURE,
            )

        return self.generate(
            model=settings.REVIEWER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=True,
            temperature=settings.REVIEWER_TEMPERATURE,
        )

    def fixer(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
):

        if stream:
            return self.generate_stream(
                model=settings.FIXER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=False,
                temperature=settings.CODER_TEMPERATURE,
            )

        return self.generate(
            model=settings.FIXER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=False,
            temperature=settings.CODER_TEMPERATURE,
        )
    # ==========================================================
    # Validator Model
    # ==========================================================

    def validator(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
):

        if stream:
            return self.generate_stream(
                model=settings.PLANNER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=True,
                temperature=0,
            )

        return self.generate(
            model=settings.PLANNER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=True,
            temperature=0,
        )
    
    def executor(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
):

        if stream:
            return self.generate_stream(
                model=settings.EXECUTOR_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=False,
                temperature=settings.EXECUTOR_TEMPERATURE,
            )

        return self.generate(
            model=settings.EXECUTOR_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=False,
            temperature=settings.EXECUTOR_TEMPERATURE,
        )
    # ==========================================================
    # Tester
    # ==========================================================

    def tester(
    self,
    system_prompt: str,
    user_prompt: str,
    history=None,
    stream=False,
):

        if stream:
            return self.generate_stream(
                model=settings.CODER_MODEL,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                history=history,
                json_mode=False,
                temperature=0.1,
            )

        return self.generate(
            model=settings.CODER_MODEL,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            json_mode=False,
            temperature=0.1,
        )