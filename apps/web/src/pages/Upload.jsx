import { UploadCloud, FileType2, FileText, CheckCircle2, AlertCircle, RefreshCw, Database, Link, Folder } from 'lucide-react';
import './Upload.css';

const Upload = () => {
  return (
    <div className="upload-page">
      <div className="upload-main">
        <h2 className="section-title">Upload Documents & Datasets</h2>
        <p className="section-subtitle">Securely process internal files into the vector database.</p>
        
        <div className="drag-drop-zone">
          <UploadCloud size={48} className="upload-icon" />
          <h3>Drag and drop files here</h3>
          <p>or click to browse from your computer</p>
          <div className="supported-formats">
            <span>CSV, Excel, JSON, Parquet</span>
            <span className="dot">•</span>
            <span>PDF, DOCX, TXT</span>
          </div>
          <button className="btn-outline upload-btn">Browse Files</button>
        </div>

        <div className="uploaded-files">
          <h3 className="sub-title">Recent Uploads</h3>
          <div className="file-list">
            <div className="file-item">
              <div className="file-icon"><FileText size={18} /></div>
              <div className="file-info">
                <div className="file-name">Q3_Customer_Churn.csv</div>
                <div className="file-meta">12.4 MB • Uploaded 2h ago</div>
              </div>
              <div className="file-status ready">
                <CheckCircle2 size={14} /> Ready
              </div>
            </div>
            
            <div className="file-item">
              <div className="file-icon"><FileType2 size={18} /></div>
              <div className="file-info">
                <div className="file-name">Competitor_Pricing_Analysis.pdf</div>
                <div className="file-meta">4.2 MB • Uploading...</div>
              </div>
              <div className="file-status processing">
                <RefreshCw size={14} className="animate-spin" /> Processing
              </div>
            </div>

            <div className="file-item">
              <div className="file-icon"><FileText size={18} /></div>
              <div className="file-info">
                <div className="file-name">Corrupted_Data_Export.json</div>
                <div className="file-meta">800 KB • Failed</div>
              </div>
              <div className="file-status error">
                <AlertCircle size={14} /> Parsing Error
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="upload-sidebar">
        <h2 className="section-title">Data Connections</h2>
        <p className="section-subtitle">Sync live sources directly into ESA.</p>
        
        <div className="connection-list">
          <div className="connection-card active">
            <div className="connection-icon sharepoint"><Folder size={20} /></div>
            <div className="connection-info">
              <div className="connection-name">SharePoint</div>
              <div className="connection-status text-success">Connected</div>
            </div>
            <div className="connection-toggle">
              <div className="toggle active"></div>
            </div>
          </div>

          <div className="connection-card">
            <div className="connection-icon s3"><Database size={20} /></div>
            <div className="connection-info">
              <div className="connection-name">AWS S3 Bronze Tier</div>
              <div className="connection-status">Disconnected</div>
            </div>
            <div className="connection-toggle">
              <div className="toggle"></div>
            </div>
          </div>

          <div className="connection-card">
            <div className="connection-icon sql"><Database size={20} /></div>
            <div className="connection-info">
              <div className="connection-name">PostgreSQL Data Warehouse</div>
              <div className="connection-status">Authentication Required</div>
            </div>
            <div className="connection-toggle">
              <div className="toggle"></div>
            </div>
          </div>

          <div className="connection-card active">
            <div className="connection-icon api"><Link size={20} /></div>
            <div className="connection-info">
              <div className="connection-name">Bloomberg API</div>
              <div className="connection-status text-success">Live Syncing</div>
            </div>
            <div className="connection-toggle">
              <div className="toggle active"></div>
            </div>
          </div>
        </div>
        
        <button className="btn-outline full-width mt-3">
          <Plus size={16} /> Add New Connection
        </button>
      </div>
    </div>
  );
};

// Required missing import
import { Plus } from 'lucide-react';

export default Upload;
