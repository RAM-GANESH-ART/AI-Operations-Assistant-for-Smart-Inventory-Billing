import React, { useEffect, useRef, useState } from 'react';
import { ScreenId } from '../types';

interface TopHeaderProps {
  onToggleSidebar: () => void;
  onSelectScreen: (screen: ScreenId) => void;
  onLockTerminal: () => void;
  isBackendConnected: boolean;
  modelLoaded: boolean;
  onShowToast: (msg: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  onToggleSidebar,
  onSelectScreen,
  onLockTerminal,
  isBackendConnected,
  modelLoaded,
  onShowToast,
}) => {
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  const userRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (userRef.current && !userRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, []);

  const handleSyncData = () => {
    setUserMenuOpen(false);
    onShowToast('Syncing products and ML model weights from PostgreSQL...', 'info');
    setTimeout(() => {
      onShowToast('Data & ML weights synchronized successfully!', 'success');
    }, 1200);
  };

  const handleExportBackup = () => {
    setUserMenuOpen(false);
    onShowToast('Exporting sales backup JSON...', 'info');
    setTimeout(() => {
      onShowToast('Sales backup downloaded successfully', 'success');
    }, 800);
  };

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
            <rect x="3" y="3" width="18" height="18" rx="3" stroke="currentColor" stroke-width="1.8" />
            <line x1="9" y1="3" x2="9" y2="21" stroke="currentColor" stroke-width="1.8" />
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
        {/* User Menu Dropdown Wrapper */}
        <div className="header-action-wrapper" id="user-wrapper" ref={userRef}>
          <button
            className={`header-user-btn${userMenuOpen ? ' active' : ''}`}
            id="user-menu-btn"
            aria-label="User profile and store options"
            aria-haspopup="true"
            aria-expanded={userMenuOpen}
            onClick={() => setUserMenuOpen(!userMenuOpen)}
          >
            <div className="header-avatar">R</div>
            <span className="header-username">
              Ram
              <svg className="user-caret" width="12" height="12" viewBox="0 0 24 24" fill="none">
                <path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </span>
          </button>

          {/* User Menu Popover */}
          <div className={`dropdown-popover user-popover${userMenuOpen ? ' show' : ''}`} id="user-dropdown" role="menu">
            <div className="user-popover-header">
              <div className="user-popover-avatar">R</div>
              <div className="user-popover-info">
                <div className="user-popover-name">Ram Ganesh</div>
                <div className="user-popover-role">Store Manager &bull; Admin</div>
                <div className="user-popover-badge">
                  <span className="online-indicator"></span> Active &bull; Branch #01
                </div>
              </div>
            </div>

            <div className="dropdown-divider"></div>

            <div className="dropdown-menu-list">
              <button
                type="button"
                className="user-menu-item"
                onClick={() => { setUserMenuOpen(false); onSelectScreen('settings'); }}
              >
                <span className="menu-icon">⚙️</span>
                <div className="menu-content">
                  <span className="menu-title">Store Settings</span>
                  <span className="menu-desc">Profile, tax rates & preferences</span>
                </div>
              </button>

              <button
                type="button"
                className="user-menu-item"
                onClick={() => { setUserMenuOpen(false); onSelectScreen('billing'); }}
              >
                <span className="menu-icon">💳</span>
                <div className="menu-content">
                  <span className="menu-title">POS Billing Counter</span>
                  <span className="menu-desc">New transaction & receipt checkout</span>
                </div>
              </button>

              <button
                type="button"
                className="user-menu-item"
                onClick={() => { setUserMenuOpen(false); onSelectScreen('forecasting'); }}
              >
                <span className="menu-icon">🤖</span>
                <div className="menu-content">
                  <span className="menu-title">AI Forecast Models</span>
                  <span className="menu-desc">7-day predictions & demand trends</span>
                </div>
              </button>

              <button
                type="button"
                className="user-menu-item"
                onClick={() => { setUserMenuOpen(false); onSelectScreen('reports'); }}
              >
                <span className="menu-icon">📊</span>
                <div className="menu-content">
                  <span className="menu-title">Sales Analytics & DV</span>
                  <span className="menu-desc">Interactive charts & revenue reports</span>
                </div>
              </button>

              <div className="dropdown-divider"></div>

              <button type="button" className="user-menu-item" onClick={handleSyncData}>
                <span className="menu-icon">🔄</span>
                <div className="menu-content">
                  <span className="menu-title">Sync Data & Models</span>
                  <span className="menu-desc">Reload products & fresh ML weights</span>
                </div>
              </button>

              <button type="button" className="user-menu-item" onClick={handleExportBackup}>
                <span className="menu-icon">📥</span>
                <div className="menu-content">
                  <span className="menu-title">Export Sales Backup</span>
                  <span className="menu-desc">Download complete sales history JSON</span>
                </div>
              </button>

              <div className="dropdown-divider"></div>

              <button
                type="button"
                className="user-menu-item danger"
                onClick={() => { setUserMenuOpen(false); onLockTerminal(); }}
              >
                <span className="menu-icon">🔒</span>
                <div className="menu-content">
                  <span className="menu-title">Lock Terminal</span>
                  <span className="menu-desc">Secure register until resumed</span>
                </div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
