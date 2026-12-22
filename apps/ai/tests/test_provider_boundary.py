"""Offline SDK contract. Neither the SDK nor a provider account is needed for transport."""
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch
import pytest
from rag.llm.base_provider import LLMMessage, LLMProviderError
from rag.llm.openai_compatible_provider import OpenAICompatibleProvider


def adapter():
    return OpenAICompatibleProvider(provider_name="sambanova", model="test-model", api_key="", max_retries=0)


@pytest.mark.asyncio
async def test_missing_credentials_do_not_construct_sdk_or_attempt_network():
    with patch("rag.llm.openai_compatible_provider.AsyncOpenAI") as sdk:
        provider = adapter()
        sdk.assert_not_called()
        assert not await provider.health_check()
        with pytest.raises(LLMProviderError, match="SAMBANOVA_API_KEY"):
            await provider.generate([])
        with pytest.raises(LLMProviderError, match="SAMBANOVA_API_KEY"):
            await anext(provider.stream([]))


@pytest.mark.asyncio
async def test_mocked_sdk_generation_and_streaming():
    async def events():
        yield Obj(choices=[])
        for word in ("Read ", "policy [1]."):
            yield Obj(choices=[Obj(delta=Obj(content=word), finish_reason=None)])
        yield Obj(choices=[Obj(delta=Obj(content=None), finish_reason="stop")])

    answer = Obj(choices=[Obj(message=Obj(content="Read policy [1]."), finish_reason="stop")], usage=None)
    create = AsyncMock(side_effect=[answer, events()])
    provider = adapter()
    provider.client = Obj(chat=Obj(completions=Obj(create=create)))
    messages = [LLMMessage(role="user", content="Which policy?")]
    response = await provider.generate(messages)
    chunks = [chunk async for chunk in provider.stream(messages)]
    assert response.content == "Read policy [1]."
    assert "".join(chunk.delta for chunk in chunks) == response.content
    assert chunks[-1].is_final
    assert create.await_args_list[0].kwargs["messages"] == [{"role": "user", "content": "Which policy?"}]
    assert create.await_args_list[1].kwargs["stream"] is True
