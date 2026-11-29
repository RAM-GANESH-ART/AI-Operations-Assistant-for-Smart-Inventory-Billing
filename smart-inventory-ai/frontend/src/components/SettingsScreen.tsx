import React, { useState } from 'react';

interface SettingsScreenProps {
  onShowToast: (msg: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
}

export const SettingsScreen: React.FC<SettingsScreenProps> = ({ onShowToast }) => {
  const [storeName, setStoreName] = useState('SmartStock Retail');
  const [ownerName, setOwnerName] = useState('Ram Ganesh');
  const [phone, setPhone] = useState('+91 98765 43210');
  const [address, setAddress] = useState('123, Main Street, Chennai');
  const [gst, setGst] = useState('33ABCDE1234F1Z5');

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    onShowToast('Store settings and operational parameters saved!', 'success');
  };

  return (
    <section className="screen active" id="screen-settings">
      <div className="screen-header">
        <div>
          <h1>Settings</h1>
          <p className="screen-subtitle">Configure your store and application preferences</p>
        </div>
      </div>

      <div className="settings-grid" style={{ gridTemplateColumns: '1fr', maxWidth: '640px' }}>
        <form onSubmit={handleSave} className="card settings-card">
          <h3>Store Information</h3>
          <div className="form-group" style={{ marginBottom: '10px' }}>
            <label className="form-label">Store Name</label>
            <input
              type="text"
              id="setting-store-name"
              className="form-input"
              value={storeName}
              onChange={(e) => setStoreName(e.target.value)}
            />
          </div>
          <div className="form-group" style={{ marginBottom: '10px' }}>
            <label className="form-label">Owner Name</label>
            <input
              type="text"
              id="setting-owner-name"
              className="form-input"
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
            />
          </div>
          <div className="form-group" style={{ marginBottom: '10px' }}>
            <label className="form-label">Phone</label>
            <input
              type="tel"
              id="setting-phone"
              className="form-input"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </div>
          <div className="form-group" style={{ marginBottom: '10px' }}>
            <label className="form-label">Address</label>
            <input
              type="text"
              id="setting-address"
              className="form-input"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
          </div>
          <div className="form-group" style={{ marginBottom: '16px' }}>
            <label className="form-label">GST Number</label>
            <input
              type="text"
              id="setting-gst"
              className="form-input"
              value={gst}
              onChange={(e) => setGst(e.target.value)}
            />
          </div>
          <button type="submit" className="btn-primary" id="setting-save-btn">
            Save Changes
          </button>
        </form>
      </div>
    </section>
  );
};
