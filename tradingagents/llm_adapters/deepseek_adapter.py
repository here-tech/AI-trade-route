import os
import json
from typing import Any, Dict, List, Optional, Union, Iterator, AsyncIterator, Sequence
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.callbacks.manager import CallbackManagerForLLMRun, AsyncCallbackManagerForLLMRun
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field, SecretStr
from tradingagents.config.config_manager import ConfigManager

class ChatDeepSeek(BaseChatModel):
    """DeepSeek 大模型的 LangChain 适配器"""

    # 模型配置 - 从models.json读取，不使用硬编码默认值
    model: str = Field(default=None, description="DeepSeek 模型名称")
    base_url: str = Field(default=None, description="DeepSeek API 基础URL")
    api_key: Optional[SecretStr] = Field(default=None, description="")
    temperature: float = Field(default=None, description="生成温度")
    max_tokens: int = Field(default=None, description="最大生成token数")
    top_p: float = Field(default=0.9, description="核采样参数")

    _client: Any = None

    def __init__(self, model: str = None, base_url: str = None, api_key: str = None, 
                 temperature: float = None, max_tokens: int = None, **kwargs):
        super().__init__(**kwargs)
        
        # 优先使用传入的参数，否则从配置文件读取
        config_manager = ConfigManager()
        models = config_manager.load_models()
        
        # 匹配models.json中的DeepSeek配置
        deepseek_config = next((m for m in models 
            if m.provider == 'deepseek-r1' and m.enabled), None)
        
        if not deepseek_config:
            raise ValueError(
                "未找到启用的DeepSeek配置。请检查config/models.json文件中是否存在provider为'deepseek-r1'且enabled为true的配置。"
            )
        
        # 设置配置参数，优先使用传入参数，否则使用配置文件中的值
        self.model = model or deepseek_config.model_name
        self.base_url = base_url or deepseek_config.base_url
        self.temperature = temperature if temperature is not None else deepseek_config.temperature
        self.max_tokens = max_tokens if max_tokens is not None else deepseek_config.max_tokens
        
        # API密钥处理
        if api_key:
            self.api_key = SecretStr(api_key)
        elif deepseek_config.api_key:
            self.api_key = SecretStr(deepseek_config.api_key)
        else:
            self.api_key = SecretStr("EMPTY")  # 本地部署默认值
        
        # 验证必要配置
        if not self.base_url:
            raise ValueError("base_url配置缺失，请在config/models.json中配置DeepSeek的base_url")
        if not self.model:
            raise ValueError("model配置缺失，请在config/models.json中配置DeepSeek的model_name")
        
        # 初始化OpenAI兼容客户端
        from openai import OpenAI
        self._client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_key.get_secret_value()
        )

    @property
    def _llm_type(self) -> str:
        return "deepseek"

    def _convert_messages_to_deepseek_format(self, messages: List[BaseMessage]) -> List[Dict[str, str]]:
        """将 LangChain 消息格式转换为 DeepSeek 格式"""
        deepseek_messages = []
        for message in messages:
            if isinstance(message, SystemMessage):
                role = "system"
            elif isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                role = "user"
            content = message.content
            if isinstance(content, list):
                text_content = ""
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        text_content += item.get("text", "")
                content = text_content
            deepseek_messages.append({
                "role": role,
                "content": str(content)
            })
        return deepseek_messages

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """生成聊天回复"""
        deepseek_messages = self._convert_messages_to_deepseek_format(messages)
        request_params = {
            "model": self.model,
            "messages": deepseek_messages,
            "result_format": "message",
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
        }
        if stop:
            request_params["stop"] = stop
        request_params.update(kwargs)
        try:
            # 使用OpenAI兼容客户端调用本地DeepSeek
            response = self._client.chat.completions.create(
                model=self.model,
                messages=deepseek_messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=self.top_p,
                stop=stop,
                **kwargs
            )
            
            if response.choices and len(response.choices) > 0:
                message_content = response.choices[0].message.content
                ai_message = AIMessage(content=str(message_content))
                generation = ChatGeneration(message=ai_message)
                return ChatResult(generations=[generation])
            else:
                raise Exception("DeepSeek API returned empty response")
        except Exception as e:
            raise Exception(f"Error calling DeepSeek API: {str(e)}")

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop, run_manager, **kwargs)

    def bind_tools(
        self,
        tools: Sequence[Union[Dict[str, Any], type, BaseTool]],
        **kwargs: Any,
    ) -> "ChatDeepSeek":
        formatted_tools = []
        for tool in tools:
            if hasattr(tool, "name") and hasattr(tool, "description"):
                formatted_tools.append({
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": getattr(tool, "args_schema", {})
                })
            elif isinstance(tool, dict):
                formatted_tools.append(tool)
            else:
                try:
                    formatted_tools.append(convert_to_openai_tool(tool))
                except Exception:
                    pass
        new_instance = self.__class__(
            model=self.model,
            api_key=self.api_key,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            top_p=self.top_p,
            **kwargs
        )
        new_instance._tools = formatted_tools
        return new_instance

    @property
    def _identifying_params(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
        }