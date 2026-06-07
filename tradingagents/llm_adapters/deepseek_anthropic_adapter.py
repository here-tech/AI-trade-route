#!/usr/bin/env python3
"""
ChatDeepSeekAnthropic - DeepSeek 云端 API 适配器 (Anthropic 协议)

直接通过 HTTP 请求调用 DeepSeek 的 Anthropic Messages API 端点。
不依赖 langchain-anthropic，避免依赖冲突。

配置读取优先级: 环境变量 > models.json > 默认值

环境变量:
    ANTHROPIC_AUTH_TOKEN: API 密钥
    ANTHROPIC_BASE_URL: API 端点地址
    ANTHROPIC_MODEL: 模型名称
    API_TIMEOUT_MS: 超时时间 (毫秒)
"""

import os
import json
import logging
from typing import Any, Dict, List, Optional, Sequence, Iterator, Union

import requests
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    BaseMessage, AIMessage, HumanMessage, SystemMessage, ToolMessage
)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


class ChatDeepSeekAnthropic(BaseChatModel):
    """DeepSeek Anthropic API 适配器

    通过 Anthropic Messages API 协议连接 DeepSeek 云端模型。
    直接使用 requests 库调用 HTTP API，无需额外依赖。

    环境变量:
        ANTHROPIC_AUTH_TOKEN: API 密钥
        ANTHROPIC_BASE_URL: API 端点地址
        ANTHROPIC_MODEL: 模型名称
        API_TIMEOUT_MS: 超时时间 (毫秒)
    """

    model: str = "deepseek-v4-flash"
    base_url: str = "https://api.deepseek.com/anthropic"
    api_key: str = ""
    temperature: float = 0.7
    max_tokens: int = 4096

    def __init__(self, model: str = None, base_url: str = None,
                 api_key: str = None, max_tokens: int = None,
                 temperature: float = None, **kwargs):
        """初始化 DeepSeek Anthropic 适配器

        配置优先级: 参数 > 环境变量 > models.json > 默认值
        """
        # 从环境变量读取
        env_api_key = os.getenv("ANTHROPIC_AUTH_TOKEN", "")
        env_base_url = os.getenv("ANTHROPIC_BASE_URL", "")
        env_model = os.getenv("ANTHROPIC_MODEL", "")
        env_timeout_ms = int(os.getenv("API_TIMEOUT_MS", "600000"))

        # 尝试从 models.json 读取配置
        config_model = None
        config_base_url = None
        config_max_tokens = None
        config_temperature = None
        try:
            from tradingagents.config.config_manager import ConfigManager
            config_manager = ConfigManager()
            models = config_manager.load_models()
            deepseek_config = next(
                (m for m in models if m.provider == 'deepseek-anthropic' and m.enabled),
                None
            )
            if deepseek_config:
                config_model = deepseek_config.model_name
                config_base_url = deepseek_config.base_url
                config_max_tokens = deepseek_config.max_tokens
                config_temperature = deepseek_config.temperature
        except Exception:
            pass

        # 确定最终参数
        final_model = model or env_model or config_model or "deepseek-v4-flash"
        final_base_url = base_url or env_base_url or config_base_url or "https://api.deepseek.com/anthropic"
        final_api_key = api_key or env_api_key or "EMPTY"
        final_max_tokens = max_tokens or config_max_tokens or 4096
        final_temperature = temperature if temperature is not None else (config_temperature or 0.7)
        final_timeout = (env_timeout_ms / 1000.0) if env_timeout_ms else 600.0

        if not final_base_url:
            raise ValueError(
                "DeepSeek Anthropic base_url 缺失。"
                "请设置环境变量 ANTHROPIC_BASE_URL 或在 config/models.json 中配置。"
            )

        super().__init__(
            model=final_model,
            api_key=final_api_key,
            temperature=final_temperature,
            max_tokens=final_max_tokens,
            **kwargs
        )
        self.model = final_model
        self.base_url = final_base_url.rstrip("/")
        self.api_key = final_api_key
        self.temperature = final_temperature
        self.max_tokens = final_max_tokens
        self._timeout = final_timeout

    @property
    def _llm_type(self) -> str:
        return "deepseek-anthropic"

    def _convert_message(self, message) -> Dict:
        """Convert a LangChain message to Anthropic API format."""
        if isinstance(message, SystemMessage):
            return {"role": "user", "content": str(message.content)}
        elif isinstance(message, HumanMessage):
            return {"role": "user", "content": str(message.content)}
        elif isinstance(message, AIMessage):
            msg = {"role": "assistant", "content": str(message.content)}
            return msg
        elif isinstance(message, ToolMessage):
            return {"role": "user", "content": str(message.content)}
        else:
            return {"role": "user", "content": str(message.content)}

    def _build_request_body(self, messages: List[BaseMessage]) -> Dict:
        """Build the request body for the Anthropic Messages API."""
        system_parts = []
        api_messages = []

        for msg in messages:
            if isinstance(msg, SystemMessage):
                system_parts.append(str(msg.content))
            else:
                api_messages.append(self._convert_message(msg))

        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": api_messages,
        }

        if system_parts:
            body["system"] = "\n".join(system_parts)

        if self.temperature is not None:
            body["temperature"] = self.temperature

        return body

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """调用 DeepSeek Anthropic API 生成回复"""
        body = self._build_request_body(messages)

        if stop:
            body["stop_sequences"] = stop

        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

        url = f"{self.base_url}/messages"

        try:
            response = requests.post(
                url,
                json=body,
                headers=headers,
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.Timeout:
            raise Exception(f"DeepSeek Anthropic API 请求超时 ({self._timeout}s): {url}")
        except requests.exceptions.RequestException as e:
            status = getattr(e.response, 'status_code', 'N/A')
            body_text = getattr(e.response, 'text', '') if e.response else ''
            raise Exception(f"DeepSeek Anthropic API 请求失败 (HTTP {status}): {e}\n{body_text[:500]}")

        # 解析响应
        content = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                content += block.get("text", "")

        if not content:
            # 尝试 fallback: Anthropic 格式的 stop_reason
            content = data.get("stop_reason", "no content received")

        ai_message = AIMessage(content=content)
        generation = ChatGeneration(message=ai_message)
        return ChatResult(generations=[generation])

    def _stream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[ChatGeneration]:
        """流式生成 (暂不支持，回退到非流式)"""
        result = self._generate(messages, stop, run_manager, **kwargs)
        yield result.generations[0]

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "base_url": self.base_url,
        }
