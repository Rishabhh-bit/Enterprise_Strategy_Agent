import { useEffect, useRef, useState } from 'react';
import './Composer.css';

interface ComposerProps {
  isRunning: boolean;
  onSend: (text: string) => void;
  onCancel: () => void;
  onFilesDropped?: (files: FileList) => void;
  sources?: Array<{ id: string; name: string }>;
  prefill?: string;
}

const SLASH_COMMANDS = [
  { cmd: '/analyze', label: 'Run tabular data analysis' },
  { cmd: '/brief', label: 'Generate a decision brief' },
  { cmd: '/search', label: 'Search indexed documents' },
];

const Composer = ({
  isRunning,
  onSend,
  onCancel,
  onFilesDropped,
  sources = [],
  prefill,
}: ComposerProps) => {
  const [text, setText] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (prefill) {
      setText(prefill);
      textareaRef.current?.focus();
    }
  }, [prefill]);

  const showSlash = text.startsWith('/');
  const lastToken = text.split(/\s+/).pop() ?? '';
  const showAt = lastToken.startsWith('@');

  const adjustHeight = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  };

  const handleSend = () => {
    const trimmed = text.trim();
    if (!trimmed || isRunning) return;
    onSend(trimmed);
    setText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Escape' && isRunning) {
      e.preventDefault();
      onCancel();
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const insertSlash = (cmd: string) => {
    setText(`${cmd} `);
    textareaRef.current?.focus();
  };

  const insertSource = (name: string) => {
    const parts = text.split(/\s+/);
    parts[parts.length - 1] = `@${name} `;
    setText(parts.join(' '));
    textareaRef.current?.focus();
  };

  return (
    <div
      className={`ledger-composer ${dragOver ? 'drag-over' : ''}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        if (e.dataTransfer.files.length > 0 && onFilesDropped) {
          onFilesDropped(e.dataTransfer.files);
        }
      }}
    >
      {showSlash && (
        <div className="composer-popover" role="listbox" aria-label="Commands">
          {SLASH_COMMANDS.map((item) => (
            <button
              key={item.cmd}
              type="button"
              className="composer-popover-item"
              onClick={() => insertSlash(item.cmd)}
            >
              <span className="mono">{item.cmd}</span> — {item.label}
            </button>
          ))}
        </div>
      )}

      {showAt && (
        <div className="composer-popover" role="listbox" aria-label="Sources">
          {sources.length === 0 ? (
            <div className="muted" style={{ padding: 'var(--s1) var(--s2)', fontSize: '12px' }}>
              No sources yet.
            </div>
          ) : (
            sources.map((src) => (
              <button
                key={src.id}
                type="button"
                className="composer-popover-item"
                onClick={() => insertSource(src.name)}
              >
                @{src.name}
              </button>
            ))
          )}
        </div>
      )}

      <textarea
        ref={textareaRef}
        className="composer-textarea"
        aria-label="Ask a question"
        placeholder="Ask a question. Use @ to scope a source or / for commands."
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          adjustHeight();
        }}
        onKeyDown={handleKeyDown}
        rows={2}
      />

      <div className="composer-bar">
        <span className="composer-hint">
          Enter to send · Shift+Enter for newline · Esc to stop
        </span>
        {isRunning ? (
          <button type="button" onClick={onCancel}>
            Stop
          </button>
        ) : (
          <button
            type="button"
            className="btn-primary"
            disabled={!text.trim()}
            onClick={handleSend}
          >
            Send
          </button>
        )}
      </div>
    </div>
  );
};

export default Composer;
