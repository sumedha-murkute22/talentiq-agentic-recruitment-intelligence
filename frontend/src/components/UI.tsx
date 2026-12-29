import React from 'react';
import { AlertCircle, CheckCircle2, Info, Loader2 } from 'lucide-react';

export function Badge({
  children,
  variant = 'slate',
}: {
  children: React.ReactNode;
  variant?: 'blue' | 'navy' | 'green' | 'amber' | 'red' | 'slate';
}) {
  return <span className={`badge badge-${variant}`}>{children}</span>;
}

export function StatusBadge({ status }: { status?: string | null }) {
  const s = (status || '').toLowerCase();
  if (['active', 'open', 'completed', 'approved', 'success', 'connected', 'indexed', 'demonstrated', 'strong evidence', 'verified', 'synced'].includes(s)) {
    return <Badge variant="green">{status}</Badge>;
  }
  if (['awaiting_approval', 'pending', 'partial', 'moderate evidence', 'revision_requested', 'paused', 'warning', 'fallback_no_key', 'needs human review', 'outreach'].includes(s)) {
    return <Badge variant="amber">{(status || '').replace(/_/g, ' ')}</Badge>;
  }
  if (['failed', 'rejected', 'error', 'missing', 'closed', 'error_fallback'].includes(s)) {
    return <Badge variant="red">{(status || '').replace(/_/g, ' ')}</Badge>;
  }
  if (['running', 'screened', 'assessed', 'interview', 'new'].includes(s)) {
    return <Badge variant="blue">{(status || '').replace(/_/g, ' ')}</Badge>;
  }
  return <Badge variant="slate">{(status || '—').replace(/_/g, ' ')}</Badge>;
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

export function LoadingState({ label = 'Loading data…' }: { label?: string }) {
  return (
    <div className="empty-state row" style={{ justifyContent: 'center' }}>
      <Loader2 size={18} className="spin" />
      <span>{label}</span>
      <style>{`.spin{animation:tiqspin 0.9s linear infinite}@keyframes tiqspin{to{transform:rotate(360deg)}}`}</style>
    </div>
  );
}

export function Banner({
  type = 'info',
  children,
}: {
  type?: 'info' | 'warn' | 'error' | 'success';
  children: React.ReactNode;
}) {
  const Icon = type === 'success' ? CheckCircle2 : type === 'info' ? Info : AlertCircle;
  return (
    <div className={`banner banner-${type}`}>
      <Icon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
      <div style={{ flex: 1 }}>{children}</div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty-state">
      <div style={{ fontWeight: 700, color: '#0f172a', marginBottom: 4, fontSize: 15 }}>{title}</div>
      <div style={{ maxWidth: 420, margin: '0 auto 14px', fontSize: 13 }}>{description}</div>
      {action}
    </div>
  );
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export function pct(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '0%';
  return `${Math.round(val * 100)}%`;
}
