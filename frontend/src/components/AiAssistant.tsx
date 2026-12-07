import React, { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Sparkles, X, Send, RotateCcw, AlertCircle } from 'lucide-react';
import api, { getErrorMessage } from '../services/api';
import { useAuthStore } from '../stores/authStore';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  error?: boolean;
}

interface AiStatus {
  available: boolean;
  provider: string;
  model: string | null;
  setup_hint: string | null;
}

const GREETING: Message = {
  role: 'assistant',
  content:
    "Hi! I'm Nexora Copilot. I can see a live snapshot of your workspace — deals, tasks, tickets and finances. What would you like to know?",
};

const SUGGESTIONS = [
  'Summarize how the company is doing',
  'Which open deals should I focus on?',
  'What tasks are still open?',
  'Draft an update email for the team',
];

/** Map the current route to the module name the backend uses for context. */
function moduleFromPath(path: string): string {
  const seg = path.split('/')[1];
  return seg && seg !== 'profile' ? seg : 'general';
}

/* ── Minimal, safe markdown (no HTML injection): paragraphs, lists, **bold**, `code`, ``` blocks ── */
const LIST_RE = /^\s*([-*•]|\d+[.)])\s+/;

function renderInline(text: string, keyBase: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4)
      return <strong key={`${keyBase}-${i}`}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2)
      return <code key={`${keyBase}-${i}`}>{part.slice(1, -1)}</code>;
    return part;
  });
}

function Markdown({ text }: { text: string }) {
  const blocks: React.ReactNode[] = [];
  const lines = text.replace(/\r/g, '').split('\n');
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.trim().startsWith('```')) {
      const code: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) code.push(lines[i++]);
      i++;
      blocks.push(<pre key={i}><code>{code.join('\n')}</code></pre>);
    } else if (LIST_RE.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line);
      const items: string[] = [];
      while (i < lines.length && LIST_RE.test(lines[i])) items.push(lines[i++].replace(LIST_RE, ''));
      const List = ordered ? 'ol' : 'ul';
      blocks.push(
        <List key={i}>{items.map((it, j) => <li key={j}>{renderInline(it, `${i}-${j}`)}</li>)}</List>,
      );
    } else if (line.trim()) {
      const para: string[] = [];
      while (i < lines.length && lines[i].trim() && !LIST_RE.test(lines[i]) && !lines[i].trim().startsWith('```')) {
        para.push(lines[i++].replace(/^#+\s*/, ''));
      }
      blocks.push(<p key={i}>{renderInline(para.join(' '), String(i))}</p>);
    } else {
      i++;
    }
  }
  return <div className="md">{blocks}</div>;
}

function loadHistory(key: string): Message[] {
  try {
    const saved = sessionStorage.getItem(key);
    return saved ? JSON.parse(saved) : [GREETING];
  } catch {
    return [GREETING];
  }
}

export default function AiAssistant() {
  const location = useLocation();
  const userId = useAuthStore((s) => s.user?.id);
  const storageKey = `nexora_chat_${userId ?? 'anon'}`;

  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>(() => loadHistory(storageKey));
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<AiStatus | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const loadedKey = useRef(storageKey);

  // Per-user history: survives reloads, cleared when the tab closes
  useEffect(() => {
    if (loadedKey.current !== storageKey) {
      loadedKey.current = storageKey;
      setMessages(loadHistory(storageKey));
      return;
    }
    sessionStorage.setItem(storageKey, JSON.stringify(messages.slice(-40)));
  }, [messages, storageKey]);

  // Open from elsewhere in the app (e.g. dashboard), close on Escape
  useEffect(() => {
    const open = () => setIsOpen(true);
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setIsOpen(false);
    window.addEventListener('nexora:open-assistant', open);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('nexora:open-assistant', open);
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  // Check which model is active each time the panel opens
  useEffect(() => {
    if (!isOpen) return;
    api.get('/ai/status').then(({ data }) => setStatus(data)).catch(() => setStatus(null));
    const t = setTimeout(() => inputRef.current?.focus(), 50);
    return () => clearTimeout(t);
  }, [isOpen]);

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: bodyRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, loading, isOpen]);

  async function send(text: string) {
    const content = text.trim();
    if (!content || loading) return;
    const history = [...messages.filter((m) => !m.error), { role: 'user' as const, content }];
    setMessages((m) => [...m, { role: 'user', content }]);
    setInput('');
    setLoading(true);
    try {
      const { data } = await api.post('/ai/chat', {
        messages: history.map(({ role, content }) => ({ role, content })),
        context_module: moduleFromPath(location.pathname),
      });
      setMessages((m) => [...m, { role: 'assistant', content: data.reply }]);
    } catch (err) {
      setMessages((m) => [
        ...m,
        { role: 'assistant', content: getErrorMessage(err, 'Something went wrong. Please try again.'), error: true },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  }

  const onlyGreeting = messages.length === 1;

  return (
    <>
      <button
        className="copilot-fab"
        onClick={() => setIsOpen((o) => !o)}
        aria-label={isOpen ? 'Close AI Copilot' : 'Open AI Copilot'}
        title="Nexora AI Copilot"
      >
        {isOpen ? <X size={22} /> : <Sparkles size={22} />}
      </button>

      {isOpen && (
        <section className="copilot-panel" role="dialog" aria-label="Nexora AI Copilot">
          <header className="copilot-header">
            <div className="copilot-header-icon"><Sparkles size={15} /></div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="copilot-title">Nexora Copilot</div>
              <div className="copilot-status">
                <span className={`status-dot ${status?.available ? 'on' : status ? 'off' : ''}`} />
                {status ? (status.available ? status.model : 'Not connected') : 'Checking…'}
              </div>
            </div>
            <button className="icon-btn" onClick={() => setMessages([GREETING])} title="New conversation" aria-label="New conversation">
              <RotateCcw size={15} />
            </button>
            <button className="icon-btn" onClick={() => setIsOpen(false)} aria-label="Close">
              <X size={16} />
            </button>
          </header>

          {status && !status.available && (
            <div className="copilot-setup">
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <div>
                <strong>AI model not connected.</strong>
                <Markdown text={status.setup_hint ?? ''} />
              </div>
            </div>
          )}

          <div className="copilot-body" ref={bodyRef}>
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-msg ${m.role}${m.error ? ' error' : ''}`}>
                {m.role === 'assistant' && !m.error ? <Markdown text={m.content} /> : m.content}
              </div>
            ))}
            {loading && (
              <div className="chat-msg assistant typing" aria-label="Copilot is typing">
                <span /><span /><span />
              </div>
            )}
            {onlyGreeting && !loading && (
              <div className="copilot-suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} className="suggestion-chip" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            )}
          </div>

          <form
            className="copilot-input"
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <textarea
              ref={inputRef}
              className="form-textarea"
              rows={1}
              placeholder="Ask about your workspace…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              maxLength={4000}
            />
            <button type="submit" className="btn btn-primary" disabled={loading || !input.trim()} aria-label="Send">
              <Send size={15} />
            </button>
          </form>
        </section>
      )}
    </>
  );
}
