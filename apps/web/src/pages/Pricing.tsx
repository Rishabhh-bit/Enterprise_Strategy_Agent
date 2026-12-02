import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '../lib/api.ts';
import { STATIC_PREVIEW } from '../lib/preview.ts';

interface PlanSpec {
  id: string;
  name: string;
  price_monthly_usd: number;
  limits: {
    runs_per_day: number;
    llm_budget_usd_month: number;
    storage_gb: number;
    max_files: number;
    max_file_mb: number;
    seats: number;
    retention_days: number;
  };
  features: {
    watches: boolean;
    export_pdf: boolean;
    export_pptx: boolean;
    roles: boolean;
    audit_log: boolean;
  };
}

const Pricing = () => {
  const { data: plans = [] } = useQuery<PlanSpec[]>({
    queryKey: ['plans'],
    queryFn: () => apiFetch<PlanSpec[]>('/plans'),
  });

  return (
    <div style={{ background: 'var(--paper)', color: 'var(--ink)', minHeight: '100vh', padding: 'var(--s6) var(--s5)' }}>
      <div style={{ maxWidth: 'var(--col)', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--s5)' }}>
        <div>
          <Link to="/" className="muted" style={{ fontSize: '13px', textDecoration: 'none' }}>ESA</Link>
          <h1 style={{ fontSize: '26px', fontWeight: 600, marginTop: 'var(--s2)' }}>Pricing</h1>
          <p className="muted">Transparent workspace plans served directly from the billing catalog.</p>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>Plan</th>
                <th className="num">Monthly</th>
                <th className="num">Runs/day</th>
                <th className="num">LLM budget</th>
                <th className="num">Storage</th>
                <th className="num">Seats</th>
                <th>Features</th>
              </tr>
            </thead>
            <tbody>
              {plans.map((p) => (
                <tr key={p.id}>
                  <td style={{ fontWeight: 600 }}>{p.name}</td>
                  <td className="num mono">${p.price_monthly_usd}</td>
                  <td className="num mono">{p.limits.runs_per_day}</td>
                  <td className="num mono">${p.limits.llm_budget_usd_month}</td>
                  <td className="num mono">{p.limits.storage_gb} GB</td>
                  <td className="num mono">{p.limits.seats}</td>
                  <td style={{ fontSize: '12px' }}>
                    {p.features.watches ? 'Watches, PDF/PPTX, Roles, Audit' : 'Core analysis'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div style={{ display: 'flex', gap: 'var(--s3)' }}>
          {!STATIC_PREVIEW && (
            <Link to="/signup" className="btn-primary" style={{ textDecoration: 'none', padding: '8px 14px' }}>
              Create account
            </Link>
          )}
          <Link
            to="/demo"
            className={STATIC_PREVIEW ? 'btn-primary' : 'btn-ghost'}
            style={{ textDecoration: 'none', padding: '8px 14px' }}
          >
            {STATIC_PREVIEW ? 'See an example' : 'Try demo'}
          </Link>
        </div>
      </div>
    </div>
  );
};

export default Pricing;
