import { useEffect, useRef } from 'react';
import MessageRenderer from './MessageRenderer.tsx';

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
}

interface MessageListProps {
  messages: ChatMessage[];
}

const MessageList = ({ messages }: MessageListProps) => {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages]);

  return (
    <div className="message-list">
      {messages.map((msg) => (
        <MessageRenderer key={msg.id} message={msg} />
      ))}
      <div ref={scrollRef} />
    </div>
  );
};

export default MessageList;
