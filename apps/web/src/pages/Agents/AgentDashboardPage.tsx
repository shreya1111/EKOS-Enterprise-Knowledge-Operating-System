import React, { useState } from 'react';
import { Layout } from '@/components/Layout/Layout';
import { AgentActivityPanel } from '@/components/Agents/AgentActivityPanel';
import { useAgentStore } from '@/stores/agentStore';
import { agentService, AgentMessage } from '@/services/agentService';

export const AgentDashboardPage: React.FC = () => {
  const {
    currentSessionId, messages, isSending, error,
    setCurrentSession, addMessage, setSending, setError, setActiveRun,
    activeExecutionTrace, activeToolCalls, activeAgentOutputs,
  } = useAgentStore();

  const [input, setInput] = useState('');
  const scrollRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const message = input.trim();
    if (!message || isSending) return;

    const userMessage: AgentMessage = {
      id: `temp-${Date.now()}`, session_id: currentSessionId || '', role: 'user',
      content: message, created_at: new Date().toISOString(),
    };
    addMessage(userMessage);
    setInput('');
    setSending(true);
    setError(null);

    try {
      const response = await agentService.chat({ message, session_id: currentSessionId || undefined });

      if (!currentSessionId) setCurrentSession(response.session_id);

      addMessage({
        id: response.message_id, session_id: response.session_id, role: 'assistant',
        content: response.answer, plan: response.tasks, agent_outputs: response.agent_outputs,
        tool_calls: response.tool_calls, citations: response.citations,
        compliance_flags: response.compliance_flags, created_at: new Date().toISOString(),
      });

      setActiveRun(response.execution_trace, response.tool_calls, response.agent_outputs);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Agent request failed');
    } finally {
      setSending(false);
    }
  };

  return (
    <Layout>
      <div className="flex flex-col lg:flex-row gap-4 h-[calc(100vh-140px)]">
        <div className="flex-1 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
          <div className="px-4 py-3 border-b border-gray-200">
            <h1 className="font-semibold text-gray-900">Multi-Agent Assistant</h1>
            <p className="text-xs text-gray-500">
              Ask complex questions. A planner breaks your query into tasks handled by specialist
              agents (research, search, knowledge graph, compliance) before a reviewed answer is composed.
            </p>
          </div>

          <div ref={scrollRef} className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center text-gray-500 px-8">
                <svg className="w-12 h-12 text-gray-300 mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                <p>Ask a question that needs reasoning across documents and organizational structure.</p>
              </div>
            )}

            {messages.map((message) => (
              <div key={message.id} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[75%] rounded-lg px-4 py-2.5 text-sm ${
                    message.role === 'user' ? 'bg-primary-600 text-white' : 'bg-gray-100 text-gray-900'
                  }`}
                >
                  <p className="whitespace-pre-wrap">{message.content}</p>
                  {message.plan && message.plan.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-gray-200/50 flex flex-wrap gap-1">
                      {message.plan.map((task) => (
                        <span key={task.id} className="text-[10px] px-1.5 py-0.5 rounded bg-white/50 text-gray-600">
                          {task.agent}
                        </span>
                      ))}
                    </div>
                  )}
                  {message.compliance_flags && message.compliance_flags.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-yellow-200 text-xs text-yellow-800">
                      ⚠ {message.compliance_flags.join('; ')}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {isSending && (
              <div className="flex justify-start">
                <div className="bg-gray-100 rounded-lg px-4 py-2.5 text-sm text-gray-500">
                  Coordinating agents...
                </div>
              </div>
            )}
          </div>

          {error && (
            <div className="mx-4 mb-2 px-3 py-2 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSend} className="p-4 border-t border-gray-200 flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question requiring multi-step reasoning..."
              disabled={isSending}
              className="flex-1 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={isSending || !input.trim()}
              className="px-4 py-2 text-sm font-medium text-white bg-primary-600 rounded-lg hover:bg-primary-700 disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </div>

        <AgentActivityPanel
          executionTrace={activeExecutionTrace}
          toolCalls={activeToolCalls}
          agentOutputs={activeAgentOutputs}
        />
      </div>
    </Layout>
  );
};
