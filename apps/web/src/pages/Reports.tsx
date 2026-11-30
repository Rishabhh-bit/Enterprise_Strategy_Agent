import { useState, useEffect } from 'react';
import { FileBarChart, Download, MoreVertical, Calendar, MessageSquare } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { generatedReports } from './Chat.tsx';
import './Reports.css';

interface Report {
  id: number;
  title: string;
  description: string;
  agents: string[];
  date: string;
  size: string;
}

const Reports = () => {
  const navigate = useNavigate();
  const [reports, setReports] = useState<Report[]>([]);

  useEffect(() => {
    setReports([...generatedReports]);
  }, []);

  return (
    <div className="reports-page">
      <div className="page-header">
        <div className="header-text">
          <h2 className="section-title">Intelligence Reports</h2>
          <p className="section-subtitle">Reports generated from your ESA chat sessions appear here.</p>
        </div>

        {reports.length > 0 && (
          <div className="report-filters">
            <select className="filter-select">
              <option>All Time</option>
              <option>Last 7 Days</option>
              <option>Last 30 Days</option>
            </select>
            <select className="filter-select">
              <option>All Agents</option>
              <option>Data Analyst</option>
              <option>Strategy</option>
              <option>Research</option>
            </select>
          </div>
        )}
      </div>

      {reports.length === 0 ? (
        <div className="reports-empty-state">
          <div className="empty-icon">
            <FileBarChart size={48} />
          </div>
          <h3>No Reports Yet</h3>
          <p>Reports are automatically generated after you run an analysis in the chat. Start a conversation to see your first report here.</p>
          <button className="btn-primary" onClick={() => navigate('/chat')}>
            <MessageSquare size={16} style={{ marginRight: 8 }} />
            Go to Chat
          </button>
        </div>
      ) : (
        <div className="reports-grid">
          {reports.map((report: Report) => (
            <div key={report.id} className="report-card">
              <div className="report-card-header">
                <div className="report-icon">
                  <FileBarChart size={20} />
                </div>
                <button className="icon-btn">
                  <MoreVertical size={16} />
                </button>
              </div>

              <div className="report-content">
                <h3 className="report-title">{report.title}</h3>
                <p className="report-desc">{report.description}</p>
              </div>

              <div className="report-meta">
                <div className="agent-pills-small">
                  {report.agents.map((agent: string) => (
                    <span key={agent} className={`agent-pill ${agent.toLowerCase().replace(' ', '-')}`}>
                      {agent}
                    </span>
                  ))}
                </div>
                <div className="report-date">
                  <Calendar size={12} /> {report.date}
                </div>
              </div>

              <div className="report-footer">
                <span className="file-size">{report.size}</span>
                <button className="btn-outline download-btn">
                  <Download size={14} /> Download
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default Reports;
