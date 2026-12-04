import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAgentChatStore } from '../agent-chat-store';

vi.mock('../../api/agent', () => ({
  agentApi: {
    getChatSessions: vi.fn(async () => []),
    getChatSessionMessages: vi.fn(async () => []),
    resolveAnalysisSession: vi.fn(),
    chatStream: vi.fn(),
  },
}));

const { agentApi } = await import('../../api/agent');

const encoder = new TextEncoder();

function createStreamResponse(lines: string[]) {
  return new Response(
    new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(lines.join('\n')));
        controller.close();
      },
    }),
    {
      status: 200,
      headers: { 'Content-Type': 'text/event-stream' },
    },
  );
}

function createDeferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  localStorage.clear();
  useAgentChatStore.setState({
    messages: [],
    loading: false,
    progressSteps: [],
    sessionId: 'session-test',
    sessions: [],
    sessionsLoading: false,
    chatError: null,
    currentRoute: '/chat',
    completionBadge: false,
    hasInitialLoad: true,
    abortController: null,
  });
  vi.clearAllMocks();
});

describe('agentChatStore.resetDeletedSession', () => {
  it('clears the deleted session and aborts its in-flight stream', () => {
    const controller = new AbortController();
    useAgentChatStore.setState({
      messages: [{ id: 'm1', role: 'user', content: 'Old message' }],
      loading: true,
      progressSteps: [{ type: 'thinking' }],
      abortController: controller,
    });

    useAgentChatStore.getState().resetDeletedSession();

    const state = useAgentChatStore.getState();
    expect(controller.signal.aborted).toBe(true);
    expect(state.sessionId).not.toBe('session-test');
    expect(localStorage.getItem('dsa_chat_session_id')).toBe(state.sessionId);
    expect(state.messages).toEqual([]);
    expect(state.progressSteps).toEqual([]);
    expect(state.loading).toBe(false);
    expect(state.abortController).toBeNull();
  });
});

describe('agentChatStore.startStream', () => {
  const analysisTopic = {
    stock_code: '600519',
    strategy_id: 'bull_trend',
    prompt_variants: ['Use strategy Bullish trend to analyze stock 600519'],
  };

  it.each([true, false])(
    'routes a generated prompt to its topic history (existing: %s)',
    async (existing) => {
      useAgentChatStore.setState({
        messages: [{ id: 'unrelated', role: 'assistant', content: 'Different topic' }],
        sessions: existing
          ? [
              {
                session_id: 'topic-session',
                title: analysisTopic.prompt_variants[0],
                message_count: 2,
                created_at: null,
                last_active: null,
              },
            ]
          : [],
      });
      const history = existing
        ? [
            {
              id: '1',
              role: 'user' as const,
              content: analysisTopic.prompt_variants[0],
              created_at: null,
            },
            { id: '2', role: 'assistant' as const, content: 'Earlier answer', created_at: null },
          ]
        : [];
      vi.mocked(agentApi.resolveAnalysisSession).mockResolvedValue({
        session_id: 'topic-session',
        messages: history,
      });
      const saved = [
        ...history,
        { id: '3', role: 'user', content: analysisTopic.prompt_variants[0], created_at: null },
        {
          id: '4',
          role: 'assistant',
          content: 'New answer',
          created_at: null,
          ai_model: 'openai/topic',
          temperature: 0.4,
        },
      ];
      vi.mocked(agentApi.chatStream).mockImplementation(async (payload) => {
        expect(payload.session_id).toBe('topic-session');
        expect(useAgentChatStore.getState().messages.map((m) => m.content)).toEqual([
          ...history.map((m) => m.content),
          analysisTopic.prompt_variants[0],
        ]);
        expect(useAgentChatStore.getState().sessions).toHaveLength(1);
        return createStreamResponse([
          `data: ${JSON.stringify({
            type: 'done',
            success: true,
            content: 'New answer',
            messages: saved,
          })}`,
        ]);
      });

      await useAgentChatStore.getState().startStream({
        message: analysisTopic.prompt_variants[0],
        analysis_topic: analysisTopic,
      });

      expect(useAgentChatStore.getState().messages.at(-1)).toMatchObject({
        aiModel: 'openai/topic',
        temperature: 0.4,
      });
      expect(agentApi.resolveAnalysisSession).toHaveBeenCalledWith(analysisTopic, {
        signal: expect.any(AbortSignal),
      });
      expect(useAgentChatStore.getState().sessionId).toBe('topic-session');
      expect(localStorage.getItem('dsa_chat_session_id')).toBe('topic-session');
      expect(useAgentChatStore.getState().messages.map((m) => m.content)).toEqual(
        saved.map((m) => m.content),
      );
    },
  );

  it('does not send or append to unrelated history when topic resolution fails', async () => {
    const messages = [{ id: 'old', role: 'assistant' as const, content: 'Existing topic' }];
    useAgentChatStore.setState({ messages });
    vi.mocked(agentApi.resolveAnalysisSession).mockRejectedValue(new Error('Topic lookup failed'));

    await useAgentChatStore.getState().startStream({
      message: analysisTopic.prompt_variants[0],
      analysis_topic: analysisTopic,
    });

    expect(agentApi.chatStream).not.toHaveBeenCalled();
    expect(useAgentChatStore.getState().messages).toEqual(messages);
    expect(useAgentChatStore.getState().chatError?.rawMessage).toBe('Topic lookup failed');
    expect(useAgentChatStore.getState().loading).toBe(false);
  });

  it('ignores a topic lookup that finishes after the user switches history', async () => {
    const pending = createDeferred<{ session_id: string; messages: [] }>();
    vi.mocked(agentApi.resolveAnalysisSession).mockReturnValue(pending.promise);
    const stream = useAgentChatStore.getState().startStream({
      message: analysisTopic.prompt_variants[0],
      analysis_topic: analysisTopic,
    });
    await useAgentChatStore.getState().switchSession('another-history');
    pending.resolve({ session_id: 'topic-session', messages: [] });
    await stream;

    expect(agentApi.chatStream).not.toHaveBeenCalled();
    expect(useAgentChatStore.getState().sessionId).toBe('another-history');
  });

  it.each([true, false])(
    'uses the persisted latest-five-turn snapshot (success: %s)',
    async (success) => {
      const history = Array.from({ length: 6 }, (_, index) => [
        {
          id: `${index}-u`,
          role: 'user' as const,
          content: analysisTopic.prompt_variants[0],
          created_at: null,
        },
        {
          id: `${index}-a`,
          role: 'assistant' as const,
          content: `Answer ${index}`,
          created_at: null,
        },
      ]).flat();
      vi.mocked(agentApi.resolveAnalysisSession).mockResolvedValue({
        session_id: 'topic-session',
        messages: history.slice(0, 10),
      });
      vi.mocked(agentApi.chatStream).mockResolvedValue(
        createStreamResponse([
          `data: ${JSON.stringify({
            type: 'done',
            success,
            content: 'Answer 5',
            error: success ? null : 'Analysis failed',
            messages: history.slice(2),
          })}`,
        ]),
      );

      await useAgentChatStore.getState().startStream({
        message: analysisTopic.prompt_variants[0],
        analysis_topic: analysisTopic,
      });

      const state = useAgentChatStore.getState();
      expect(state.messages).toHaveLength(10);
      expect(state.messages.filter((m) => m.role === 'assistant').map((m) => m.content)).toEqual([
        'Answer 1',
        'Answer 2',
        'Answer 3',
        'Answer 4',
        'Answer 5',
      ]);
      expect(state.chatError === null).toBe(success);
    },
  );

  it('appends the user message and final assistant message from the SSE stream', async () => {
    vi.mocked(agentApi.chatStream).mockResolvedValue(
      createStreamResponse([
        'data: {"type":"thinking","step":1,"message":"分析中"}',
        'data: {"type":"tool_done","tool":"quote","display_name":"行情","success":true,"duration":0.3}',
        'data: {"type":"done","success":true,"content":"最终分析结果","ai_model":"openai/example","temperature":0}',
      ]),
    );

    await useAgentChatStore
      .getState()
      .startStream({ message: '分析茅台', session_id: 'session-test' }, { skillName: '趋势技能' });

    const state = useAgentChatStore.getState();
    expect(state.loading).toBe(false);
    expect(state.chatError).toBeNull();
    expect(state.messages).toHaveLength(2);
    expect(state.messages[0]).toMatchObject({
      role: 'user',
      content: '分析茅台',
      skillName: '趋势技能',
    });
    expect(state.messages[1]).toMatchObject({
      role: 'assistant',
      content: '最终分析结果',
      skillName: '趋势技能',
      aiModel: 'openai/example',
      temperature: 0,
    });

    expect(state.messages[1].thinkingSteps).toHaveLength(2);
    expect(state.progressSteps).toEqual([]);
  });

  it('restores persisted AI metadata when switching conversations', async () => {
    vi.mocked(agentApi.getChatSessionMessages).mockResolvedValue([
      {
        id: '1',
        role: 'assistant',
        content: 'answer',
        created_at: null,
        ai_model: 'openai/example',
        temperature: 0.3,
      },
    ]);

    await useAgentChatStore.getState().switchSession('saved-session');

    expect(useAgentChatStore.getState().messages[0]).toMatchObject({
      aiModel: 'openai/example',
      temperature: 0.3,
    });
  });

  it('preserves multiple selected skills on streamed user and assistant messages', async () => {
    vi.mocked(agentApi.chatStream).mockResolvedValue(
      createStreamResponse(['data: {"type":"done","success":true,"content":"多策略分析结果"}']),
    );

    await useAgentChatStore.getState().startStream(
      {
        message: '分析茅台',
        session_id: 'session-test',
        skills: ['bull_trend', 'ma_golden_cross'],
      },
      {
        skillNames: ['趋势分析', '均线金叉'],
      },
    );

    const state = useAgentChatStore.getState();
    expect(state.messages).toHaveLength(2);
    expect(state.messages[0]).toMatchObject({
      role: 'user',
      skills: ['bull_trend', 'ma_golden_cross'],
      skill: 'bull_trend',
      skillNames: ['趋势分析', '均线金叉'],
      skillName: '趋势分析、均线金叉',
    });
    expect(state.messages[1]).toMatchObject({
      role: 'assistant',
      content: '多策略分析结果',
      skills: ['bull_trend', 'ma_golden_cross'],
      skill: 'bull_trend',
      skillNames: ['趋势分析', '均线金叉'],
      skillName: '趋势分析、均线金叉',
    });
  });

  it('preserves parsed error details when done.success is false', async () => {
    vi.mocked(agentApi.chatStream).mockResolvedValue(
      createStreamResponse([
        'data: {"type":"done","success":false,"error":"Agent LLM: no effective primary model configured"}',
      ]),
    );

    await useAgentChatStore
      .getState()
      .startStream({ message: '分析茅台', session_id: 'session-test' }, { skillName: '趋势技能' });

    const state = useAgentChatStore.getState();
    expect(state.loading).toBe(false);
    expect(state.messages).toHaveLength(1);
    expect(state.chatError).toMatchObject({
      title: '系统没有配置可用的 LLM 模型',
      message: '请先在系统设置中配置主模型、可用渠道或相关 API Key 后再重试。',
      category: 'llm_not_configured',
      rawMessage: 'Agent LLM: no effective primary model configured',
    });
  });

  it('uses the same parser for SSE error events', async () => {
    vi.mocked(agentApi.chatStream).mockResolvedValue(
      createStreamResponse([
        'data: {"type":"error","message":"connect timeout while calling upstream provider"}',
      ]),
    );

    await useAgentChatStore
      .getState()
      .startStream({ message: '分析茅台', session_id: 'session-test' }, { skillName: '趋势技能' });

    const state = useAgentChatStore.getState();
    expect(state.loading).toBe(false);
    expect(state.messages).toHaveLength(1);
    expect(state.chatError).toMatchObject({
      title: '连接上游服务超时',
      message: '服务端访问外部依赖时超时，请稍后重试，或检查当前网络与代理设置。',
      category: 'upstream_timeout',
      rawMessage: 'connect timeout while calling upstream provider',
    });
  });

  it('falls back when SSE error fields are empty strings', async () => {
    vi.mocked(agentApi.chatStream).mockResolvedValue(
      createStreamResponse(['data: {"type":"error","error":"","message":"   ","content":""}']),
    );

    await useAgentChatStore
      .getState()
      .startStream({ message: '分析茅台', session_id: 'session-test' }, { skillName: '趋势技能' });

    const state = useAgentChatStore.getState();
    expect(state.loading).toBe(false);
    expect(state.messages).toHaveLength(1);
    expect(state.chatError).toMatchObject({
      title: '请求失败',
      message: '分析出错',
      category: 'unknown',
      rawMessage: '分析出错',
    });
  });
});

describe('agentChatStore.switchSession', () => {
  it('clears transient loading state when switching sessions during a stream', async () => {
    const ac = new AbortController();
    vi.mocked(agentApi.getChatSessionMessages).mockResolvedValue([
      { id: 'msg-2', role: 'assistant', content: '历史回复', created_at: null },
    ]);
    useAgentChatStore.setState({
      loading: true,
      progressSteps: [{ type: 'thinking', message: '正在制定分析路径...' }],
      abortController: ac,
      chatError: {
        title: '请求失败',
        message: '旧错误',
        category: 'unknown',
        rawMessage: '旧错误',
      },
    });

    await useAgentChatStore.getState().switchSession('session-2');

    const state = useAgentChatStore.getState();
    expect(ac.signal.aborted).toBe(true);
    expect(state.sessionId).toBe('session-2');
    expect(state.loading).toBe(false);
    expect(state.progressSteps).toEqual([]);
    expect(state.abortController).toBeNull();
    expect(state.chatError).toBeNull();
    expect(state.messages).toEqual([{ id: 'msg-2', role: 'assistant', content: '历史回复' }]);
  });

  it('does not let a late session history response overwrite the current session', async () => {
    const sessionA = createDeferred<
      Array<{
        id: string;
        role: 'user' | 'assistant';
        content: string;
        created_at: string | null;
      }>
    >();
    const sessionB = createDeferred<
      Array<{
        id: string;
        role: 'user' | 'assistant';
        content: string;
        created_at: string | null;
      }>
    >();
    vi.mocked(agentApi.getChatSessionMessages).mockImplementation((targetSessionId: string) => {
      if (targetSessionId === 'session-a') return sessionA.promise;
      if (targetSessionId === 'session-b') return sessionB.promise;
      return Promise.resolve([]);
    });

    const switchToA = useAgentChatStore.getState().switchSession('session-a');
    const switchToB = useAgentChatStore.getState().switchSession('session-b');

    sessionB.resolve([{ id: 'msg-b', role: 'assistant', content: 'B 回复', created_at: null }]);
    await switchToB;

    sessionA.resolve([{ id: 'msg-a', role: 'assistant', content: 'A 回复', created_at: null }]);
    await switchToA;

    const state = useAgentChatStore.getState();
    expect(state.sessionId).toBe('session-b');
    expect(state.messages).toEqual([{ id: 'msg-b', role: 'assistant', content: 'B 回复' }]);
  });
});
