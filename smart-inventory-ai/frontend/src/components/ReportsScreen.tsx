import React, { useEffect, useRef, useState } from 'react';
import { Chart, LineController, BarController, DoughnutController, LineElement, BarElement, ArcElement, PointElement, LinearScale, CategoryScale, Tooltip, Legend } from 'chart.js';
import { api } from '../services/api';
import { Product, ReportsAnalyticsResponse } from '../types';

Chart.register(LineController, BarController, DoughnutController, LineElement, BarElement, ArcElement, PointElement, LinearScale, CategoryScale, Tooltip, Legend);

const CATEGORY_COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#06b6d4', '#ec4899', '#ef4444'];

interface ReportsScreenProps {
  products: Product[];
  onShowToast: (msg: string, type?: 'info' | 'success' | 'warning' | 'error') => void;
}

export const ReportsScreen: React.FC<ReportsScreenProps> = ({ products, onShowToast }) => {
  const [timeframe, setTimeframe] = useState<string>('30');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [analytics, setAnalytics] = useState<ReportsAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);

  const dailyTrendRef = useRef<HTMLCanvasElement>(null);
  const donutRef = useRef<HTMLCanvasElement>(null);
  const topItemsRef = useRef<HTMLCanvasElement>(null);
  const dowRef = useRef<HTMLCanvasElement>(null);

  const charts = useRef<Record<string, Chart | null>>({});

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    api
      .getReportsAnalytics({ timeframe, category: categoryFilter })
      .then((res) => {
        if (mounted) setAnalytics(res);
      })
      .catch((err: any) => {
        if (mounted) onShowToast(err.message || 'Failed to load reports analytics', 'error');
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [timeframe, categoryFilter, products]);

  useEffect(() => {
    if (!analytics) return;

    Object.values(charts.current).forEach((c) => c?.destroy());
    charts.current = {};

    // 1. Daily Sales Trend
    if (dailyTrendRef.current) {
      const ctx = dailyTrendRef.current.getContext('2d');
      if (ctx) {
        charts.current.dailyTrend = new Chart(ctx, {
          type: 'line',
          data: {
            labels: analytics.daily_trend.map((d) => d.label),
            datasets: [
              {
                label: 'Revenue (₹)',
                data: analytics.daily_trend.map((d) => d.revenue),
                borderColor: '#3b82f6',
                backgroundColor: 'rgba(59,130,246,0.1)',
                fill: true,
                tension: 0.35,
                yAxisID: 'y',
              },
              {
                label: 'Units Sold',
                data: analytics.daily_trend.map((d) => d.units),
                borderColor: '#10b981',
                borderDash: [4, 4],
                tension: 0.35,
                yAxisID: 'y1',
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { display: false },
              tooltip: { backgroundColor: '#0f172a', titleColor: '#fff', bodyColor: '#cbd5e1' },
            },
            scales: {
              x: { grid: { color: 'rgba(255,255,255,0.04)' }, ticks: { color: '#94a3b8' } },
              y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' } },
              y1: { beginAtZero: true, position: 'right', grid: { display: false }, ticks: { color: '#34d399' } },
            },
          },
        });
      }
    }

    // 2. Category Revenue Donut
    if (donutRef.current) {
      const ctx = donutRef.current.getContext('2d');
      if (ctx) {
        const cats = analytics.category_revenue;
        charts.current.donut = new Chart(ctx, {
          type: 'doughnut',
          data: {
            labels: cats.map((c) => c.category),
            datasets: [
              {
                data: cats.map((c) => c.revenue),
                backgroundColor: cats.map((_, idx) => CATEGORY_COLORS[idx % CATEGORY_COLORS.length]),
                borderColor: '#141c2b',
                borderWidth: 2,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '65%',
            plugins: {
              legend: { display: false },
              tooltip: {
                backgroundColor: '#0f172a',
                callbacks: {
                  label: (c) => {
                    const item = cats[c.dataIndex];
                    return ` ${item.category}: ₹${item.revenue.toLocaleString('en-IN')} (${item.share_pct}%)`;
                  },
                },
              },
            },
          },
        });
      }
    }

    // 3. Top 5 Items Bar
    if (topItemsRef.current) {
      const ctx = topItemsRef.current.getContext('2d');
      if (ctx) {
        const top5 = analytics.top_items.slice(0, 5);
        charts.current.topItems = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: top5.map((t) => (t.product_name.length > 22 ? t.product_name.slice(0, 20) + '…' : t.product_name)),
            datasets: [
              {
                label: 'Revenue (₹)',
                data: top5.map((t) => t.revenue),
                backgroundColor: 'rgba(99, 102, 241, 0.85)',
                borderRadius: 6,
              },
            ],
          },
          options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { display: false },
              tooltip: {
                backgroundColor: '#0f172a',
                callbacks: {
                  title: (items) => top5[items[0].dataIndex]?.product_name || '',
                  label: (c) => ` ₹${Number(c.parsed.x).toLocaleString('en-IN')}`,
                },
              },
            },
            scales: {
              x: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' } },
              y: { grid: { display: false }, ticks: { color: '#cbd5e1', font: { size: 10 } } },
            },
          },
        });
      }
    }

    // 4. Day of Week
    if (dowRef.current) {
      const ctx = dowRef.current.getContext('2d');
      if (ctx) {
        charts.current.dow = new Chart(ctx, {
          type: 'bar',
          data: {
            labels: analytics.day_of_week.map((d) => d.day),
            datasets: [
              {
                label: 'Units Sold',
                data: analytics.day_of_week.map((d) => d.units),
                backgroundColor: 'rgba(59, 130, 246, 0.85)',
                borderRadius: 6,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              x: { grid: { display: false }, ticks: { color: '#94a3b8' } },
              y: { beginAtZero: true, grid: { color: 'rgba(255,255,255,0.05)' }, ticks: { color: '#94a3b8' } },
            },
          },
        });
      }
    }

    return () => {
      Object.values(charts.current).forEach((c) => c?.destroy());
      charts.current = {};
    };
  }, [analytics]);

  const handlePrint = () => {
    window.print();
  };

  return (
    <section className="screen active" id="screen-reports">
      <div className="screen-header">
        <div>
          <h1>Data Visualization &amp; Reports</h1>
          <p className="screen-subtitle">Store sales trends and category performance</p>
        </div>
        <div className="dv-toolbar" style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <button className="btn-outline" id="print-report-btn" onClick={handlePrint}>
            🖨 Export / Print Report
          </button>
        </div>
      </div>

      <div id="interactive-dv-container">
        <div className="inventory-filters" style={{ marginBottom: '16px' }}>
          <select
            id="rep-time-filter"
            className="filter-select"
            value={timeframe}
            onChange={(e) => setTimeframe(e.target.value)}
          >
            <option value="30">Timeframe: Last 30 Days</option>
            <option value="7">Timeframe: Last 7 Days</option>
            <option value="today">Timeframe: Today's Live Sales</option>
          </select>
          <select
            id="rep-cat-filter"
            className="filter-select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="all">Category: All Categories</option>
            <option value="Bakery">Bakery</option>
            <option value="Dairy">Dairy</option>
            <option value="Grocery">Grocery</option>
            <option value="Personal">Personal</option>
            <option value="Snacks">Snacks</option>
            <option value="Household">Household</option>
            <option value="Beverages">Beverages</option>
          </select>
          {loading && (
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Updating…</span>
          )}
        </div>

        <div className="reports-grid">
          {/* Large Daily Sales & Forecast Trend */}
          <div className="card chart-card large-chart">
            <div className="card-header">
              <div>
                <span className="card-title">Daily Sales Trend &amp; Revenue Dynamics</span>
              </div>
              <div className="chart-legend">
                <span className="leg-dot blue-dot"></span> Revenue (₹)
                <span className="leg-dot" style={{ background: '#10b981', marginLeft: '12px' }}></span> Units Sold
              </div>
            </div>
            <div className="chart-box" style={{ height: '250px' }}>
              <canvas ref={dailyTrendRef} id="dailySalesCanvas"></canvas>
            </div>
          </div>

          {/* Category Distribution Donut */}
          <div className="card">
            <div className="card-header"><span className="card-title">Revenue by Product Category</span></div>
            <div className="chart-box" style={{ height: '200px' }}>
              <canvas ref={donutRef} id="donutCanvas"></canvas>
            </div>
            <div className="donut-total" style={{ textAlign: 'center', marginTop: '10px' }}>
              <span id="donut-total-val" style={{ fontWeight: 700, color: 'var(--text-primary)', fontSize: '15px' }}>
                ₹{(analytics?.store_total_revenue ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}
              </span>{' '}
              <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Total Store Sales</span>
            </div>
          </div>

          {/* Top Products by Revenue */}
          <div className="card">
            <div className="card-header"><span className="card-title">Top 5 High-Revenue Items</span></div>
            <div className="chart-box" style={{ height: '220px' }}>
              <canvas ref={topItemsRef} id="topItemsCanvas"></canvas>
            </div>
          </div>

          {/* Day of Week Distribution */}
          <div className="card">
            <div className="card-header"><span className="card-title">Peak Sales by Day of Week</span></div>
            <div className="chart-box" style={{ height: '200px' }}>
              <canvas ref={dowRef} id="dowCanvas"></canvas>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};
