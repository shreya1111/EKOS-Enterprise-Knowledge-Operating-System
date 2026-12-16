import React from 'react';
import { ExecutionTraceEntry, ToolCall } from '@/services/agentService';

interface AgentActivityPanelProps {
  executionTrace: ExecutionTraceEntry[];
  toolCalls: ToolCall[];
  agentOutputs: Record<string, string>;
}

const STATUS_COLORS: Record<string, string> = {
  started: 'bg-blue-100 text-blue-700',
  completed: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  retried: 'bg-yellow-100 text-yellow-700',
};

/** Combined Agent Activity Panel: Execution Timeline + Tool Call Viewer + Reasoning Viewer. */
export const AgentActivityPanel: React.FC<AgentActivityPanelProps> = ({ executionTrace, toolCalls, agentOutputs }) => {
  const [tab, setTab] = React.useState<'timeline' | 'tools' | 'reasoning'>('timeline');

  return (
    <div className="w-96 bg-white border border-gray-200 rounded-lg flex flex-col h-[600px]">
      <div className="flex border-b border-gray-200">
        {(['timeline', 'tools', 'reasoning'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 px-3 py-2 text-xs font-medium capitalize ${
              tab === t ? 'text-primary-700 border-b-2 border-primary-600' : 'text-gray-500 hover:text-gray-700'
            }`}
          >
            {t === 'timeline' ? 'Execution Timeline' : t === 'tools' ? 'Tool Calls' : 'Reasoning'}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {tab === 'timeline' && (
          executionTrace.length === 0 ? (
            <p className="text-xs text-gray-400 text-center mt-8">No execution trace yet. Send a message to start.</p>
          ) : (
            executionTrace.map((entry, idx) => (
              <div key={idx} className="border border-gray-100 rounded-lg p-2.5">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-semibold text-gray-800 capitalize">{entry.node_name.replace(/_/g, ' ')}</span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded ${STATUS_COLORS[entry.status] || 'bg-gray-100 text-gray-600'}`}>
                    {entry.status}
                  </span>
                </div>
                {entry.output_summary && <p className="text-xs text-gray-600 line-clamp-2">{entry.output_summary}</p>}
                {entry.error_message && <p className="text-xs text-red-600">{entry.error_message}</p>}
                <p className="text-[10px] text-gray-400 mt-1">{entry.duration_ms}ms</p>
              </div>
            ))
          )
        )}

        {tab === 'tools' && (
          toolCalls.length === 0 ? (
            <p className="text-xs text-gray-400 text-center mt-8">No tool calls recorded yet.</p>
          ) : (
            toolCalls.map((call, idx) => (
              <div key={idx} className="border border-gray-100 rounded-lg p-2.5">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-mono font-semibold text-primary-700">{call.tool_name}</span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded ${call.success ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                    {call.success ? 'success' : 'failed'}
                  </span>
                </div>
                <p className="text-[10px] text-gray-400 mb-1">by {call.agent}</p>
                <p className="text-xs text-gray-600">{call.result_summary}</p>
                <p className="text-[10px] text-gray-400 mt-1">{call.duration_ms}ms</p>
              </div>
            ))
          )
        )}

        {tab === 'reasoning' && (
          Object.keys(agentOutputs).length === 0 ? (
            <p className="text-xs text-gray-400 text-center mt-8">No agent reasoning captured yet.</p>
          ) : (
            Object.entries(agentOutputs).map(([agent, output]) => (
              <div key={agent} className="border border-gray-100 rounded-lg p-2.5">
                <p className="text-xs font-semibold text-gray-800 capitalize mb-1">{agent.replace(/_/g, ' ')}</p>
                <p className="text-xs text-gray-600">{output}</p>
              </div>
            ))
          )
        )}
      </div>
    </div>
  );
};
