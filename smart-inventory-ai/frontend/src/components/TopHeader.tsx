import React from 'react';

interface TopHeaderProps {
  onToggleSidebar: () => void;
  isBackendConnected: boolean;
  modelLoaded: boolean;
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  onToggleSidebar,
  isBackendConnected,
  modelLoaded,
}) => {
  return (
    <header className="top-header">
      <div className="header-left">
        <button
          className="header-btn"
          id="sidebar-toggle-btn"
          aria-label="Toggle Sidebar"
          title="Toggle Sidebar"
          onClick={onToggleSidebar}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
            <rect x="3" y="3" width="18" height="18" rx="3" stroke="currentColor" strokeWidth="1.8" />
            <line x1="9" y1="3" x2="9" y2="21" stroke="currentColor" strokeWidth="1.8" />
          </svg>
        </button>

        {/* Live Model Indicator */}
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            padding: '4px 10px',
            borderRadius: '99px',
            fontSize: '11px',
            fontWeight: 600,
            background: isBackendConnected ? 'rgba(16,185,129,0.1)' : 'rgba(239,68,68,0.1)',
            color: isBackendConnected ? '#34d399' : '#f87171',
            border: `1px solid ${isBackendConnected ? 'rgba(16,185,129,0.3)' : 'rgba(239,68,68,0.3)'}`,
          }}
        >
          <span
            style={{
              width: '7px',
              height: '7px',
              borderRadius: '50%',
              background: isBackendConnected ? '#10b981' : '#ef4444',
              boxShadow: isBackendConnected ? '0 0 6px #10b981' : '0 0 6px #ef4444',
            }}
          />
          {isBackendConnected
            ? modelLoaded
              ? 'LGBM B2C Active • PostgreSQL 16'
              : 'API Online'
            : 'API Offline'}
        </div>
      </div>

      <div className="header-actions">
        <div className="header-user-btn" style={{ cursor: 'default' }}>
          <div className="header-avatar">R</div>
          <span className="header-username">Ram</span>
        </div>
      </div>
    </header>
  );
};
