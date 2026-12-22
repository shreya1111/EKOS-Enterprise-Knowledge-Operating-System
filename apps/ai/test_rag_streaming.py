import asyncio
from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage
from rag.prompt.prompt_builder import PromptBuilder
from rag.models import SearchResultItem

async def test_rag_streaming():
    print('=== COMPLETE RAG STREAMING TEST ===')
    print()
    
    try:
        # Get provider
        provider = get_llm_provider(name='sambanova')
        
        print('1. RAG Prompt Building Test:')
        prompt_builder = PromptBuilder()
        
        # Create mock search results for RAG context
        mock_results = [
            SearchResultItem(
                chunk_id='chunk_1',
                document_id='doc_1',
                document_title='Company Handbook',
                chunk_text='Paris is the capital of France. It is known as the City of Light.',
                relevance_score=0.95,
                page_number=42,
                section='Geography',
                distance=0.1,
                metadata={'department': 'HR', 'author': 'Admin'}
            ),
            SearchResultItem(
                chunk_id='chunk_2',
                document_id='doc_2',
                document_title='Travel Guide',
                chunk_text='The Eiffel Tower is located in Paris and is one of the most visited monuments.',
                relevance_score=0.88,
                page_number=15,
                section='Landmarks',
                distance=0.2,
                metadata={'department': 'Travel', 'author': 'Tour Guide'}
            )
        ]
        
        # Build RAG messages
        messages = prompt_builder.build_messages(
            question='What is the capital of France and what is it known for?',
            context_results=mock_results,
            conversation_history=[]
        )
        
        print(f'   Messages built: {len(messages)}')
        print(f'   System prompt: {messages[0].content[:100]}...')
        print(f'   User prompt length: {len(messages[-1].content)} chars')
        print()
        
        # Test streaming with RAG context
        print('2. RAG Streaming Test:')
        print('   Starting RAG stream...')
        
        stream_content = ''
        tokens_received = 0
        citations_detected = False
        
        try:
            async for chunk in provider.stream(messages):
                if chunk.delta:
                    tokens_received += 1
                    stream_content += chunk.delta
                    
                    # Check for citations
                    if '[' in chunk.delta and ']' in chunk.delta:
                        citations_detected = True
                    
                    # Print first few tokens to show streaming
                    if tokens_received <= 5:
                        print(f'   Token #{tokens_received}: "{chunk.delta}"', end='', flush=True)
                    elif tokens_received == 6:
                        print('   ...', end='', flush=True)
                
                if chunk.is_final:
                    print(f'\n   Finish reason: {chunk.finish_reason}')
                    print(f'   Total tokens: {tokens_received}')
                    print(f'   Total content: {len(stream_content)} chars')
                    print(f'   Citations detected: {citations_detected}')
        
        except Exception as e:
            print(f'\n   ✗ RAG streaming failed: {type(e).__name__}: {e}')
            return False
        
        print()
        print('=== RAG STREAMING TEST RESULT ===')
        print(f'✓ RAG streaming successful: {tokens_received} tokens received')
        print(f'✓ Content length: {len(stream_content)} chars')
        print(f'✓ Citations: {citations_detected}')
        print(f'✓ First 100 chars: "{stream_content[:100]}..."')
        
        # Verify content contains answer about Paris
        if 'Paris' in stream_content or 'paris' in stream_content.lower():
            print('✓ Content verification: Paris mentioned (RAG working)')
        else:
            print('⚠️ Content verification: Paris not mentioned')
        
        return tokens_received > 0
        
    except Exception as e:
        print(f'\n✗ TEST FAILED: {type(e).__name__}: {e}')
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    result = asyncio.run(test_rag_streaming())
    print(f'\nFinal test result: {result}')