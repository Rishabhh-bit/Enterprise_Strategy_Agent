import { useEffect, useRef } from 'react';
import MessageRenderer from './MessageRenderer';

const MessageList = ({ messages }) => {
  const scrollRef = useRef(null);

  // Auto-scroll to bottom when messages change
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
