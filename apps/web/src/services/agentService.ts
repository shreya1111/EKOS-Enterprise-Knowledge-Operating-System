import { ragApi } from './searchService';

// Phase 4: Multi-Agent System API client.

export interface TaskSpec {
  id: string;
  agent: string;
  description: string;
  status: string;
}

export interface ToolCall {
  tool_name: string;
  agent: string;
  arguments: Record<string, unknown>;
  result_summary: string;
  success: boolean;
  duration_ms: number;
}

export interface ExecutionTraceEntry {
  node_name: string;
  status: string;
  input_summary?: string;
  output_summary?: string;
  error_message?: string;
  duration_ms: number;
}

export interface AgentChatRequest {
  message: string;
  session_id?: string;
  provider?: string;
  model?: string;
}

export interface AgentChatResponse {
  session_id: string;
  message_id: string;
  answer: string;
  tasks: TaskSpec[];
  agent_outputs: Record<string, string>;
  tool_calls: ToolCall[];
  citations: Array<Record<string, unknown>>;
  compliance_flags: string[];
  execution_trace: ExecutionTraceEntry[];
  errors: string[];
  latency_ms: number;
}

export interface AgentMessage {
  id: string;
  session_id: string;
  role: 'user' | 'assistant';
  content: string;
  plan?: TaskSpec[];
  agent_outputs?: Record<string, string>;
  tool_calls?: ToolCall[];
  citations?: Array<Record<string, unknown>>;
  compliance_flags?: string[];
  created_at: string;
}

export interface AgentSession {
  id: string;
  title?: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export const agentService = {
  async chat(request: AgentChatRequest): Promise<AgentChatResponse> {
    const response = await ragApi.post<AgentChatResponse>('/agents/chat', request);
    return response.data;
  },

  async plan(message: string): Promise<{ tasks: TaskSpec[] }> {
    const response = await ragApi.post('/agents/plan', { message });
    return response.data;
  },

  async execute(toolName: string, args: Record<string, unknown>) {
    const response = await ragApi.post('/agents/execute', { tool_name: toolName, arguments: args });
    return response.data;
  },

  async listTools(): Promise<{ tools: Array<{ name: string; description: string }> }> {
    const response = await ragApi.get('/agents/tools');
    return response.data;
  },

  async getHistory(sessionId: string): Promise<{ session: AgentSession; messages: AgentMessage[] }> {
    const response = await ragApi.get('/agents/history', { params: { session_id: sessionId } });
    return response.data;
  },

  async listSessions(page = 1, pageSize = 20): Promise<{ sessions: AgentSession[]; total: number }> {
    const response = await ragApi.get('/agents/sessions', { params: { page, page_size: pageSize } });
    return response.data;
  },

  async deleteHistory(sessionId: string): Promise<void> {
    await ragApi.delete('/agents/history', { params: { session_id: sessionId } });
  },
};
