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
  { cmd: '/brief', label: 'Generate a decision brief' },
  { cmd: '/chart', label: 'Create a visual exhibit' },
  { cmd: '/compare', label: 'Compare segments or periods' },
  { cmd: '/watch', label: 'Monitor metric on a schedule' },
];

const MAX_CHARS = 4000;

const Composer = ({
  isRunning,
  onSend,
  onCancel,
  onFilesDropped,
  sources = [],
  prefill,
}: ComposerProps) => {
  const [text, setText] = useState('');
  const [scopedSources, setScopedSources] = useState<string[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (prefill) {
      setText(prefill.slice(0, MAX_CHARS));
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
    const prefix = scopedSources.length > 0 ? `${scopedSources.map((s) => `@${s}`).join(' ')} ` : '';
    const finalPrompt = trimmed.startsWith('@') ? trimmed : `${prefix}${trimmed}`;
    onSend(finalPrompt.slice(0, MAX_CHARS));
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
    if ((e.key === 'Enter' && !e.shiftKey) || (e.key === 'Enter' && (e.metaKey || e.ctrlKey))) {
      e.preventDefault();
      handleSend();
    }
  };

  const insertSlash = (cmd: string) => {
    setText(`${cmd} `);
    textareaRef.current?.focus();
  };

  const insertSource = (name: string) => {
    setScopedSources((prev) => (prev.includes(name) ? prev : [...prev, name]));
    const parts = text.split(/\s+/);
    parts.pop();
    setText(parts.join(' ') + (parts.length > 0 ? ' ' : ''));
    textareaRef.current?.focus();
  };

  return (
    <div
      className={`ledger-composer ${dragOver ? 'drag-over' : ''}`}
      style={{ maxWidth: 'var(--col)', width: '100%' }}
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
      {scopedSources.length > 0 && (
        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginBottom: '6px' }}>
          {scopedSources.map((src) => (
            <span
              key={src}
              className="mono"
              style={{
                fontSize: '11px',
                border: '1px solid var(--rule)',
                borderRadius: 'var(--radius)',
                padding: '2px 6px',
                background: 'var(--paper)',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '4px',
              }}
            >
              @{src}
              <button
                type="button"
                aria-label={`Remove ${src}`}
                className="btn-ghost"
                style={{ padding: 0, fontSize: '11px' }}
                onClick={() => setScopedSources((prev) => prev.filter((x) => x !== src))}
              >
                x
              </button>
            </span>
          ))}
        </div>
      )}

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

      {showAt && sources.length > 0 && (
        <div className="composer-popover" role="listbox" aria-label="Sources">
          {sources
            .filter((s) => s.name.toLowerCase().includes(lastToken.slice(1).toLowerCase()))
            .map((s) => (
              <button
                key={s.id}
                type="button"
                className="composer-popover-item"
                onClick={() => insertSource(s.name)}
              >
                <span className="mono">@{s.name}</span>
              </button>
            ))}
        </div>
      )}

      <textarea
        ref={textareaRef}
        rows={2}
        maxLength={MAX_CHARS}
        value={text}
        onChange={(e) => {
          setText(e.target.value.slice(0, MAX_CHARS));
          adjustHeight();
        }}
        onKeyDown={handleKeyDown}
        placeholder="Ask a question. Use @ to scope a source or / for commands."
        aria-label="Ask a question"
      />

      <div className="composer-bar">
        <span className="composer-hint">
          Enter to send · Shift+Enter for newline · Esc to stop
          {text.length >= 3200 ? ` · ${text.length}/${MAX_CHARS}` : ''}
        </span>
        {isRunning ? (
          <button type="button" className="btn-ghost" onClick={onCancel}>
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
