"""
DeepSeek thinking 模式兼容补丁。

ChatOpenAI 有两个缺失：
1. 不捕获 reasoning_content（响应中的 delta.reasoning_content 被丢弃）
2. 不回传 reasoning_content（请求中的 assistant.reasoning_content 被过滤）

本补丁通过继承 ChatOpenAI，覆盖 _convert_chunk_to_generation_chunk 和
_get_request_payload 两个方法，同时解决捕获和回传问题。
"""

import json

from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from langchain_openai import ChatOpenAI


class PatchedChatOpenAI(ChatOpenAI):
    """修复 DeepSeek thinking 模式下 reasoning_content 的捕获和回传。"""

    def _convert_chunk_to_generation_chunk(
        self,
        chunk: dict,
        default_chunk_class,
        base_generation_info,
    ) -> ChatGenerationChunk | None:
        """流式场景：捕获 delta.reasoning_content 到 additional_kwargs。"""
        generation_chunk = super()._convert_chunk_to_generation_chunk(
            chunk,
            default_chunk_class,
            base_generation_info,
        )
        if (choices := chunk.get("choices")) and generation_chunk:
            top = choices[0]
            if isinstance(generation_chunk.message, AIMessageChunk):
                if (
                    reasoning_content := top.get("delta", {}).get("reasoning_content")
                ) is not None:
                    generation_chunk.message.additional_kwargs["reasoning_content"] = (
                        reasoning_content
                    )
                elif (reasoning := top.get("delta", {}).get("reasoning")) is not None:
                    generation_chunk.message.additional_kwargs["reasoning_content"] = (
                        reasoning
                    )
        return generation_chunk

    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        """请求构建：回填 reasoning_content，处理 DeepSeek 消息格式兼容。"""
        # 保存原始 AIMessage 中的 reasoning_content
        reasoning_map = {}
        messages_input = (
            input_.to_messages() if hasattr(input_, "to_messages") else input_
        )
        for i, msg in enumerate(messages_input):
            if (
                isinstance(msg, AIMessage)
                and msg.additional_kwargs.get("reasoning_content")
            ):
                reasoning_map[i] = msg.additional_kwargs["reasoning_content"]

        # 调用父类完成标准转换
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        messages = payload.get("messages", [])

        # 为 assistant 消息回填 reasoning_content
        for i, msg in enumerate(messages):
            if msg.get("role") == "assistant" and i in reasoning_map:
                msg["reasoning_content"] = reasoning_map[i]

        # DeepSeek 兼容性：tool 消息 content 必须为字符串，assistant content 列表需拼接
        for msg in messages:
            if msg.get("role") == "tool" and isinstance(msg.get("content"), list):
                msg["content"] = json.dumps(msg["content"], ensure_ascii=False)
            elif msg.get("role") == "assistant" and isinstance(msg.get("content"), list):
                text_parts = [
                    block.get("text", "")
                    for block in msg["content"]
                    if isinstance(block, dict) and block.get("type") == "text"
                ]
                msg["content"] = "".join(text_parts) if text_parts else ""

        return payload
