import { useState, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { Send, Sparkles } from 'lucide-react';
import MessageList from '../components/chat/MessageList.tsx';
import Turn from '../components/blocks/Turn.tsx';
import fullMessageFixture from '../fixtures/full-message.json';
import type { Message as SchemaMessage } from '../../../../packages/schema/blocks.ts';
import { useSession } from '../lib/auth.ts';
import './Chat.css';

const SUGGESTIONS = [
  "Analyze our Q3 churn data and recommend a retention strategy",
  "Compare our pricing vs top 3 competitors in the EMEA market",
  "Identify the top 5 at-risk enterprise accounts this quarter",
  "Summarize our product adoption KPIs and flag weak segments",
];

interface Report {
  id: number;
  title: string;
  description: string;
  agents: string[];
  date: string;
  size: string;
}

interface ChatMessage {
  id: number;
  role: string;
  content?: string;
  type?: string;
  agentsUsed?: string[];
  workflow?: { step: string; status: string }[];
  insight?: string;
  kpis?: { label: string; value: string; trend: string; trendValue: string }[];
  chartData?: { month: string; value: number }[];
  tableData?: { headers: string[]; rows: string[][] };
  recommendations?: { title: string; description: string; tag?: string }[];
  reportTitle?: string;
}

// Store generated reports globally (simulate shared state without Redux)
export const generatedReports: Report[] = [];

const Chat = () => {
  const location = useLocation();
  const { data: user } = useSession();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  // Reset chat when "New Chat" button is pressed (it passes a fresh reset key)
  useEffect(() => {
    setMessages([]);
    setInputText('');
  }, [location.state?.reset]);

  const sendMessage = (text?: string) => {
    const query = text || inputText;
    if (!query.trim() || isLoading) return;
    setInputText('');

    const userMsg: ChatMessage = { id: Date.now(), role: 'user', content: query };
    setMessages(prev => [...prev, userMsg]);
    setIsLoading(true);

    // Simulate AI response
    setTimeout(() => {
      const responseMsg: ChatMessage = {
        id: Date.now() + 1,
        role: 'system',
        type: 'complex',
        agentsUsed: ['Search', 'Data Analyst', 'Strategy'],
        workflow: [
          { step: 'Retrieving relevant data', status: 'done' },
          { step: 'Running analysis', status: 'done' },
          { step: 'Generating strategic recommendations', status: 'done' },
        ],
        insight: `Based on an analysis of your query — "${query}" — here are the key findings and strategic recommendations from your enterprise data.`,
        kpis: [
          { label: 'Accounts Analyzed', value: '1,240', trend: 'up', trendValue: '+8%' },
          { label: 'Avg Engagement Score', value: '74%', trend: 'up', trendValue: '+3%' },
          { label: 'Risk Index', value: '2.1', trend: 'down', trendValue: '-0.4' },
        ],
        chartData: [
          { month: 'Jan', value: 2.8 },
          { month: 'Feb', value: 3.1 },
          { month: 'Mar', value: 2.5 },
          { month: 'Apr', value: 3.9 },
          { month: 'May', value: 4.2 },
        ],
        tableData: {
          headers: ['Segment', 'Score', 'Status'],
          rows: [
            ['Enterprise', '82%', 'Healthy'],
            ['Mid-Market', '67%', 'At Risk'],
            ['SMB', '54%', 'Critical'],
          ],
        },
        recommendations: [
          {
            title: 'Address Mid-Market Drop-off',
            description: 'Deploy targeted outreach to mid-market accounts showing usage decline. Assign CSM calls within 7 days.',
            tag: 'Ops',
          },
          {
            title: 'SMB Onboarding Revamp',
            description: 'Introduce a guided onboarding flow with automated nudges for SMB tier to improve 30-day activation.',
            tag: 'Product',
          },
        ],
        reportTitle: query.length > 50 ? query.substring(0, 50) + '...' : query,
      };

      // Save to global reports list
      generatedReports.unshift({
        id: Date.now(),
        title: responseMsg.reportTitle || query,
        description: `Analysis generated for: ${query}`,
        agents: responseMsg.agentsUsed || [],
        date: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }),
        size: '1.2 MB PDF',
      });

      setMessages(prev => [...prev, responseMsg]);
      setIsLoading(false);
    }, 2000);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const isFixture = new URLSearchParams(location.search).get('fixture') === '1';
  if (isFixture) {
    return (
      <Turn
        question="What drove Q3 churn?"
        timestamp="10:14"
        message={fullMessageFixture as unknown as SchemaMessage}
      />
    );
  }

  const isEmpty = messages.length === 0;

  return (
    <div className="chat-page">
      {/* Empty state with greeting + suggestions */}
      {isEmpty && !isLoading && (
        <div className="chat-empty-state">
          <div className="empty-greeting">
            <div className="greeting-icon"><Sparkles size={28} /></div>
            <h2>{user?.email || 'Workspace'}</h2>
            <p>Ask ESA anything about your business data, market research, or strategic direction. Try one of these to get started:</p>
          </div>
          <div className="suggestion-grid">
            {SUGGESTIONS.map((s, i) => (
              <button key={i} className="suggestion-card" onClick={() => sendMessage(s)}>
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Messages */}
      {!isEmpty && (
        <div className="chat-messages-container">
          <MessageList messages={messages} />
          {isLoading && (
            <div className="ai-thinking">
              <div className="thinking-dots">
                <span /><span /><span />
              </div>
              <span className="thinking-label">ESA is analyzing your query…</span>
            </div>
          )}
        </div>
      )}

      {/* Loading state when empty still */}
      {isEmpty && isLoading && (
        <div className="chat-messages-container">
          <div className="ai-thinking">
            <div className="thinking-dots"><span /><span /><span /></div>
            <span className="thinking-label">ESA is analyzing your query…</span>
          </div>
        </div>
      )}

      {/* Input */}
      <div className="chat-input-container">
        <div className="chat-input-wrapper">
          <textarea
            className="chat-textarea"
            placeholder="Ask ESA a question, request an analysis, or summarize a document..."
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
          />
          <button
            className="send-btn"
            onClick={() => sendMessage()}
            disabled={!inputText.trim() || isLoading}
          >
            <Send size={16} />
          </button>
        </div>
        <div className="input-hint">
          ESA uses multi-agent intelligence. Responses may take a moment for complex analysis.
        </div>
      </div>
    </div>
  );
};

export default Chat;
