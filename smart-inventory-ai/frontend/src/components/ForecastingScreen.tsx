import React, { useEffect, useRef, useState } from 'react';
import { Chart, LineController, LineElement, PointElement, LinearScale, CategoryScale, Tooltip, Legend } from 'chart.js';
import { api } from '../services/api';
import { ForecastResponse, Product, TopForecastItem } from '../types';

Chart.register(LineController, LineElement, PointElement, LinearScale, CategoryScale, Tooltip, Legend);

interface ForecastingScreenProps {
  products: Product[];
  selectedSku: string;
  onSelectSku: (sku: string) => void;
  onShowToast: (msg: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
}

export const ForecastingScreen: React.FC<ForecastingScreenProps> = ({
  products,
  selectedSku,
  onSelectSku,
  onShowToast,
}) => {
  const resolvedInitialSku =
    selectedSku && (products.length === 0 || products.some((p) => p.stock_code === selectedSku))
      ? selectedSku
      : products[0]?.stock_code || 'BK101';

  const [sku, setSku] = useState<string>(resolvedInitialSku);
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [topForecasts, setTopForecasts] = useState<TopForecastItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

  const chartRef = useRef<HTMLCanvasElement>(null);
  const chartInstance = useRef<Chart | null>(null);

  const fetchForecast = async (targetSku: string) => {
    if (!targetSku) return;
    try {
      setLoading(true);
      const res = await api.getForecast(targetSku);
      setForecast(res);
      setSku(targetSku);
      onSelectSku(targetSku);
    } catch (e: any) {
      onShowToast(e.message || `No forecast found for SKU ${targetSku}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const targetSku =
      selectedSku && (products.length === 0 || products.some((p) => p.stock_code === selectedSku))
        ? selectedSku
        : products[0]?.stock_code || selectedSku;
    if (targetSku) {
      fetchForecast(targetSku);
    }
  }, [selectedSku, products.length]);

  useEffect(() => {
    let mounted = true;
    api
      .getTopForecasts(10)
      .then((res) => {
        if (mounted) setTopForecasts(res.items);
      })
      .catch((err) => {
        console.error('Failed to fetch top ML forecasts', err);
      });
    return () => {
      mounted = false;
    };
  }, [products]);

  // Render Line Chart from real PostgreSQL historical sales & real LightGBM daily breakdown
  useEffect(() => {
    if (!forecast || !chartRef.current) return;

    if (chartInstance.current) {
      chartInstance.current.destroy();
      chartInstance.current = null;
    }

    const ctx = chartRef.current.getContext('2d');
    if (!ctx) return;

    const pastSeries = forecast.past_7_days ?? [];
    const futureSeries = forecast.forecast_7_days ?? [];

    const allLabels = [
      ...pastSeries.map((p) => p.label),
      ...futureSeries.map((f) => f.label),
    ];

    const pastData: (number | null)[] = [
      ...pastSeries.map((p) => p.value),
      ...Array(futureSeries.length).fill(null),
    ];

    const lastPastValue = pastSeries.length > 0 ? pastSeries[pastSeries.length - 1].value : null;
    const futureData: (number | null)[] = [
      ...Array(Math.max(0, pastSeries.length - 1)).fill(null),
      ...(pastSeries.length > 0 ? [lastPastValue] : []),
      ...futureSeries.map((f) => f.value),
    ];

    chartInstance.current = new Chart(ctx, {
      type: 'line',
      data: {
        labels: allLabels,
        datasets: [
          {
            label: 'Past 7 Days Actual',
            data: pastData,
            borderColor: '#3b82f6',
            backgroundColor: 'rgba(59,130,246,0.1)',
            tension: 0.35,
            pointRadius: 4,
            pointBackgroundColor: '#3b82f6',
          },
          {
            label: 'Next 7 Days ML Forecast',
            data: futureData,
            borderColor: '#f59e0b',
            backgroundColor: 'rgba(245,158,11,0.1)',
            borderDash: [5, 5],
            tension: 0.35,
            pointRadius: 4,
            pointBackgroundColor: '#f59e0b',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: '#0f172a',
            titleColor: '#f8fafc',
            bodyColor: '#cbd5e1',
            borderColor: '#1e293b',
            borderWidth: 1,
            callbacks: {
              label: (c) => ` ${c.dataset.label}: ${Number(c.parsed.y).toFixed(1)} units`,
            },
          },
        },
        scales: {
          x: {
            grid: { color: 'rgba(255,255,255,0.04)' },
            ticks: { color: '#94a3b8', font: { size: 10 } },
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(255,255,255,0.05)' },
            ticks: { color: '#94a3b8', font: { size: 11 } },
          },
        },
      },
    });

    return () => {
      chartInstance.current?.destroy();
      chartInstance.current = null;
    };
  }, [forecast]);

  const filteredProducts = products.filter((p) => {
    return (
      categoryFilter === 'all' ||
      (p.category && p.category.toLowerCase() === categoryFilter.toLowerCase())
    );
  });

  const currentStock = forecast?.available_stock ?? 0;
  const predDemand = forecast?.predicted_demand_7day ?? 0;
  const histAvg = forecast?.historical_avg_daily ?? 0;
  const hasHistBaseline = histAvg > 0;
  const trendPct = hasHistBaseline ? Math.round(((predDemand / 7 - histAvg) / histAvg) * 100) : null;
  const riskLevel = forecast?.stockout_risk ?? (currentStock < predDemand ? 'High' : 'Low');
  const riskDisplay =
    riskLevel === 'High'
      ? { label: 'High Risk ⚠️', color: '#f87171' }
      : riskLevel === 'Medium'
        ? { label: 'Medium Risk ⚡', color: '#fbbf24' }
        : { label: 'Low Risk ✅', color: '#34d399' };

  return (
    <section className="screen active" id="screen-forecasting">
      <div className="screen-header">
        <div>
          <h1>AI Demand Forecasting</h1>
          <p className="screen-subtitle">
            Machine Learning 7-day sales predictions for active store items ({products.length} Products)
          </p>
        </div>
      </div>

      {/* Product Selector Bar */}
      <div className="forecast-item-selector" id="forecast-selector-wrap">
        <div className="form-group" style={{ flex: 2 }}>
          <label>Select Product from Store Catalog</label>
          <select
            id="forecast-product"
            value={sku}
            onChange={(e) => fetchForecast(e.target.value)}
          >
            {filteredProducts.map((p) => (
              <option key={p.stock_code} value={p.stock_code}>
                {p.product_name} ({p.stock_code}) — Stock: {p.available_stock}
              </option>
            ))}
          </select>
        </div>

        <div className="form-group" style={{ flex: 1 }}>
          <label>Filter by Category</label>
          <select
            id="forecast-cat-filter"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="all">All Categories</option>
            <option value="Bakery">Bakery</option>
            <option value="Dairy">Dairy</option>
            <option value="Grocery">Grocery</option>
            <option value="Personal">Personal</option>
            <option value="Snacks">Snacks</option>
            <option value="Household">Household</option>
            <option value="Beverages">Beverages</option>
          </select>
        </div>

        <div className="form-group" style={{ flex: 1 }}>
          <label>Forecast Horizon</label>
          <select id="forecast-period" defaultValue="7">
            <option value="7">Next 7 Days (ML Trained)</option>
          </select>
        </div>
      </div>

      {/* 4 Forecast KPI Cards */}
      <div className="forecast-kpi-grid">
        <div className="forecast-kpi">
          <span className="fkpi-label">Historical Avg (Last 7 Days)</span>
          <span className="fkpi-value" id="fkpi-hist-avg">
            {histAvg.toFixed(1)} <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>units/day</span>
          </span>
        </div>
        <div className="forecast-kpi highlight">
          <span className="fkpi-label">Predicted 7-Day Demand</span>
          <span className="fkpi-value" id="fkpi-pred-demand">
            {predDemand.toFixed(1)} <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>units</span>
          </span>
        </div>
        <div className="forecast-kpi" id="fkpi-trend-box">
          <span className="fkpi-label">Forecast vs History Trend</span>
          <span
            className="fkpi-value"
            id="fkpi-trend"
            style={{ color: trendPct === null || trendPct >= 0 ? '#34d399' : '#f87171' }}
          >
            {trendPct === null
              ? predDemand > 0
                ? 'Active ML'
                : '0%'
              : trendPct >= 0
                ? `+${trendPct}% ↗`
                : `${trendPct}% ↘`}
          </span>
        </div>
        <div className="forecast-kpi">
          <span className="fkpi-label">Stockout Risk Level</span>
          <span
            className="fkpi-value"
            id="fkpi-risk"
            style={{ color: riskDisplay.color }}
          >
            {riskDisplay.label}
          </span>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="forecast-charts-grid">
        <div className="card chart-card">
          <div className="card-header">
            <span className="card-title" id="forecast-chart-title">
              Historical Sales vs 7-Day ML Forecast Curve {loading ? '…' : ''}
            </span>
            <div className="chart-legend">
              <span className="leg-dot blue-dot"></span> Past 7 Days Actual
              <span className="leg-dot orange-dot" style={{ marginLeft: '12px' }}></span> Next 7 Days ML Forecast
            </div>
          </div>
          <div className="chart-box" style={{ height: '220px' }}>
            <canvas ref={chartRef} id="forecastCanvas"></canvas>
          </div>
          <div
            className="forecast-curve-details"
            id="forecast-7d-breakdown"
            style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: '12px', justifyContent: 'center' }}
          >
            {(forecast?.forecast_7_days ?? []).map((pt) => (
              <span
                key={pt.date}
                style={{
                  background: 'rgba(255,255,255,0.04)',
                  padding: '4px 10px',
                  borderRadius: '6px',
                  fontSize: '11px',
                  border: '1px solid var(--border)',
                }}
              >
                {pt.label}: <strong style={{ color: '#fbbf24' }}>{pt.value.toFixed(1)} u</strong>
              </span>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-title">Top Predicted Items (Next 7 Days)</span>
          </div>
          <div style={{ maxHeight: '340px', overflowY: 'auto' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Stock</th>
                  <th>Predicted 7d</th>
                  <th>Risk</th>
                </tr>
              </thead>
              <tbody id="forecast-tbody">
                {topForecasts.map((item) => (
                  <tr
                    key={item.stock_code}
                    onClick={() => fetchForecast(item.stock_code)}
                    style={{ cursor: 'pointer' }}
                  >
                    <td>
                      <div style={{ fontWeight: 600 }}>{item.product_name}</div>
                      <div className="sku-mono">{item.stock_code}</div>
                    </td>
                    <td>{item.available_stock}</td>
                    <td style={{ color: '#fbbf24', fontWeight: 600 }}>{item.predicted_demand_7day.toFixed(1)}</td>
                    <td>
                      <span
                        className={`badge ${
                          item.risk === 'High'
                            ? 'badge-critical'
                            : item.risk === 'Medium'
                              ? 'badge-reorder'
                              : 'badge-healthy'
                        }`}
                      >
                        {item.risk}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
};
