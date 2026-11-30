import { BarChart as BarChartIcon, User, Bot, CheckCircle2, Activity } from 'lucide-react';
import { 
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer 
} from 'recharts';
import './MessageRenderer.css';

interface WorkflowStep {
  step: string;
  status: string;
}

interface KPI {
  label: string;
  value: string;
  trend: string;
  trendValue: string;
}

interface ChartDataPoint {
  month: string;
  value: number;
}

interface TableData {
  headers: string[];
  rows: string[][];
}

interface Recommendation {
  title: string;
  description: string;
  tag?: string;
}

interface ChatMessage {
  id: number;
  role: string;
  content?: string;
  type?: string;
  agentsUsed?: string[];
  workflow?: WorkflowStep[];
  insight?: string;
  kpis?: KPI[];
  chartData?: ChartDataPoint[];
  tableData?: TableData;
  recommendations?: Recommendation[];
}

interface MessageRendererProps {
  message: ChatMessage;
}

const MessageRenderer = ({ message }: MessageRendererProps) => {
  const isUser = message.role === 'user';
  
  if (isUser) {
    return (
      <div className="message user-message">
        <div className="message-avatar user-avatar-small">
          <User size={14} />
        </div>
        <div className="message-content">
          {message.content}
        </div>
      </div>
    );
  }

  // System Welcome Message
  if (message.type === 'welcome') {
    return (
      <div className="message system-message welcome">
        <div className="message-avatar bot-avatar">
          <Bot size={16} />
        </div>
        <div className="message-content">
          <div className="welcome-box">
            <h3 className="welcome-title">ESA Ready</h3>
            <p className="welcome-text">{message.content}</p>
          </div>
        </div>
      </div>
    );
  }

  // Complex System Message (with agents, workflow, insights, kpis, charts, tables)
  return (
    <div className="message system-message complex">
      <div className="message-avatar bot-avatar">
        <Bot size={16} />
      </div>
      <div className="message-content full-width">
        
        {/* Agent Attribution */}
        {message.agentsUsed && (
          <div className="message-agents">
            <span className="agents-label">Agents Used:</span>
            {message.agentsUsed.map((agent: string) => (
              <span key={agent} className={`agent-pill ${agent.toLowerCase().replace(' ', '-')}`}>
                {agent}
              </span>
            ))}
          </div>
        )}

        {/* Workflow Steps */}
        {message.workflow && (
          <div className="workflow-steps">
            {message.workflow.map((step: WorkflowStep, idx: number) => (
              <div key={idx} className={`workflow-step ${step.status}`}>
                {step.status === 'done' ? <CheckCircle2 size={12} className="text-success" /> : <Activity size={12} className="animate-spin text-muted" />}
                <span>{step.step}</span>
              </div>
            ))}
          </div>
        )}

        {/* Insight Paragraph */}
        {message.insight && (
          <div className="insight-block">
            {message.insight}
          </div>
        )}

        {/* KPI Grid */}
        {message.kpis && (
           <div className="kpi-grid">
             {message.kpis.map((kpi: KPI, idx: number) => (
               <div key={idx} className="kpi-card">
                 <div className="kpi-label">{kpi.label}</div>
                 <div className="kpi-value">{kpi.value}</div>
                 <div className={`kpi-trend ${kpi.trend}`}>
                   {kpi.trendValue} vs last period
                 </div>
               </div>
             ))}
           </div>
        )}

        {/* Charts & Tables Grid Layout */}
        {(message.chartData || message.tableData) && (
          <div className="data-visuals-grid">
            
            {/* Chart Block */}
            {message.chartData && (
              <div className="chart-container">
                <div className="visual-header">
                  <BarChartIcon size={14} />
                  <span>Metric Over Time</span>
                </div>
                <div className="chart-wrapper">
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={message.chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2A324B" vertical={false} />
                      <XAxis dataKey="month" stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} />
                      <YAxis stroke="#94A3B8" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v: number) => `${v}%`} />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#1E2436', borderColor: '#374151', borderRadius: '8px', color: '#F1F5F9' }}
                        itemStyle={{ color: '#F1F5F9' }}
                      />
                      <Bar dataKey="value" fill="#3366FF" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}

            {/* Table Block */}
            {message.tableData && (
              <div className="table-container">
                <table className="data-table">
                  <thead>
                    <tr>
                      {message.tableData.headers.map((h: string, i: number) => <th key={i}>{h}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {message.tableData.rows.map((row: string[], i: number) => (
                      <tr key={i}>
                        {row.map((cell: string, j: number) => <td key={j}>{cell}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Recommendations */}
        {message.recommendations && (
          <div className="recommendations-list">
            <div className="rec-header">Strategic Recommendations</div>
            {message.recommendations.map((rec: Recommendation, idx: number) => (
              <div key={idx} className="recommendation-item">
                <div className="rec-number">{idx + 1}</div>
                <div className="rec-content">
                  <div className="rec-title">
                    {rec.title}
                    {rec.tag && <span className={`rec-tag ${rec.tag.toLowerCase()}`}>{rec.tag}</span>}
                  </div>
                  <div className="rec-desc">{rec.description}</div>
                </div>
              </div>
            ))}
          </div>
        )}

      </div>
    </div>
  );
};

export default MessageRenderer;
