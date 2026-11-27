import csv
import io
import os
import re
from datetime import date, datetime, timedelta
from typing import Optional
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, Response, request, redirect, url_for, render_template_string

load_dotenv(".env.local")
load_dotenv()

app = Flask(__name__)

STATUS_ORDER = ["EXPIRED", "EXPIRING SOON", "NO RECORD", "IN DATE"]

HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Training Matrix Dashboard</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.3/dist/chart.umd.min.js"></script>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px; background: #f6f8fa; color: #1f2328; }
    .container { max-width: 1520px; margin: 0 auto; }
    .top-header { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; }
    h1 { margin-bottom: 6px; }
    h2 { margin-top: 24px; margin-bottom: 10px; font-size: 18px; }
    .sub { color: #57606a; margin-top: 0; margin-bottom: 16px; }
    .tabs { display: flex; gap: 8px; margin-bottom: 20px; border-bottom: 1px solid #d0d7de; padding-bottom: 10px; flex-wrap: wrap; }
    .tab-link { padding: 8px 16px; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 14px; color: #57606a; background: #eaeef2; }
    .tab-link.active { background: #0969da; color: #fff; }
    .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 16px; margin-bottom: 20px; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 16px; margin-bottom: 20px; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 20px; }
    .kpi-card { background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 14px 16px; }
    .kpi-label { font-size: 12px; font-weight: 700; text-transform: uppercase; color: #57606a; letter-spacing: 0.03em; }
    .kpi-value { font-size: 28px; font-weight: 700; margin: 6px 0 4px; color: #1f2328; }
    .kpi-sub { font-size: 12px; color: #57606a; }
    .card { background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 16px; }
    .card h3 { margin-top: 0; font-size: 15px; }
    label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }
    select, input[type="text"], input[type="number"], button { padding: 8px 10px; border: 1px solid #afb8c1; border-radius: 6px; background: #fff; font-size: 13px; }
    .card select, .card input[type="text"], .card button { width: 100%; box-sizing: border-box; }
    select[multiple] { height: 130px; }
    button { background: #0969da; color: #fff; border: none; font-weight: 600; cursor: pointer; }
    .card button { margin-top: 10px; }
    button:hover { background: #0550ae; }
    .btn-clear { background: #6e7781; margin-top: 6px; }
    .btn-clear:hover { background: #57606a; }
    .btn-small { padding: 4px 8px; font-size: 12px; }
    .btn-delete { background: #cf222e; }
    .btn-delete:hover { background: #a40e26; }

    .status-list { display: flex; flex-wrap: wrap; gap: 8px; }
    .status-chip {
      display: inline-block;
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid #d0d7de;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
    }
    .chip-ALL { background: #eaeef2; color: #1f2328; border-color: #8c959f; }
    .chip-EXPIRED { background: #ffebe9; color: #cf222e; border-color: #ff8182; }
    .chip-EXPIRING-SOON { background: #fff8c5; color: #9a6700; border-color: #d4a72c; }
    .chip-IN-DATE { background: #dafbe1; color: #1a7f37; border-color: #4ac26b; }
    .chip-NO-RECORD { background: #f0f2f5; color: #57606a; border-color: #afb8c1; }
    .status-chip.active { outline: 2px solid #1f2328; outline-offset: 1px; }

    .table-toolbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 10px;
    }
    .table-toolbar h2 { margin: 0; }
    .toolbar-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .toggle-link {
      display: inline-block;
      padding: 6px 12px;
      border-radius: 6px;
      border: 1px solid #0969da;
      background: #fff;
      color: #0969da;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
    }
    .toggle-link.active {
      background: #0969da;
      color: #fff;
    }
    .export-link {
      display: inline-block;
      padding: 6px 12px;
      border-radius: 6px;
      border: 1px solid #1a7f37;
      background: #1a7f37;
      color: #fff;
      text-decoration: none;
      font-size: 13px;
      font-weight: 600;
    }
    .export-link:hover { background: #116329; }

    .table-wrap {
      overflow-x: auto;
      background: #fff;
      border: 1px solid #d0d7de;
      border-radius: 8px;
      margin-bottom: 20px;
    }
    table { width: 100%; border-collapse: collapse; background: #fff; }
    th, td { padding: 10px 12px; border-bottom: 1px solid #d8dee4; text-align: left; font-size: 13px; vertical-align: middle; white-space: nowrap; }
    th { background: #f6f8fa; font-weight: 600; }
    tr.total-row td { font-weight: 700; background: #f6f8fa; }
    .alert-num { color: #cf222e; font-weight: 700; }
    .ok-num { color: #1a7f37; font-weight: 700; }

    tr.row-EXPIRED td { background: #fff5f5; }
    tr.row-EXPIRING-SOON td { background: #fffbe6; }
    tr.row-IN-DATE td { background: #f3fdf6; }
    tr.row-NO-RECORD td { background: #f6f8fa; }
    tr.row-COMPLETED td { background: #f0f8ff; }

    td.cell-EXPIRED { background: #ffebe9 !important; color: #cf222e; }
    td.cell-EXPIRING-SOON { background: #fff8c5 !important; color: #9a6700; }
    td.cell-IN-DATE { background: #dafbe1 !important; color: #1a7f37; }
    td.cell-COMPLETED { background: #ddf4ff !important; color: #0969da; }
    td.cell-NO-RECORD { background: #f6f8fa !important; color: #57606a; }

    .cell-editor { display: flex; align-items: center; gap: 4px; }
    .cell-input {
      width: 112px;
      padding: 4px 6px !important;
      font-size: 12px !important;
      background: rgba(255, 255, 255, 0.9) !important;
      color: #1f2328 !important;
    }
    .cell-status-hint { font-size: 11px; font-weight: 600; display: block; margin-bottom: 3px; }

    tr.course-EXPIRED td { background: #fff5f5; }
    tr.course-EXPIRING-SOON td { background: #fffbe6; }
    tr.course-IN-DATE td { background: #f3fdf6; }
    tr.course-COMPLETED td { background: #f0f8ff; }
    tr.course-NO-RECORD td { background: #f6f8fa; }

    .badge { padding: 3px 8px; border-radius: 12px; font-size: 12px; font-weight: 600; display: inline-block; }
    .EXPIRED { background: #ffebe9; color: #cf222e; }
    .EXPIRING\\ SOON { background: #fff8c5; color: #9a6700; }
    .NO\\ RECORD { background: #eaeef2; color: #57606a; }
    .IN\\ DATE { background: #dafbe1; color: #1a7f37; }
    .COMPLETED { background: #ddf4ff; color: #0969da; }
    .muted { color: #57606a; font-size: 13px; }
    .flash { padding: 10px 14px; border-radius: 6px; margin-bottom: 16px; font-size: 13px; font-weight: 500; }
    .flash-ok { background: #dafbe1; color: #1a7f37; border: 1px solid #82c995; }
    .flash-err { background: #ffebe9; color: #cf222e; border: 1px solid #ff8182; }
    .inline-form { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
    .add-box { background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 14px 16px; margin-bottom: 16px; }
    .dash-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; background: #fff; border: 1px solid #d0d7de; border-radius: 8px; padding: 12px 16px; margin-bottom: 18px; }

    .chart-layout {
      display: grid;
      grid-template-columns: minmax(220px, 280px) 1fr;
      gap: 16px;
      align-items: center;
    }
    .chart-canvas-wrap { position: relative; height: 230px; width: 100%; }
    .pct-legend { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 8px; }
    .pct-legend-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      padding: 6px 10px;
      border-radius: 6px;
      background: #f6f8fa;
      font-size: 13px;
    }
    .pct-legend-left { display: flex; align-items: center; gap: 8px; }
    .swatch { width: 12px; height: 12px; border-radius: 3px; display: inline-block; flex-shrink: 0; }
    .pct-legend-val { font-weight: 700; white-space: nowrap; }
    @media (max-width: 640px) {
      .chart-layout { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
<div class="container">
  <div class="top-header">
    <div>
      <h1>Training Matrix Dashboard</h1>
      <p class="sub">Switch between the Training Dashboard (Home), Active Operatives, Subcontractors, and Archived Leavers.</p>
    </div>
    {% if active_tab != 'dashboard' %}
      <a class="toggle-link" href="/?tab=dashboard&amber_days={{ amber_days }}">← Home (Training Dashboard)</a>
    {% endif %}
  </div>

  <div class="tabs">
    <a class="tab-link {% if active_tab == 'dashboard' %}active{% endif %}" href="/?tab=dashboard&amber_days={{ amber_days }}">Home / Training Dashboard</a>
    <a class="tab-link {% if active_tab == 'operatives' %}active{% endif %}" href="/?tab=operatives{% if show_courses %}&show_courses=1{% endif %}">Active Operatives</a>
    <a class="tab-link {% if active_tab == 'subcontractors' %}active{% endif %}" href="/?tab=subcontractors{% if show_courses %}&show_courses=1{% endif %}">Subcontractors</a>
    <a class="tab-link {% if active_tab == 'leavers' %}active{% endif %}" href="/?tab=leavers">Leavers (Archived)</a>
  </div>

  {% if message %}
    <div class="flash {{ 'flash-err' if is_error else 'flash-ok' }}">{{ message }}</div>
  {% endif %}

  {% if active_tab == 'dashboard' %}
    <div class="dash-bar">
      <div>
        <strong>TRAINING COMPLIANCE DASHBOARD</strong>
        <span class="muted"> — Position as at {{ today_str }} | Live data (Active Operatives; leavers excluded)</span>
      </div>
      <form method="get" class="inline-form">
        <input type="hidden" name="tab" value="dashboard" />
        <label for="amber_days" style="margin: 0;">Amber warning window (days):</label>
        <input id="amber_days" type="number" name="amber_days" min="1" max="365" value="{{ amber_days }}" style="width: 76px;" />
        <button type="submit" class="btn-small">Apply</button>
      </form>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Active Operatives</div>
        <div class="kpi-value">{{ dash.active_operatives_count }}</div>
        <div class="kpi-sub">Current workforce</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Total Training Records</div>
        <div class="kpi-value">{{ dash.total_records }}</div>
        <div class="kpi-sub">All entries on active operatives</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Overall Compliance</div>
        <div class="kpi-value">{{ "%.1f"|format(dash.overall_compliance_pct) }}%</div>
        <div class="kpi-sub">(In date + Expiring soon + Completed) / Total</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Archived (Leavers)</div>
        <div class="kpi-value">{{ dash.leavers_count }}</div>
        <div class="kpi-sub">Excluded from all dashboard figures</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>Training Record Status (All Active Records)</h3>
        <div class="table-wrap" style="margin-bottom: 0;">
          <table>
            <thead>
              <tr>
                <th>Status</th>
                <th>Records</th>
                <th>% of Total</th>
              </tr>
            </thead>
            <tbody>
              {% for item in dash.record_status_rows %}
                <tr class="row-{{ item.row_slug }}">
                  <td><span class="badge {{ item.badge_class }}">{{ item.label }}</span></td>
                  <td>{{ item.count }}</td>
                  <td>{{ "%.1f"|format(item.pct) }}%</td>
                </tr>
              {% endfor %}
              <tr class="total-row">
                <td>TOTAL RECORDS</td>
                <td>{{ dash.total_records }}</td>
                <td>{{ "%.1f"|format(100.0 if dash.total_records > 0 else 0.0) }}%</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>Training Record Status Breakdown (% Share)</h3>
        {% if dash.total_records > 0 %}
          <div class="chart-layout">
            <div class="chart-canvas-wrap">
              <canvas id="recordStatusPieChart"></canvas>
            </div>
            <ul class="pct-legend">
              {% for item in dash.record_status_rows %}
                <li class="pct-legend-item">
                  <span class="pct-legend-left">
                    <span class="swatch" style="background: {{ item.color }};"></span>
                    <span>{{ item.label }}</span>
                  </span>
                  <span class="pct-legend-val">{{ "%.1f"|format(item.pct) }}% ({{ item.count }})</span>
                </li>
              {% endfor %}
            </ul>
          </div>
        {% else %}
          <p class="muted">No active training records available to chart.</p>
        {% endif %}
      </div>
    </div>

    <div class="card" style="margin-bottom: 20px;">
      <h3>Operative Status (Worst Status per Operative)</h3>
      <div class="table-wrap" style="margin-bottom: 0;">
        <table>
          <thead>
            <tr>
              <th>Overall Status</th>
              <th>Operatives</th>
              <th>% of Total</th>
            </tr>
          </thead>
          <tbody>
            {% for item in dash.operative_status_rows %}
              <tr class="row-{{ item.row_slug }}">
                <td><span class="badge {{ item.badge_class }}">{{ item.label }}</span></td>
                <td>{{ item.count }}</td>
                <td>{{ "%.1f"|format(item.pct) }}%</td>
              </tr>
            {% endfor %}
            <tr class="total-row">
              <td>TOTAL OPERATIVES</td>
              <td>{{ dash.active_operatives_count }}</td>
              <td>{{ "%.1f"|format(100.0 if dash.active_operatives_count > 0 else 0.0) }}%</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <h2>Data Checks (Should All Be Zero)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Check</th>
            <th>Count</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Leaving date entered — still on ACTIVE tab</td>
            <td class="{{ 'alert-num' if dash.checks.leaving_on_active > 0 else 'ok-num' }}">{{ dash.checks.leaving_on_active }}</td>
          </tr>
          <tr>
            <td>Operatives with no induction date</td>
            <td class="{{ 'alert-num' if dash.checks.no_induction > 0 else 'ok-num' }}">{{ dash.checks.no_induction }}</td>
          </tr>
          <tr>
            <td>Operatives with no start date</td>
            <td class="{{ 'alert-num' if dash.checks.no_start > 0 else 'ok-num' }}">{{ dash.checks.no_start }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h2>Priority Action — Operatives (Most Expired, Then Expiring, Then Missing)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Operative</th>
            <th>Expired</th>
            <th>Expiring Soon</th>
            <th>No Record</th>
            <th>Next Expiry</th>
            <th>Overall Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {% for op in dash.priority_operatives %}
            {% set r_slug = op.overall_status | replace(' ', '-') %}
            <tr class="row-{{ r_slug }}">
              <td>{{ op.display_name }} ({{ op.uid }})</td>
              <td>{{ op.expired_count }}</td>
              <td>{{ op.expiring_soon_count }}</td>
              <td>{{ op.no_record_count }}</td>
              <td>{{ op.next_expiry or "-" }}</td>
              <td><span class="badge {{ op.overall_status }}">{{ op.overall_status }}</span></td>
              <td><a href="/?tab=operatives&uid={{ op.uid | urlencode }}">Manage Courses</a></td>
            </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>

    <h2>Top 10 Courses Requiring Action (Most Expired, Then Expiring, Then Missing)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Course</th>
            <th>Expired</th>
            <th>Expiring Soon</th>
            <th>No Record</th>
            <th>Records</th>
            <th>Compliance</th>
          </tr>
        </thead>
        <tbody>
          {% for c in dash.top_10_courses %}
            <tr class="row-{{ c.row_slug }}">
              <td>{{ c.course_name }}</td>
              <td>{{ c.expired_count }}</td>
              <td>{{ c.expiring_soon_count }}</td>
              <td>{{ c.no_record_count }}</td>
              <td>{{ c.total_records }}</td>
              <td>{{ "%.0f"|format(c.compliance_pct) }}%</td>
            </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>

    <h2>Training Course Breakdown (All Courses, Active Operatives Only)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Course</th>
            <th>Records</th>
            <th>In Date</th>
            <th>Expiring Soon</th>
            <th>Expired</th>
            <th>No Record</th>
            <th>Compliance</th>
          </tr>
        </thead>
        <tbody>
          {% for c in dash.all_courses_breakdown %}
            <tr class="row-{{ c.row_slug }}">
              <td>{{ c.course_name }}</td>
              <td>{{ c.total_records }}</td>
              <td>{{ c.in_date_count }}</td>
              <td>{{ c.expiring_soon_count }}</td>
              <td>{{ c.expired_count }}</td>
              <td>{{ c.no_record_count }}</td>
              <td>{{ "%.0f"|format(c.compliance_pct) }}%</td>
            </tr>
          {% endfor %}
          <tr class="total-row">
            <td>TOTAL</td>
            <td>{{ dash.total_records }}</td>
            <td>{{ dash.in_date_records }}</td>
            <td>{{ dash.expiring_soon_records }}</td>
            <td>{{ dash.expired_records }}</td>
            <td>{{ dash.no_record_records }}</td>
            <td>{{ "%.0f"|format(dash.overall_compliance_pct) }}%</td>
          </tr>
        </tbody>
      </table>
    </div>

    {% if dash.total_records > 0 %}
      <script>
        (() => {
          const canvas = document.getElementById("recordStatusPieChart");
          if (!canvas || typeof Chart === "undefined") return;

          const labels = {{ dash.pie_labels | tojson }};
          const counts = {{ dash.pie_counts | tojson }};
          const percentages = {{ dash.pie_percentages | tojson }};
          const colors = {{ dash.pie_colors | tojson }};

          new Chart(canvas, {
            type: "pie",
            data: {
              labels: labels,
              datasets: [{
                data: counts,
                backgroundColor: colors,
                borderColor: "#ffffff",
                borderWidth: 2
              }]
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              plugins: {
                legend: { display: false },
                tooltip: {
                  callbacks: {
                    label: function(ctx) {
                      const idx = ctx.dataIndex;
                      const pct = percentages[idx] !== undefined ? percentages[idx].toFixed(1) : "0.0";
                      return ` ${ctx.label}: ${ctx.parsed} (${pct}%)`;
                    }
                  }
                }
              }
            }
          });
        })();
      </script>
    {% endif %}

  {% elif active_tab == 'leavers' %}
    <div class="dash-bar">
      <div>
        <strong>ARCHIVED OPERATIVES (LEAVERS)</strong>
        <span class="muted"> — Historical records excluded from active compliance figures</span>
      </div>
      <form method="get" class="inline-form">
        <input type="hidden" name="tab" value="leavers" />
        <label for="leaver_q" style="margin: 0;">Search:</label>
        <input id="leaver_q" type="text" name="q" value="{{ search_query }}" placeholder="Name, UID, or Role" />
        <button type="submit" class="btn-small">Search</button>
        {% if search_query %}
          <a class="toggle-link" href="/?tab=leavers">Reset</a>
        {% endif %}
      </form>
    </div>

    <div class="table-toolbar">
      <h2>Archived Leavers ({{ leavers | length }})</h2>
    </div>

    {% if leavers %}
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>UID</th>
              <th>Status</th>
              <th>First Name</th>
              <th>Surname</th>
              <th>Job Role</th>
              <th>Date Left</th>
              <th>Overall Status</th>
              <th>Expired</th>
              <th>Expiring Soon</th>
              <th>In Date</th>
              <th>No Record</th>
              <th>Completed</th>
              <th>Next Expiry</th>
            </tr>
          </thead>
          <tbody>
            {% for l in leavers %}
              {% set l_status = l.overall_status or 'NO RECORD' %}
              {% set l_slug = l_status | replace(' ', '-') %}
              <tr class="row-{{ l_slug }}">
                <td>{{ l.uid }}</td>
                <td>{{ l.status or 'leaver' }}</td>
                <td>{{ l.first_name or '-' }}</td>
                <td>{{ l.surname or '-' }}</td>
                <td>{{ l.job_role or '-' }}</td>
                <td>{{ l.date_left or '-' }}</td>
                <td><span class="badge {{ l_status }}">{{ l_status }}</span></td>
                <td>{{ l.expired_count or 0 }}</td>
                <td>{{ l.expiring_soon_count or 0 }}</td>
                <td>{{ l.in_date_count or 0 }}</td>
                <td>{{ l.no_record_count or 0 }}</td>
                <td>{{ l.completed_count or 0 }}</td>
                <td>{{ l.next_expiry or '-' }}</td>
              </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    {% else %}
      <p class="muted">No archived leavers found.</p>
    {% endif %}

  {% else %}
    <div class="grid-4">
      <form method="get" class="card">
        <input type="hidden" name="tab" value="{{ active_tab }}" />
        {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
        <h3>1. Search</h3>
        <label for="q">Name, UID{% if active_tab == 'subcontractors' %}, or Company{% endif %}</label>
        <input id="q" type="text" name="q" value="{{ search_query }}" placeholder="{% if active_tab == 'operatives' %}e.g. Smith or 0104{% else %}e.g. 0226, Name, or Company{% endif %}" />
        <button type="submit">Search</button>
        <a href="/?tab={{ active_tab }}{% if show_courses %}&show_courses=1{% endif %}"><button type="button" class="btn-clear">Reset Filter</button></a>
      </form>

      <form method="get" class="card">
        <input type="hidden" name="tab" value="{{ active_tab }}" />
        {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
        <h3>2. Single {{ 'Operative' if active_tab == 'operatives' else 'Subcontractor' }}</h3>
        <label for="uid">Select a person</label>
        <select id="uid" name="uid" onchange="this.form.submit()">
          <option value="">-- Choose person --</option>
          {% for p in all_people %}
            <option value="{{ p.uid }}" {% if selected_uid == p.uid %}selected{% endif %}>
              {{ p.display_label }} ({{ p.overall_status }})
            </option>
          {% endfor %}
        </select>
      </form>

      <form method="get" class="card">
        <input type="hidden" name="tab" value="{{ active_tab }}" />
        {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
        <h3>3. Multiple {{ 'Operatives' if active_tab == 'operatives' else 'Subcontractors' }}</h3>
        <label for="uids">Hold Cmd/Ctrl to select multiple</label>
        <select id="uids" name="uids" multiple>
          {% for p in all_people %}
            <option value="{{ p.uid }}" {% if p.uid in selected_uids %}selected{% endif %}>
              {{ p.display_label }} ({{ p.overall_status }})
            </option>
          {% endfor %}
        </select>
        <button type="submit">Show Selected People</button>
      </form>

      <div class="card">
        <h3>4. Overall Status</h3>
        <p class="muted">Click a status (or All Statuses) to list matching people:</p>
        <div class="status-list">
          <a class="status-chip chip-ALL {% if selected_status == 'ALL' %}active{% endif %}"
             href="/?tab={{ active_tab }}&status=ALL{% if show_courses %}&show_courses=1{% endif %}">
            ALL STATUSES ({{ all_people | length }})
          </a>
          {% for st in status_counts %}
            {% set st_slug = st.overall_status | replace(' ', '-') %}
            <a class="status-chip chip-{{ st_slug }} {% if selected_status == st.overall_status %}active{% endif %}"
               href="/?tab={{ active_tab }}&status={{ st.overall_status | urlencode }}{% if show_courses %}&show_courses=1{% endif %}">
              {{ st.overall_status }} ({{ st.cnt }})
            </a>
          {% endfor %}
        </div>
      </div>
    </div>

    {% if matched_people is not none %}
      <div class="table-toolbar">
        <h2>{{ 'Active Operatives' if active_tab == 'operatives' else 'Subcontractors' }} ({{ matched_people | length }})</h2>
        <div class="toolbar-actions">
          <a class="export-link" href="{{ export_csv_url }}">Export CSV</a>
          <a class="toggle-link {% if show_courses %}active{% endif %}"
             href="{{ toggle_courses_url }}">
            {{ 'Hide Courses Across' if show_courses else 'Show All Courses Across' }}
          </a>
        </div>
      </div>

      {% if matched_people %}
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                {% if active_tab == 'operatives' %}
                  <th>UID</th>
                  <th>Status</th>
                  <th>First Name</th>
                  <th>Surname</th>
                  <th>Job Role</th>
                {% else %}
                  <th>UID</th>
                  <th>Status</th>
                  <th>Company</th>
                  <th>Name</th>
                {% endif %}
                <th>Overall Status</th>
                <th>Compliance %</th>
                <th>Expired</th>
                <th>Expiring Soon</th>
                <th>No Record</th>
                <th>Completed</th>
                <th>Next Expiry</th>
                <th>Detail</th>
                {% if show_courses %}
                  {% for cobj in matrix_courses %}
                    <th>{{ cobj.course_name }}</th>
                  {% endfor %}
                {% endif %}
              </tr>
            </thead>
            <tbody>
              {% for p in matched_people %}
                {% set row_slug = p.overall_status | replace(' ', '-') %}
                <tr class="row-{{ row_slug }}">
                  {% if active_tab == 'operatives' %}
                    <td>{{ p.uid }}</td>
                    <td>{{ p.status }}</td>
                    <td>{{ p.first_name }}</td>
                    <td>{{ p.surname }}</td>
                    <td>{{ p.job_role or "-" }}</td>
                  {% else %}
                    <td>{{ p.uid }}</td>
                    <td>{{ p.status or "-" }}</td>
                    <td>{{ p.company_name or "-" }}</td>
                    <td>{{ p.full_name or "-" }}</td>
                  {% endif %}
                  <td><span class="badge {{ p.overall_status }}">{{ p.overall_status }}</span></td>
                  <td>{{ p.compliance_pct }}%</td>
                  <td>{{ p.expired_count }}</td>
                  <td>{{ p.expiring_soon_count }}</td>
                  <td>{{ p.no_record_count }}</td>
                  <td>{{ p.completed_count }}</td>
                  <td>{{ p.next_expiry or "-" }}</td>
                  <td><a href="/?tab={{ active_tab }}&uid={{ p.uid | urlencode }}{% if show_courses %}&show_courses=1{% endif %}">Manage Courses</a></td>
                  {% if show_courses %}
                    {% set person_courses = matrix_by_uid.get(p.uid, {}) %}
                    {% for cobj in matrix_courses %}
                      {% set cname = cobj.course_name %}
                      {% set cid = cobj.id %}
                      {% set cell = person_courses.get(cname) %}
                      {% set c_status = cell.computed_status if cell else 'NO RECORD' %}
                      {% set c_slug = c_status | replace(' ', '-') %}
                      {% set c_val = cell.raw_value if cell and cell.raw_value and cell.raw_value != '-' else '' %}
                      <td class="cell-{{ c_slug }}">
                        <span class="cell-status-hint">{{ c_status }}</span>
                        <div class="cell-editor">
                          <form method="post" action="/update-record" class="cell-editor">
                            <input type="hidden" name="tab" value="{{ active_tab }}" />
                            <input type="hidden" name="uid" value="{{ p.uid }}" />
                            <input type="hidden" name="course_id" value="{{ cid }}" />
                            <input type="hidden" name="show_courses" value="1" />
                            {% if search_query %}<input type="hidden" name="q" value="{{ search_query }}" />{% endif %}
                            {% if selected_uid %}<input type="hidden" name="filter_uid" value="{{ selected_uid }}" />{% endif %}
                            {% if selected_status %}<input type="hidden" name="status" value="{{ selected_status }}" />{% endif %}
                            {% for su in selected_uids %}<input type="hidden" name="uids" value="{{ su }}" />{% endfor %}
                            <input type="text" name="raw_value" value="{{ c_val }}" placeholder="Date / REQUIRED" class="cell-input" />
                            <button type="submit" class="btn-small">Save</button>
                          </form>
                          {% if cell and cell.entry_kind != 'NO RECORD' %}
                            <form method="post" action="/delete-record" class="cell-editor">
                              <input type="hidden" name="tab" value="{{ active_tab }}" />
                              <input type="hidden" name="uid" value="{{ p.uid }}" />
                              <input type="hidden" name="course_id" value="{{ cid }}" />
                              <input type="hidden" name="show_courses" value="1" />
                              {% if search_query %}<input type="hidden" name="q" value="{{ search_query }}" />{% endif %}
                              {% if selected_uid %}<input type="hidden" name="filter_uid" value="{{ selected_uid }}" />{% endif %}
                              {% if selected_status %}<input type="hidden" name="status" value="{{ selected_status }}" />{% endif %}
                              {% for su in selected_uids %}<input type="hidden" name="uids" value="{{ su }}" />{% endfor %}
                              <button type="submit" class="btn-small btn-delete" title="Clear record">✕</button>
                            </form>
                          {% endif %}
                        </div>
                      </td>
                    {% endfor %}
                  {% endif %}
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      {% else %}
        <p class="muted">No records matched the selected filter.</p>
      {% endif %}
    {% endif %}

    {% if single_person_records is not none %}
      <h2>Course Records for {{ single_person_label }} ({{ single_person_records | length }})</h2>

      {% if available_courses %}
        <form method="post" action="/update-record" class="add-box">
          <input type="hidden" name="tab" value="{{ active_tab }}" />
          <input type="hidden" name="uid" value="{{ selected_uid }}" />
          <input type="hidden" name="filter_uid" value="{{ selected_uid }}" />
          {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
          <label>Add New Course Record</label>
          <div class="inline-form">
            <select name="course_id" required>
              <option value="">-- Select course --</option>
              {% for c in available_courses %}
                <option value="{{ c.id }}">{{ c.course_name }}{% if c.renewal_cycle_text %} ({{ c.renewal_cycle_text }}){% endif %}</option>
              {% endfor %}
            </select>
            <input type="text" name="raw_value" placeholder="e.g. 1-Jul-29, REQUIRED, COMPLETED, or note" required style="min-width: 260px;" />
            <button type="submit" class="btn-small">Add Record</button>
          </div>
        </form>
      {% endif %}

      {% if single_person_records %}
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Course</th>
                <th>Renewal Cycle</th>
                <th>Status</th>
                <th>Entry Kind</th>
                <th>Parsed Expiry</th>
                <th>Update Value / Date / Status</th>
              </tr>
            </thead>
            <tbody>
              {% for rec in single_person_records %}
                {% set course_slug = rec.computed_status | replace(' ', '-') %}
                <tr class="course-{{ course_slug }}">
                  <td>{{ rec.course_name }}</td>
                  <td>{{ rec.renewal_cycle_text or "-" }}</td>
                  <td><span class="badge {{ rec.computed_status }}">{{ rec.computed_status }}</span></td>
                  <td>{{ rec.entry_kind }}</td>
                  <td>{{ rec.expiry_date or "-" }}</td>
                  <td>
                    <div class="inline-form">
                      <form method="post" action="/update-record" class="inline-form">
                        <input type="hidden" name="tab" value="{{ active_tab }}" />
                        <input type="hidden" name="uid" value="{{ selected_uid }}" />
                        <input type="hidden" name="filter_uid" value="{{ selected_uid }}" />
                        <input type="hidden" name="course_id" value="{{ rec.course_id }}" />
                        {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
                        <input type="text" name="raw_value" value="{{ rec.raw_value }}" style="width: 190px;" />
                        <button type="submit" class="btn-small">Save</button>
                      </form>
                      <form method="post" action="/delete-record" class="inline-form">
                        <input type="hidden" name="tab" value="{{ active_tab }}" />
                        <input type="hidden" name="uid" value="{{ selected_uid }}" />
                        <input type="hidden" name="filter_uid" value="{{ selected_uid }}" />
                        <input type="hidden" name="course_id" value="{{ rec.course_id }}" />
                        {% if show_courses %}<input type="hidden" name="show_courses" value="1" />{% endif %}
                        <button type="submit" class="btn-small btn-delete">Clear</button>
                      </form>
                    </div>
                  </td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      {% else %}
        <p class="muted">No training records recorded yet for this person.</p>
      {% endif %}
    {% endif %}
  {% endif %}
</div>
</body>
</html>
"""


def get_conn():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set.")
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)


def parse_date_val(val) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val

    s = str(val).strip()
    if not s or s.upper() in {"-", "N/A", "REQUIRED", "COMPLETED", "DONE"}:
        return None
    if re.fullmatch(r"\d{4}", s):
        return None

    formats = (
        "%d-%b-%y",
        "%d-%b-%Y",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%d.%m.%Y",
        "%d.%m.%y",
        "%Y-%m-%d",
        "%b %d, %Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def classify_input_value(raw_str: str) -> tuple[str, Optional[date], str]:
    raw = raw_str.strip()
    upper = raw.upper()
    if upper == "REQUIRED":
        return ("REQUIRED", None, raw)
    if upper in {"COMPLETED", "DONE"}:
        return ("COMPLETED", None, raw)
    parsed = parse_date_val(raw)
    if parsed is not None:
        return ("EXPIRY_DATE", parsed, raw)
    return ("NOTE", None, raw)


def normalize_tab(tab_val: Optional[str]) -> str:
    val = (tab_val or "").strip().lower()
    if val in {"", "home", "dashboard"}:
        return "dashboard"
    if val == "subcontractors":
        return "subcontractors"
    if val == "leavers":
        return "leavers"
    if val == "operatives":
        return "operatives"
    return "dashboard"


def compute_record_status(rec: dict, today: date, amber_days: int) -> str:
    kind = (rec.get("entry_kind") or "").upper()
    exp = rec.get("expiry_date")
    if isinstance(exp, datetime):
        exp = exp.date()
    if not exp and rec.get("raw_value"):
        exp = parse_date_val(rec.get("raw_value"))

    if kind == "COMPLETED" or (rec.get("raw_value") or "").strip().upper() in {"COMPLETED", "DONE"}:
        return "COMPLETED"
    if exp is not None:
        if exp < today:
            return "EXPIRED"
        if exp <= today + timedelta(days=amber_days):
            return "EXPIRING SOON"
        return "IN DATE"
    return "NO RECORD"


def worst_course_status(expired_cnt: int, soon_cnt: int, missing_cnt: int) -> str:
    if expired_cnt > 0:
        return "EXPIRED"
    if soon_cnt > 0:
        return "EXPIRING SOON"
    if missing_cnt > 0:
        return "NO RECORD"
    return "IN DATE"


def build_training_dashboard_data(cur, amber_days: int = 90) -> dict:
    today = date.today()

    cur.execute("""
                SELECT uid, status, first_name, surname, job_role, date_left, induction_date, start_date
                FROM operatives
                ORDER BY uid
                """)
    operatives_rows = cur.fetchall()

    leavers_count = 0
    leaving_on_active = 0
    no_induction = 0
    no_start = 0

    for op in operatives_rows:
        st_lower = (op.get("status") or "").strip().lower()
        if st_lower == "active":
            if op.get("date_left"):
                leaving_on_active += 1
            if not op.get("induction_date"):
                no_induction += 1
            if not op.get("start_date"):
                no_start += 1
        else:
            leavers_count += 1

    cur.execute("""
                SELECT uid, status, first_name, surname, job_role, overall_status, compliance_pct,
                       expired_count, expiring_soon_count, in_date_count, no_record_count,
                       completed_count, next_expiry
                FROM v_operative_compliance
                WHERE LOWER(COALESCE(status, '')) = 'active'
                ORDER BY uid
                """)
    compliance_rows = cur.fetchall()

    in_date_records = sum(r.get("in_date_count") or 0 for r in compliance_rows)
    expiring_soon_records = sum(r.get("expiring_soon_count") or 0 for r in compliance_rows)
    expired_records = sum(r.get("expired_count") or 0 for r in compliance_rows)
    no_record_records = sum(r.get("no_record_count") or 0 for r in compliance_rows)
    completed_records = sum(r.get("completed_count") or 0 for r in compliance_rows)

    total_records = (
            in_date_records
            + expiring_soon_records
            + expired_records
            + no_record_records
            + completed_records
    )
    compliant_records = in_date_records + expiring_soon_records + completed_records
    overall_compliance_pct = (
        (compliant_records / total_records * 100.0) if total_records > 0 else 0.0
    )

    def pct(n: int) -> float:
        return (n / total_records * 100.0) if total_records > 0 else 0.0

    record_status_rows = [
        {
            "label": "In date",
            "badge_class": "IN DATE",
            "row_slug": "IN-DATE",
            "color": "#2da44e",
            "count": in_date_records,
            "pct": pct(in_date_records),
        },
        {
            "label": "Expiring soon",
            "badge_class": "EXPIRING SOON",
            "row_slug": "EXPIRING-SOON",
            "color": "#d4a72c",
            "count": expiring_soon_records,
            "pct": pct(expiring_soon_records),
        },
        {
            "label": "Expired",
            "badge_class": "EXPIRED",
            "row_slug": "EXPIRED",
            "color": "#cf222e",
            "count": expired_records,
            "pct": pct(expired_records),
        },
        {
            "label": "No record / missing",
            "badge_class": "NO RECORD",
            "row_slug": "NO-RECORD",
            "color": "#8c959f",
            "count": no_record_records,
            "pct": pct(no_record_records),
        },
        {
            "label": "Completed - no expiry date",
            "badge_class": "COMPLETED",
            "row_slug": "COMPLETED",
            "color": "#0969da",
            "count": completed_records,
            "pct": pct(completed_records),
        },
    ]

    op_has_expired = 0
    op_has_expiring = 0
    op_has_missing = 0
    op_fully_in_date = 0
    priority_ops = []

    for r in compliance_rows:
        op_exp = r.get("expired_count") or 0
        op_soon = r.get("expiring_soon_count") or 0
        op_miss = r.get("no_record_count") or 0

        if op_exp > 0:
            overall_status = "EXPIRED"
            op_has_expired += 1
        elif op_soon > 0:
            overall_status = "EXPIRING SOON"
            op_has_expiring += 1
        elif op_miss > 0:
            overall_status = "NO RECORD"
            op_has_missing += 1
        else:
            overall_status = "IN DATE"
            op_fully_in_date += 1

        next_exp = r.get("next_expiry")
        if isinstance(next_exp, (date, datetime)):
            next_exp_str = next_exp.date().isoformat() if isinstance(next_exp, datetime) else next_exp.isoformat()
        else:
            next_exp_str = str(next_exp) if next_exp else None

        full_name = f"{r.get('first_name') or ''} {r.get('surname') or ''}".strip() or "Unnamed"
        priority_ops.append({
            "uid": r["uid"],
            "display_name": full_name,
            "expired_count": op_exp,
            "expiring_soon_count": op_soon,
            "no_record_count": op_miss,
            "next_expiry": next_exp_str,
            "overall_status": overall_status,
        })

    active_op_total = len(compliance_rows)

    def op_pct(n: int) -> float:
        return (n / active_op_total * 100.0) if active_op_total > 0 else 0.0

    operative_status_rows = [
        {"label": "Has expired training", "badge_class": "EXPIRED", "row_slug": "EXPIRED", "count": op_has_expired, "pct": op_pct(op_has_expired)},
        {"label": "Has training expiring soon", "badge_class": "EXPIRING SOON", "row_slug": "EXPIRING-SOON", "count": op_has_expiring, "pct": op_pct(op_has_expiring)},
        {"label": "Has missing / no records", "badge_class": "NO RECORD", "row_slug": "NO-RECORD", "count": op_has_missing, "pct": op_pct(op_has_missing)},
        {"label": "Fully in date", "badge_class": "IN DATE", "row_slug": "IN-DATE", "count": op_fully_in_date, "pct": op_pct(op_fully_in_date)},
    ]

    priority_ops.sort(
        key=lambda x: (-x["expired_count"], -x["expiring_soon_count"], -x["no_record_count"], x["uid"])
    )

    active_uids = [r["uid"] for r in compliance_rows]
    cur.execute("""
                SELECT id, course_name
                FROM training_courses
                WHERE is_active = TRUE
                ORDER BY column_index NULLS LAST, course_name
                """)
    courses = cur.fetchall()

    records_by_uid = {uid: {} for uid in active_uids}
    if active_uids:
        cur.execute("""
                    SELECT uid, course_id, entry_kind, expiry_date, raw_value
                    FROM operative_training_records
                    WHERE uid = ANY(%s)
                    """, (active_uids,))
        for rec in cur.fetchall():
            records_by_uid.setdefault(rec["uid"], {})[rec["course_id"]] = rec

    course_stats = {
        c["id"]: {
            "course_id": c["id"],
            "course_name": c["course_name"],
            "total_records": 0,
            "in_date_count": 0,
            "expiring_soon_count": 0,
            "expired_count": 0,
            "no_record_count": 0,
            "completed_count": 0,
        }
        for c in courses
    }

    for uid in active_uids:
        for c in courses:
            cid = c["id"]
            rec = records_by_uid.get(uid, {}).get(cid)
            status = "NO RECORD" if not rec else compute_record_status(rec, today, amber_days)
            c_stat = course_stats[cid]
            c_stat["total_records"] += 1
            if status == "EXPIRED":
                c_stat["expired_count"] += 1
            elif status == "EXPIRING SOON":
                c_stat["expiring_soon_count"] += 1
            elif status == "IN DATE":
                c_stat["in_date_count"] += 1
            elif status == "COMPLETED":
                c_stat["completed_count"] += 1
            else:
                c_stat["no_record_count"] += 1

    all_courses_breakdown = []
    for c_stat in course_stats.values():
        tot = c_stat["total_records"]
        comp = c_stat["in_date_count"] + c_stat["expiring_soon_count"] + c_stat["completed_count"]
        c_stat["compliance_pct"] = (comp / tot * 100.0) if tot > 0 else 0.0
        c_stat["row_slug"] = worst_course_status(
            c_stat["expired_count"],
            c_stat["expiring_soon_count"],
            c_stat["no_record_count"],
        ).replace(" ", "-")
        all_courses_breakdown.append(c_stat)

    top_10_courses = sorted(
        all_courses_breakdown,
        key=lambda x: (-x["expired_count"], -x["expiring_soon_count"], -x["no_record_count"], x["course_name"]),
    )[:10]

    return {
        "active_operatives_count": active_op_total,
        "total_records": total_records,
        "overall_compliance_pct": overall_compliance_pct,
        "leavers_count": leavers_count,
        "record_status_rows": record_status_rows,
        "operative_status_rows": operative_status_rows,
        "pie_labels": [row["label"] for row in record_status_rows],
        "pie_counts": [row["count"] for row in record_status_rows],
        "pie_percentages": [round(row["pct"], 1) for row in record_status_rows],
        "pie_colors": [row["color"] for row in record_status_rows],
        "checks": {
            "leaving_on_active": leaving_on_active,
            "no_induction": no_induction,
            "no_start": no_start,
        },
        "priority_operatives": priority_ops[:20],
        "top_10_courses": top_10_courses,
        "all_courses_breakdown": all_courses_breakdown,
        "in_date_records": in_date_records,
        "expiring_soon_records": expiring_soon_records,
        "expired_records": expired_records,
        "no_record_records": no_record_records,
    }


def fetch_leavers(cur, search_query: str = "") -> list[dict]:
    cur.execute("""
                SELECT uid, status, first_name, surname, job_role, date_left,
                       overall_status, expired_count, expiring_soon_count, in_date_count,
                       no_record_count, completed_count, next_expiry
                FROM v_leavers_compliance
                ORDER BY date_left DESC NULLS LAST, surname NULLS LAST, uid
                """)
    rows = cur.fetchall()
    q = (search_query or "").strip().lower()
    if not q:
        return rows

    filtered = []
    for r in rows:
        uid = (r.get("uid") or "").lower()
        first = (r.get("first_name") or "").lower()
        surname = (r.get("surname") or "").lower()
        role = (r.get("job_role") or "").lower()
        full = f"{first} {surname}".strip()
        if q in uid or q in first or q in surname or q in full or q in role:
            filtered.append(r)
    return filtered


def matches_search(person: dict, query_lower: str, tab: str) -> bool:
    if not query_lower:
        return False
    uid_val = (person.get("uid") or "").lower()
    if query_lower in uid_val:
        return True
    if tab == "operatives":
        first = (person.get("first_name") or "").lower()
        surname = (person.get("surname") or "").lower()
        role = (person.get("job_role") or "").lower()
        full = f"{first} {surname}".strip()
        return query_lower in first or query_lower in surname or query_lower in full or query_lower in role
    else:
        name_val = (person.get("full_name") or "").lower()
        company_val = (person.get("company_name") or "").lower()
        return query_lower in name_val or query_lower in company_val


def filter_people(
        all_people: list[dict],
        tab: str,
        search_query: str = "",
        selected_uid: str = "",
        selected_uids: Optional[list[str]] = None,
        selected_status: str = "",
) -> Optional[list[dict]]:
    selected_uids = selected_uids or []
    if selected_uid:
        return [p for p in all_people if p["uid"] == selected_uid]
    if search_query:
        q_lower = search_query.lower()
        return [p for p in all_people if matches_search(p, q_lower, tab)]
    if selected_uids:
        uid_set = set(selected_uids)
        return [p for p in all_people if p["uid"] in uid_set]
    if selected_status == "ALL":
        return list(all_people)
    if selected_status:
        return [p for p in all_people if p["overall_status"] == selected_status]
    return None


def fetch_people_and_counts(cur, tab: str):
    if tab == "operatives":
        cur.execute("""
                    SELECT uid, status, first_name, surname, job_role, overall_status, compliance_pct,
                           expired_count, expiring_soon_count, in_date_count, no_record_count,
                           completed_count, next_expiry
                    FROM v_operative_compliance
                    ORDER BY uid
                    """)
        rows = cur.fetchall()
        for r in rows:
            r["display_label"] = f"{r['uid']} — {r['first_name']} {r['surname']}"

        cur.execute("""
                    SELECT overall_status, COUNT(*) AS cnt
                    FROM v_operative_compliance
                    GROUP BY overall_status
                    """)
    else:
        cur.execute("""
                    SELECT uid, status, company_name, full_name,
                           overall_status, compliance_pct, expired_count, expiring_soon_count,
                           in_date_count, no_record_count, completed_count, next_expiry
                    FROM v_subcontractor_compliance
                    ORDER BY uid
                    """)
        rows = cur.fetchall()
        for r in rows:
            name_part = r.get("full_name") or "Unnamed"
            company_part = f" — {r['company_name']}" if r.get("company_name") else ""
            r["display_label"] = f"{r['uid']} — {name_part}{company_part}"

        cur.execute("""
                    SELECT overall_status, COUNT(*) AS cnt
                    FROM v_subcontractor_compliance
                    GROUP BY overall_status
                    """)

    raw_counts = {row["overall_status"]: row["cnt"] for row in cur.fetchall()}
    status_counts = [
        {"overall_status": st, "cnt": raw_counts.get(st, 0)}
        for st in STATUS_ORDER
    ]
    return rows, status_counts


def fetch_matrix_data(cur, tab: str, target_uids: list[str]):
    if not target_uids:
        return [], {}

    if tab == "operatives":
        cur.execute("""
                    SELECT id, course_name
                    FROM training_courses
                    WHERE is_active = TRUE
                    ORDER BY column_index NULLS LAST, course_name
                    """)
        courses = cur.fetchall()

        cur.execute("""
                    SELECT uid, course_name, computed_status, entry_kind, raw_value
                    FROM v_training_record_statuses
                    WHERE uid = ANY(%s)
                    """, (target_uids,))
    else:
        cur.execute("""
                    SELECT id, course_name
                    FROM subcontractor_courses
                    WHERE is_active = TRUE
                    ORDER BY column_index NULLS LAST, course_name
                    """)
        courses = cur.fetchall()

        cur.execute("""
                    SELECT uid, course_name, computed_status, entry_kind, raw_value
                    FROM v_subcontractor_record_statuses
                    WHERE uid = ANY(%s)
                    """, (target_uids,))

    by_uid = {}
    for mrow in cur.fetchall():
        by_uid.setdefault(mrow["uid"], {})[mrow["course_name"]] = mrow
    return courses, by_uid


def build_return_url(tab: str, form_data) -> str:
    kwargs = {"tab": tab}
    if form_data.get("show_courses") == "1":
        kwargs["show_courses"] = "1"
    filter_uid = (form_data.get("filter_uid") or "").strip()
    q = (form_data.get("q") or "").strip()
    status = (form_data.get("status") or "").strip()
    uids = [u.strip() for u in form_data.getlist("uids") if u.strip()]
    if filter_uid:
        kwargs["uid"] = filter_uid
    if q:
        kwargs["q"] = q
    if status:
        kwargs["status"] = status
    if uids:
        kwargs["uids"] = uids
    return url_for("index", **kwargs)


@app.get("/export-csv")
def export_csv():
    active_tab = normalize_tab(request.args.get("tab"))
    if active_tab in {"dashboard", "leavers"}:
        active_tab = "operatives"
    search_query = (request.args.get("q") or "").strip()
    selected_uid = (request.args.get("uid") or "").strip()
    selected_uids = [u.strip() for u in request.args.getlist("uids") if u.strip()]
    selected_status = (request.args.get("status") or "").strip()

    with get_conn() as conn:
        with conn.cursor() as cur:
            all_people, _ = fetch_people_and_counts(cur, active_tab)
            matched = filter_people(
                all_people,
                active_tab,
                search_query=search_query,
                selected_uid=selected_uid,
                selected_uids=selected_uids,
                selected_status=selected_status,
            )
            rows_to_export = matched if matched is not None else all_people
            target_uids = [p["uid"] for p in rows_to_export]
            matrix_courses, matrix_by_uid = fetch_matrix_data(cur, active_tab, target_uids)

    output = io.StringIO()
    writer = csv.writer(output)

    if active_tab == "operatives":
        base_headers = [
            "UID", "Status", "First Name", "Surname", "Job Role",
            "Overall Status", "Compliance %", "Expired", "Expiring Soon",
            "No Record", "Completed", "Next Expiry",
        ]
    else:
        base_headers = [
            "UID", "Status", "Company", "Name",
            "Overall Status", "Compliance %", "Expired", "Expiring Soon",
            "No Record", "Completed", "Next Expiry",
        ]

    course_headers = [c["course_name"] for c in matrix_courses]
    writer.writerow(base_headers + course_headers)

    for p in rows_to_export:
        if active_tab == "operatives":
            base_row = [
                p.get("uid") or "",
                p.get("status") or "",
                p.get("first_name") or "",
                p.get("surname") or "",
                p.get("job_role") or "",
                ]
        else:
            base_row = [
                p.get("uid") or "",
                p.get("status") or "",
                p.get("company_name") or "",
                p.get("full_name") or "",
                ]

        summary_row = [
            p.get("overall_status") or "",
            p.get("compliance_pct") if p.get("compliance_pct") is not None else "",
            p.get("expired_count") if p.get("expired_count") is not None else "",
            p.get("expiring_soon_count") if p.get("expiring_soon_count") is not None else "",
            p.get("no_record_count") if p.get("no_record_count") is not None else "",
            p.get("completed_count") if p.get("completed_count") is not None else "",
            str(p["next_expiry"]) if p.get("next_expiry") else "",
            ]

        person_courses = matrix_by_uid.get(p["uid"], {})
        course_cells = []
        for cobj in matrix_courses:
            cell = person_courses.get(cobj["course_name"])
            if not cell:
                course_cells.append("NO RECORD")
            else:
                raw = cell.get("raw_value")
                status = cell.get("computed_status") or "NO RECORD"
                if raw and raw != "-":
                    course_cells.append(f"{raw} ({status})")
                else:
                    course_cells.append(status)

        writer.writerow(base_row + summary_row + course_cells)

    filename = f"{active_tab}_training_matrix_{date.today().isoformat()}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/update-record")
def update_record():
    tab = normalize_tab(request.form.get("tab"))
    uid = (request.form.get("uid") or "").strip()
    course_id_raw = (request.form.get("course_id") or "").strip()
    raw_val = (request.form.get("raw_value") or "").strip()

    if not uid or not course_id_raw:
        return redirect(url_for("index", tab=tab, msg="Missing person or course selection.", err="1"))

    if not raw_val or raw_val == "-":
        target = build_return_url(tab, request.form)
        sep = "&" if "?" in target else "?"
        return redirect(f"{target}{sep}msg=Enter+a+date%2C+REQUIRED%2C+COMPLETED%2C+or+note%E2%80%94or+click+Clear&err=1")

    course_id = int(course_id_raw)
    entry_kind, expiry_date, clean_raw = classify_input_value(raw_val)

    table_name = "operative_training_records" if tab == "operatives" else "subcontractor_training_records"

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"""
                INSERT INTO {table_name} (
                    uid, course_id, entry_kind, expiry_date, raw_value, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT (uid, course_id) DO UPDATE SET
                    entry_kind = EXCLUDED.entry_kind,
                    expiry_date = EXCLUDED.expiry_date,
                    raw_value = EXCLUDED.raw_value,
                    updated_at = NOW()
            """, (uid, course_id, entry_kind, expiry_date, clean_raw))

    target = build_return_url(tab, request.form)
    sep = "&" if "?" in target else "?"
    return redirect(f"{target}{sep}msg=Saved+'{clean_raw}'+({entry_kind}).")


@app.post("/delete-record")
def delete_record():
    tab = normalize_tab(request.form.get("tab"))
    uid = (request.form.get("uid") or "").strip()
    course_id_raw = (request.form.get("course_id") or "").strip()

    table_name = "operative_training_records" if tab == "operatives" else "subcontractor_training_records"

    if uid and course_id_raw:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(f"""
                    DELETE FROM {table_name}
                    WHERE uid = %s AND course_id = %s
                """, (uid, int(course_id_raw)))

    target = build_return_url(tab, request.form)
    sep = "&" if "?" in target else "?"
    return redirect(f"{target}{sep}msg=Course+record+cleared.")


@app.route("/")
def index():
    active_tab = normalize_tab(request.args.get("tab"))
    try:
        amber_days = int((request.args.get("amber_days") or "90").strip())
        if amber_days < 1 or amber_days > 365:
            amber_days = 90
    except ValueError:
        amber_days = 90

    search_query = (request.args.get("q") or "").strip()
    selected_uid = (request.args.get("uid") or "").strip()
    selected_uids = [u.strip() for u in request.args.getlist("uids") if u.strip()]
    selected_status = (request.args.get("status") or "").strip()
    show_courses = request.args.get("show_courses") == "1"
    message = (request.args.get("msg") or "").strip()
    is_error = request.args.get("err") == "1"

    dash = None
    leavers = []
    all_people = []
    status_counts = []
    matched_people = None
    single_person_records = None
    single_person_label = ""
    available_courses = []
    matrix_courses = []
    matrix_by_uid = {}

    with get_conn() as conn:
        with conn.cursor() as cur:
            if active_tab == "dashboard":
                dash = build_training_dashboard_data(cur, amber_days=amber_days)
            elif active_tab == "leavers":
                leavers = fetch_leavers(cur, search_query=search_query)
            else:
                all_people, status_counts = fetch_people_and_counts(cur, active_tab)

                matched_people = filter_people(
                    all_people,
                    active_tab,
                    search_query=search_query,
                    selected_uid=selected_uid,
                    selected_uids=selected_uids,
                    selected_status=selected_status,
                )

                if selected_uid:
                    if matched_people:
                        single_person_label = matched_people[0]["display_label"]

                    if active_tab == "operatives":
                        cur.execute("""
                                    SELECT course_id, course_name, renewal_cycle_text, computed_status,
                                           entry_kind, expiry_date, raw_value
                                    FROM v_training_record_statuses
                                    WHERE uid = %s
                                    ORDER BY course_name
                                    """, (selected_uid,))
                        single_person_records = cur.fetchall()

                        cur.execute("""
                                    SELECT tc.id, tc.course_name, tc.renewal_cycle_text
                                    FROM training_courses tc
                                    WHERE tc.is_active = TRUE
                                      AND NOT EXISTS (
                                        SELECT 1
                                        FROM operative_training_records otr
                                        WHERE otr.uid = %s AND otr.course_id = tc.id
                                    )
                                    ORDER BY tc.course_name
                                    """, (selected_uid,))
                        available_courses = cur.fetchall()
                    else:
                        cur.execute("""
                                    SELECT course_id, course_name, renewal_cycle_text, computed_status,
                                           entry_kind, expiry_date, raw_value
                                    FROM v_subcontractor_record_statuses
                                    WHERE uid = %s
                                    ORDER BY course_name
                                    """, (selected_uid,))
                        single_person_records = cur.fetchall()

                        cur.execute("""
                                    SELECT sc.id, sc.course_name, sc.renewal_cycle_text
                                    FROM subcontractor_courses sc
                                    WHERE sc.is_active = TRUE
                                      AND NOT EXISTS (
                                        SELECT 1
                                        FROM subcontractor_training_records str
                                        WHERE str.uid = %s AND str.course_id = sc.id
                                    )
                                    ORDER BY sc.course_name
                                    """, (selected_uid,))
                        available_courses = cur.fetchall()

                if show_courses and matched_people:
                    target_uids = [p["uid"] for p in matched_people]
                    matrix_courses, matrix_by_uid = fetch_matrix_data(cur, active_tab, target_uids)

    base_filter_args = {"tab": active_tab}
    if search_query:
        base_filter_args["q"] = search_query
    if selected_uid:
        base_filter_args["uid"] = selected_uid
    if selected_uids:
        base_filter_args["uids"] = selected_uids
    if selected_status:
        base_filter_args["status"] = selected_status

    toggle_args = dict(base_filter_args)
    if not show_courses:
        toggle_args["show_courses"] = "1"
    toggle_courses_url = url_for("index", **toggle_args)
    export_csv_url = url_for("export_csv", **base_filter_args)

    return render_template_string(
        HTML_TEMPLATE,
        active_tab=active_tab,
        amber_days=amber_days,
        today_str=date.today().strftime("%d %B %Y"),
        dash=dash,
        leavers=leavers,
        search_query=search_query,
        all_people=all_people,
        status_counts=status_counts,
        selected_uid=selected_uid,
        selected_uids=selected_uids,
        selected_status=selected_status,
        matched_people=matched_people,
        single_person_records=single_person_records,
        single_person_label=single_person_label,
        available_courses=available_courses,
        show_courses=show_courses,
        toggle_courses_url=toggle_courses_url,
        export_csv_url=export_csv_url,
        matrix_courses=matrix_courses,
        matrix_by_uid=matrix_by_uid,
        message=message,
        is_error=is_error,
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)