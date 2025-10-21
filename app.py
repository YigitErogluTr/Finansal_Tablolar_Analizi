# app.py
# Finans Dashboard (Anonim / Demo)
# - Gerçek DB veya sunucu bağlantısı YOK
# - Demo veriler RAM'de üretiliyor (son 5 yıl)
# - Kullanıcı doğrulama: auth.py (env ile ayarlanabilir)

import uuid
import datetime as dt
import numpy as np
import pandas as pd
import dash
from dash import Dash, html, dcc, Input, Output, State
import dash_bootstrap_components as dbc
from dash.dash_table import DataTable
import plotly.express as px
from dash.exceptions import PreventUpdate

from auth import check_credentials

# -------------------------------------------------
# App
# -------------------------------------------------
external_stylesheets = [
    dbc.themes.FLATLY,
    "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css",
]
app = Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=external_stylesheets,
    title="Finans Dashboard (Demo)",
    update_title=None,
)
server = app.server
APP_SESSION_TOKEN = str(uuid.uuid4())

# -------------------------------------------------
# Demo Veri Üreticiler
# -------------------------------------------------
def _seed(year: int):
    # Aynı yıl için deterministik üretim
    np.random.seed(year % 2_147_483_647)

def demo_income_monthly(year: int) -> pd.DataFrame:
    """
    Aylık bazda "Gelir_Toplam", "Gider_Toplam", "Net_Kar_Zarar" üretir.
    Donem = ayın ilk günü.
    """
    _seed(year)
    dates = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="MS")
    revenue = np.random.normal(loc=8_000_000, scale=1_000_000, size=len(dates)).clip(min=2_000_000)
    cogs    = revenue * np.random.uniform(0.60, 0.72, size=len(dates))
    opex    = np.random.normal(loc=1_000_000, scale=250_000, size=len(dates)).clip(min=400_000)
    net     = revenue - cogs - opex
    df = pd.DataFrame({
        "Donem": dates,
        "Gelir_Toplam": revenue.round(2),
        "Gider_Toplam": (cogs+opex).round(2),
        "Net_Kar_Zarar": net.round(2),
    })
    return df

def demo_balance_snapshot(date: dt.date) -> pd.Series:
    """
    Seçilen tarihte basit bilanço kovaları üretir (Donen, Duran, KVYK, UVYK, Ozkaynak).
    Toplamlar tutarlı olacak şekilde kurgulanır.
    """
    _seed(date.year * 100 + date.month)
    donen = np.random.uniform(10_000_000, 18_000_000)
    duran = np.random.uniform(14_000_000, 22_000_000)
    kvyk  = np.random.uniform(6_000_000, 10_000_000)
    uvyk  = np.random.uniform(8_000_000, 14_000_000)
    ozk   = donen + duran - kvyk - uvyk
    # Alt kalemler (yaklaşık)
    stok  = donen * np.random.uniform(0.10, 0.30)
    pesin = donen * np.random.uniform(0.02, 0.06)
    nakit = donen * np.random.uniform(0.08, 0.20)
    return pd.Series({
        "DonenVarliklar": float(donen),
        "DuranVarliklar": float(duran),
        "KVYK": float(kvyk),
        "UVYK": float(uvyk),
        "Ozkaynaklar": float(ozk),
        "Stoklar": float(stok),
        "PesinGiderler": float(pesin),
        "NakitBenzerleri": float(nakit),
    })

def demo_income_aggregates(start_date: dt.date, end_date: dt.date) -> pd.Series:
    """
    Gelir tablosu ana kalemleri için (Net Satış, Maliyet, Faaliyet Giderleri vs.)
    basit, tutarlı ve deterministik toplamlar üretir.
    """
    # Temel toplamlar: aylık datasını kullanıp oranlarla dağıtıyoruz
    yr = start_date.year
    inc = demo_income_monthly(yr)
    mask = (inc["Donem"].dt.date >= start_date) & (inc["Donem"].dt.date <= end_date)
    inc = inc.loc[mask]
    if inc.empty:
        return pd.Series({
            "BrutSatislar": 0.0, "SatisIadeleri": 0.0, "SatisIskontolari": 0.0,
            "SatislarinMaliyeti": 0.0, "ArGe": 0.0, "PazarlamaSatisDagitim": 0.0,
            "GenelYonetim": 0.0, "DigerFaaliyetGelirleri": 0.0, "DigerFaaliyetGiderleri": 0.0,
            "FinansmanGiderleri": 0.0, "OlagandisiGelirler": 0.0, "OlagandisiGiderler": 0.0
        })

    brut_satis = float(inc["Gelir_Toplam"].sum())
    iadeler    = brut_satis * 0.015
    iskontolar = brut_satis * 0.010
    cogs       = (inc["Gider_Toplam"].sum() * 0.78)  # toplam giderin ~%78'i maliyet
    arge       = brut_satis * 0.008
    paz        = brut_satis * 0.018
    gyonetim   = brut_satis * 0.015
    digelir    = brut_satis * 0.004
    digider    = brut_satis * 0.003
    fin_gid    = brut_satis * 0.006
    ola_gel    = brut_satis * 0.001
    ola_gid    = brut_satis * 0.0008

    return pd.Series({
        "BrutSatislar": brut_satis,
        "SatisIadeleri": iadeler,
        "SatisIskontolari": iskontolar,
        "SatislarinMaliyeti": cogs,
        "ArGe": arge,
        "PazarlamaSatisDagitim": paz,
        "GenelYonetim": gyonetim,
        "DigerFaaliyetGelirleri": digelir,
        "DigerFaaliyetGiderleri": digider,
        "FinansmanGiderleri": fin_gid,
        "OlagandisiGelirler": ola_gel,
        "OlagandisiGiderler": ola_gid,
    })

# -------------------------------------------------
# Helpers (format)
# -------------------------------------------------
def tr_currency(val):
    try:
        f = float(val)
        s = f"₺{f:,.2f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return val

def format_df(df, currency_cols):
    if df is None or df.empty:
        return df
    df2 = df.copy()
    for c in currency_cols:
        if c in df2.columns:
            df2[c] = df2[c].apply(tr_currency)
    return df2

def nice_table(columns, data, currency_cols=None, bold_rows=None, col_widths=None):
    bold_rows = bold_rows or []
    col_widths = col_widths or {}
    sc = {
        "textAlign":"left",
        "padding":"8px",
        "fontFamily":"var(--bs-font-sans-serif)",
        "fontSize":"0.92rem",
        "whiteSpace":"normal",
        "height":"auto",
    }
    st = {"overflowX":"auto", "maxHeight":"65vh", "overflowY":"auto"}

    sdc = [
        {"if": {"state":"selected"}, "backgroundColor":"#f1f3f5", "border":"1px solid #dee2e6"},
        {"if": {"row_index": "odd"}, "backgroundColor": "#fafafa"},
    ]
    for br in bold_rows:
        sdc.append({
            "if": {"filter_query": f"{{Kalem}} = '{br}'"},
            "fontWeight": "700", "backgroundColor":"#f8f9fa"
        })

    scc = []
    for col, w in (col_widths or {}).items():
        scc.append({"if": {"column_id": col}, "minWidth": w, "width": w, "maxWidth": w})
    scc += [
        {"if": {"column_id": "Min"},  "textAlign": "center"},
        {"if": {"column_id": "Maks"}, "textAlign": "center"},
    ]

    return DataTable(
        columns=[{"name": c, "id": c} for c in columns],
        data=data,
        fixed_rows={"headers": True},
        style_table=st,
        style_header={"backgroundColor":"#f8f9fa", "fontWeight":"700", "borderBottom":"2px solid #dee2e6"},
        style_cell=sc,
        style_cell_conditional=scc,
        style_data_conditional=sdc,
        page_action="none",
    )

def ratios_readme_table():
    rows = [
        {"Rasyo":"Cari Oran","Min":"1,2","Maks":"2","Açıklama":"Dönen/KVYK; 1,2–2 arası sağlıklı.","Min Altı":"Likidite riski","Maks Üstü":"Atıl kaynak riski"},
        {"Rasyo":"Asit-Test Oranı","Min":"0,8","Maks":"1,5","Açıklama":"(Dönen−Stok−Peşin)/KVYK","Min Altı":"Kısa vadeli ödeme riski","Maks Üstü":"Fazla likidite"},
        {"Rasyo":"Borç/Varlık","Min":"0,4","Maks":"0,8","Açıklama":"(KVYK+UVYK)/Aktif","Min Altı":"Düşük kaldıraç","Maks Üstü":"Yüksek borç riski"},
        {"Rasyo":"Varlık Devir Hızı","Min":"0,6","Maks":"1,5","Açıklama":"Hasılat/Ort. Aktif","Min Altı":"Verimsizlik","Maks Üstü":"Aşırı kapasite riski"},
        {"Rasyo":"Stok Devir Hızı","Min":"3","Maks":"7","Açıklama":"COGS/Ort. Stok","Min Altı":"Stok birikimi","Maks Üstü":"Stok yetersizliği"},
    ]
    cols = ["Rasyo","Min","Maks","Açıklama","Min Altı","Maks Üstü"]
    return nice_table(cols, rows, col_widths={"Min":"90px","Maks":"90px"})

# -------------------------------------------------
# Layouts
# -------------------------------------------------
def top_navbar():
    return dbc.Navbar(
        dbc.Container([
            dbc.NavbarBrand(
                children=[html.I(className="bi bi-speedometer2 me-2"), "Finans Dashboard (Demo)"],
                className="fw-bold"
            ),
            dbc.Nav([dbc.NavItem(dbc.NavLink(html.I(className="bi bi-box-arrow-right me-1"),
                                             id="logout-btn", n_clicks=0))], className="ms-auto")
        ]),
        color="primary", dark=True, className="shadow-sm"
    )

login_layout = dbc.Container(
    [
        dbc.Row(
            dbc.Col(
                dbc.Card(
                    dbc.CardBody([
                        html.H3("Giriş Yap", className="text-center mb-4"),
                        dbc.Input(id="username", placeholder="Kullanıcı Adı", type="text", className="mb-2"),
                        dbc.Input(id="password", placeholder="Şifre", type="password", className="mb-3"),
                        dbc.Button([html.I(className="bi bi-box-arrow-in-right me-2"), "Giriş"],
                                   id="login-btn", color="primary", className="w-100 mb-2"),
                        dbc.Alert(id="login-alert", color="danger", is_open=False, className="mt-2"),
                    ]),
                    className="shadow-sm"
                ),
                md=4,
            ),
            className="justify-content-center vh-100 align-items-center"
        )
    ],
    fluid=True,
)

def sticky_toolbar():
    return html.Div(
        dbc.Container([
            dbc.Row([
                dbc.Col(
                    dcc.Dropdown(
                        id="year-selector",
                        options=[{"label": str(y), "value": y} for y in range(dt.date.today().year, dt.date.today().year-5, -1)],
                        value=dt.date.today().year,
                        clearable=False,
                    ),
                    md=2, xs=12, className="mb-2"
                ),
                dbc.Col(
                    dcc.DatePickerRange(
                        id="date-range", minimum_nights=0,
                        display_format="DD.MM.YYYY", updatemode="bothdates",
                    ),
                    md=5, xs=12, className="mb-2"
                ),
                dbc.Col(
                    html.Div([
                        dbc.Button([html.I(className="bi bi-file-earmark-excel me-2"), "Gelir Excel"],
                                   id="download-income-btn", color="secondary", className="me-2"),
                        dbc.Button([html.I(className="bi bi-file-earmark-excel me-2"), "Bilanço Excel"],
                                   id="download-balance-btn", color="secondary", className="me-3"),
                        dbc.Button([html.I(className="bi bi-filetype-xlsx me-2"), "Rapor Excel (Tümü)"],
                                   id="download-report-btn", color="success"),
                        dcc.Download(id="download-income"),
                        dcc.Download(id="download-balance"),
                        dcc.Download(id="download-report"),
                    ], className="text-end"),
                    md=5, xs=12, className="mb-2"
                ),
            ], className="g-2 align-items-center"),
        ]),
        style={"position":"sticky", "top":"0", "zIndex":1020, "background":"#ffffff",
               "borderBottom":"1px solid #e9ecef", "boxShadow":"0 2px 8px rgba(0,0,0,.04)", "padding":"10px 0"}
    )

def tables_tab():
    return html.Div([
        html.H5("Ham Tablolar", className="mt-2 mb-3"),
        dbc.Alert([html.I(className="bi bi-info-circle me-2"),
                   "Filtreleri üst bardan değiştirerek verileri kısıtlayabilirsiniz."],
                  color="light", className="border-0"),
        html.H6("📘 Gelir Tablosu (Ham)"),
        dbc.Spinner(html.Div(id="income-table"), color="primary", fullscreen=False),
        html.Hr(className="my-4"),
        html.H6("📗 Bilanço (Ham)"),
        dbc.Spinner(html.Div(id="balance-table"), color="primary", fullscreen=False),
    ])

def kpi_card(title, value, color="primary", icon="graph-up"):
    return dbc.Card(
        dbc.CardBody([
            html.Div([
                html.I(className=f"bi bi-{icon} me-2"),
                html.Span(title, className="text-muted"),
            ], className="d-flex align-items-center small"),
            html.H3(value, className="mt-2 mb-0"),
        ]),
        className="shadow-sm border-0 bg-white h-100",
        style={"borderTop": f"4px solid var(--bs-{color})"}
    )

def report_tab():
    ratios_help = ("Cari Oran = Dönen / KVYK | Asit-Test = (Dönen−Stok−Peşin) / KVYK | "
                   "Borç/Varlık = (KVYK+UVYK)/Aktif | Varlık Devir = Hasılat / Ortalama Aktif")
    return html.Div([
        dbc.Row([
            dbc.Col(kpi_card("Brüt Kâr", html.Span(id="kpi-brut"), color="success", icon="cash-coin"), md=3),
            dbc.Col(kpi_card("Faaliyet Kârı", html.Span(id="kpi-faliyet"), color="info", icon="building"), md=3),
            dbc.Col(kpi_card("Vergi Öncesi Kâr", html.Span(id="kpi-vergi-oncesi"), color="warning", icon="bank2"), md=3),
            dbc.Col(kpi_card("Net Kâr/Zarar", html.Span(id="kpi-net-son"), color="danger", icon="diagram-3"), md=3),
        ], className="g-3 mb-4"),
        dbc.Accordion([
            dbc.AccordionItem(
                title="Gelir Tablosu ",
                children=dbc.Spinner(html.Div(id="income-formatted"), color="primary"),
            ),
            dbc.AccordionItem(
                title="Bilanço ",
                children=html.Div([
                    dbc.Row([
                        dbc.Col(dbc.Spinner(html.Div(id="balance-formatted-aktif"), color="primary"), md=6),
                        dbc.Col(dbc.Spinner(html.Div(id="balance-formatted-pasif"), color="primary"), md=6),
                    ], className="g-3"),
                    dbc.Row([
                        dbc.Col(kpi_card("Aktif Toplam", html.Span(id="kpi-aktif"), color="primary", icon="pie-chart"), md=4),
                        dbc.Col(kpi_card("Pasif Toplam", html.Span(id="kpi-pasif"), color="primary", icon="pie-chart-fill"), md=4),
                        dbc.Col(kpi_card("Denge (Aktif−Pasif)", html.Span(id="kpi-denge"), color="warning", icon="exclamation-triangle"), md=4),
                    ], className="g-3 my-2"),
                ])
            ),
            dbc.AccordionItem(
                title="Özkaynaklar Değişim — Özet",
                children=dbc.Spinner(html.Div(id="equity-change-table"), color="primary"),
            ),
            dbc.AccordionItem(
                title="Nakit Akış — Özet ",
                children=html.Div([
                    dbc.Spinner(html.Div(id="cashflow-table"), color="primary"),
                    dbc.Row([
                        dbc.Col(kpi_card("Dönem Başı Nakit", html.Span(id="kpi-cash-begin"), color="secondary", icon="arrow-up-right-circle"), md=3),
                        dbc.Col(kpi_card("Dönem Sonu Nakit", html.Span(id="kpi-cash-end"), color="secondary", icon="arrow-down-left-circle"), md=3),
                        dbc.Col(kpi_card("Nakit Net Değişim", html.Span(id="kpi-cash-delta"), color="secondary", icon="arrows-expand"), md=3),
                        dbc.Col(kpi_card("Uygunluk (Hesap−Gerçek)", html.Span(id="kpi-cash-recon"), color="warning", icon="bug"), md=3),
                    ], className="g-3 mt-2"),
                ])
            ),
            dbc.AccordionItem(
                title="Temel Rasyolar",
                children=html.Div([
                    dbc.Tooltip(ratios_help, target="ratios-title", placement="right", autohide=False),
                    html.H6(id="ratios-title", children="Rasyo Tablosu"),
                    dbc.Spinner(html.Div(id="ratios-table"), color="primary"),
                    dbc.Row([
                        dbc.Col(kpi_card("Cari Oran", html.Span(id="kpi-cari"), color="success", icon="droplet"), md=3),
                        dbc.Col(kpi_card("Asit-Test", html.Span(id="kpi-asit"), color="success", icon="droplet-half"), md=3),
                        dbc.Col(kpi_card("Borç/Varlık", html.Span(id="kpi-debt-asset"), color="danger", icon="percent"), md=3),
                        dbc.Col(kpi_card("Varlık Devir Hızı", html.Span(id="kpi-asset-turn"), color="info", icon="repeat"), md=3),
                    ], className="g-3 mt-2"),
                ])
            ),
            dbc.AccordionItem(
                title="Rasyo Açıklamaları ",
                children=html.Div([
                    html.P("Aşağıdaki tablo, rasyolar için referans aralıkları ve özet risk yorumlarını içerir.",
                           className="text-muted small"),
                    ratios_readme_table(),
                ]),
            ),
            dbc.AccordionItem(
                title="Yıllık Karşılaştırma — Son 5 Yıl",
                children=dbc.Spinner(html.Div(id="compare-5y"), color="primary"),
            ),
        ], start_collapsed=True, always_open=False, className="mb-4"),
    ])

def charts_tab():
    return html.Div([
        html.H5("Grafikler — Son 5 Yıl Karşılaştırması", className="mt-2 mb-3"),
        dbc.Alert([html.I(className="bi bi-bar-chart-line me-2"),
                   "Tüm grafikler seçim yapılan yıla göre son 5 yılı karşılaştırır (Y, Y-1, ... Y-4)."],
                  color="light", className="border-0"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H6("Net Kâr — Son 5 Yıl (Çizgi)"),
                dcc.Graph(id="fig-line-profit", config={"displayModeBar": False})
            ]), className="shadow-sm"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H6("Brüt / Faaliyet / Net Kâr — Son 5 Yıl (Sütun)"),
                dcc.Graph(id="fig-bar-gelir-gider", config={"displayModeBar": False})
            ]), className="shadow-sm"), md=6),
        ], className="g-3"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H6("Seçilen Yıl — Bilanço Kırılımı (Pasta)"),
                dcc.Graph(id="fig-pie-balance", config={"displayModeBar": False})
            ]), className="shadow-sm"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H6("Net Satışlar ve Net Kâr — Son 5 Yıl (Sütun)"),
                dcc.Graph(id="fig-bar-5y", config={"displayModeBar": False})
            ]), className="shadow-sm"), md=6),
        ], className="g-3 mt-1"),
    ])

# -------- MAIN LAYOUT --------
main_layout = html.Div([
    top_navbar(),
    sticky_toolbar(),
    dbc.Container([
        dcc.Tabs(
            id="view-tabs", value="report",
            children=[
                dcc.Tab(label="Rapor Görünümü", value="report"),
                dcc.Tab(label="Tablolar", value="tables"),
                dcc.Tab(label="Grafikler", value="charts"),
            ],
            className="mb-3"
        ),
        html.Div(id="section-report", children=report_tab(), style={"display": "block"}),
        html.Div(id="section-tables", children=tables_tab(), style={"display": "none"}),
        html.Div(id="section-charts", children=charts_tab(), style={"display": "none"}),
        dcc.Store(id="income-store", storage_type="session"),
        dcc.Store(id="balance-store", storage_type="session"),
        dcc.Store(id="report-income-formatted", storage_type="session"),
        dcc.Store(id="report-balance-aktif", storage_type="session"),
        dcc.Store(id="report-balance-pasif", storage_type="session"),
        dcc.Store(id="report-equity", storage_type="session"),
        dcc.Store(id="report-cashflow", storage_type="session"),
        dcc.Store(id="report-ratios", storage_type="session"),
        dcc.Store(id="report-compare", storage_type="session"),
    ], fluid=True, className="mt-3 mb-5"),
])

# -------------------------------------------------
# Root layout
# -------------------------------------------------
app.layout = html.Div([
    dcc.Location(id="url"),
    dcc.Store(id="session-store", storage_type="session"),
    html.Div(id="page-content", children=login_layout),
])

# -------------------------------------------------
# Navigation with session check
# -------------------------------------------------
@app.callback(
    Output("page-content", "children"),
    Input("url", "pathname"),
    Input("session-store", "data"),
)
def render_page(_path, session_data):
    if session_data and session_data.get("authenticated") and session_data.get("token") == APP_SESSION_TOKEN:
        return main_layout
    return login_layout

# -------------------------------------------------
# Login / Logout
# -------------------------------------------------
@app.callback(
    Output("session-store", "data"),
    Output("login-alert", "children"),
    Output("login-alert", "is_open"),
    Input("login-btn", "n_clicks"),
    Input("username", "value"),
    Input("password", "value"),
    prevent_initial_call=True,
)
def login(n_clicks, u, p):
    if dash.ctx.triggered_id != "login-btn":
        raise PreventUpdate
    if not u or not p:
        return dash.no_update, "🔒 Lütfen kullanıcı adı ve şifre girin.", True
    if check_credentials(u, p):
        return {"authenticated": True, "user": u, "token": APP_SESSION_TOKEN}, "", False
    return dash.no_update, "❌ Hatalı kullanıcı adı/şifre!", True

@app.callback(
    Output("session-store", "clear_data"),
    Input("logout-btn", "n_clicks"),
    prevent_initial_call=True
)
def logout(n):
    if n:
        return True
    return dash.no_update

# -------------------------------------------------
# Tabs visibility toggle
# -------------------------------------------------
@app.callback(
    Output("section-report", "style"),
    Output("section-tables", "style"),
    Output("section-charts", "style"),
    Input("view-tabs", "value"),
)
def toggle_sections(v):
    show = {"display": "block"}
    hide = {"display": "none"}
    if v == "report":
        return show, hide, hide
    elif v == "tables":
        return hide, show, hide
    else:
        return hide, hide, show

# -------------------------------------------------
# Date bounds by year
# -------------------------------------------------
@app.callback(
    Output("date-range", "min_date_allowed"),
    Output("date-range", "max_date_allowed"),
    Output("date-range", "start_date"),
    Output("date-range", "end_date"),
    Input("year-selector", "value"),
)
def set_bounds(year):
    start = dt.date(int(year), 1, 1)
    end = dt.date(int(year), 12, 31)
    today = dt.date.today()
    default_end = min(end, today) if today.year == int(year) else end
    return start, end, start, default_end

# -------------------------------------------------
# Raw tables & stores (DEMO)
# -------------------------------------------------
@app.callback(
    Output("income-table", "children"),
    Output("balance-table", "children"),
    Output("income-store", "data"),
    Output("balance-store", "data"),
    Input("year-selector", "value"),
    Input("date-range", "start_date"),
    Input("date-range", "end_date"),
)
def update_raw(year, sdate, edate):
    year = int(year)
    income_df = demo_income_monthly(year).copy()

    d0 = pd.to_datetime(sdate).date() if sdate else None
    d1 = pd.to_datetime(edate).date() if edate else None
    if d0 and d1:
        mask = (pd.to_datetime(income_df["Donem"]).dt.date >= d0) & \
               (pd.to_datetime(income_df["Donem"]).dt.date <= d1)
        income_df = income_df.loc[mask].copy()
    income_df["Donem"] = pd.to_datetime(income_df["Donem"]).dt.to_period("M").astype(str)

    bal_row = demo_balance_snapshot(pd.to_datetime(edate).date() if edate else dt.date(year,12,31))
    balance_df = pd.DataFrame([{
        "Toplam_Borc": float(bal_row["KVYK"] + bal_row["UVYK"]),
        "Toplam_Alacak": float(bal_row["DonenVarliklar"] + bal_row["DuranVarliklar"]),
        "Net_Bakiye": float(bal_row["DonenVarliklar"] + bal_row["DuranVarliklar"] - bal_row["KVYK"] - bal_row["UVYK"]),
    }])

    inc_disp = format_df(income_df, ["Gelir_Toplam","Gider_Toplam","Net_Kar_Zarar"])
    bal_disp = format_df(balance_df, ["Toplam_Borc","Toplam_Alacak","Net_Bakiye"])

    income_dt = nice_table(inc_disp.columns, inc_disp.to_dict("records"))
    balance_dt = nice_table(bal_disp.columns, bal_disp.to_dict("records"))

    return (income_dt, balance_dt,
            {"columns": list(income_df.columns), "records": income_df.to_dict("records")},
            {"columns": list(balance_df.columns), "records": balance_df.to_dict("records")})

# -------------------------------------------------
# Formatted reports + Ratios + 5Y Compare (DEMO)
# -------------------------------------------------
@app.callback(
    Output("income-formatted", "children"),
    Output("kpi-brut", "children"),
    Output("kpi-faliyet", "children"),
    Output("kpi-vergi-oncesi", "children"),
    Output("kpi-net-son", "children"),
    Output("balance-formatted-aktif", "children"),
    Output("balance-formatted-pasif", "children"),
    Output("kpi-aktif", "children"),
    Output("kpi-pasif", "children"),
    Output("kpi-denge", "children"),
    Output("equity-change-table", "children"),
    Output("cashflow-table", "children"),
    Output("kpi-cash-begin", "children"),
    Output("kpi-cash-end", "children"),
    Output("kpi-cash-delta", "children"),
    Output("kpi-cash-recon", "children"),
    Output("ratios-table", "children"),
    Output("kpi-cari", "children"),
    Output("kpi-asit", "children"),
    Output("kpi-debt-asset", "children"),
    Output("kpi-asset-turn", "children"),
    Output("compare-5y", "children"),
    Output("report-income-formatted", "data"),
    Output("report-balance-aktif", "data"),
    Output("report-balance-pasif", "data"),
    Output("report-equity", "data"),
    Output("report-cashflow", "data"),
    Output("report-ratios", "data"),
    Output("report-compare", "data"),
    Input("year-selector", "value"),
    Input("date-range", "start_date"),
    Input("date-range", "end_date"),
)
def build_formatted(year, sdate, edate):
    year = int(year)
    s = pd.to_datetime(sdate).date()
    e = pd.to_datetime(edate).date()

    inc_row = demo_income_aggregates(s, e)

    net_satis = inc_row.BrutSatislar - inc_row.SatisIadeleri - inc_row.SatisIskontolari
    brut_kar  = net_satis - inc_row.SatislarinMaliyeti
    faaliyet_giderleri = inc_row.ArGe + inc_row.PazarlamaSatisDagitim + inc_row.GenelYonetim
    faaliyet_kari = brut_kar - faaliyet_giderleri + inc_row.DigerFaaliyetGelirleri - inc_row.DigerFaaliyetGiderleri
    vergi_oncesi = faaliyet_kari - inc_row.FinansmanGiderleri + inc_row.OlagandisiGelirler - inc_row.OlagandisiGiderler
    net_kar = vergi_oncesi

    income_lines = [
        ("A- BRÜT SATIŞLAR", inc_row.BrutSatislar),
        ("   Satıştan İadeler (-)", inc_row.SatisIadeleri),
        ("   Satış İskontoları (-)", inc_row.SatisIskontolari),
        ("NET SATIŞLAR", net_satis),
        ("D- SATIŞLARIN MALİYETİ (-)", inc_row.SatislarinMaliyeti),
        ("BRÜT KÂR/ZARAR", brut_kar),
        ("E- FAALİYET GİDERLERİ (-)", faaliyet_giderleri),
        ("   Araştırma ve Geliştirme Giderleri", inc_row.ArGe),
        ("   Pazarlama Satış ve Dağıtım Giderleri", inc_row.PazarlamaSatisDagitim),
        ("   Genel Yönetim Giderleri", inc_row.GenelYonetim),
        ("F- DİĞER FAALİYET GELİR/GİDER NET", inc_row.DigerFaaliyetGelirleri - inc_row.DigerFaaliyetGiderleri),
        ("FAALİYET KÂRI/ZARARI", faaliyet_kari),
        ("Finansman Giderleri (-)", inc_row.FinansmanGiderleri),
        ("VERGİ ÖNCESİ KÂR/ZARAR", vergi_oncesi),
        ("OLAĞANDIŞI GELİR/GİDER NET", inc_row.OlagandisiGelirler - inc_row.OlagandisiGiderler),
        ("DÖNEM NET KÂRI/ZARARI", net_kar),
    ]
    inc_df = pd.DataFrame(income_lines, columns=["Kalem", "Tutar"])
    inc_disp = format_df(inc_df, ["Tutar"])
    income_tbl = nice_table(["Kalem","Tutar"], inc_disp.to_dict("records"), bold_rows=[
        "A- BRÜT SATIŞLAR","NET SATIŞLAR","BRÜT KÂR/ZARAR","E- FAALİYET GİDERLERİ (-)",
        "FAALİYET KÂRI/ZARARI","VERGİ ÖNCESİ KÂR/ZARAR","DÖNEM NET KÂRI/ZARARI"
    ])

    kpi_brut = tr_currency(brut_kar)
    kpi_fal  = tr_currency(faaliyet_kari)
    kpi_vo   = tr_currency(vergi_oncesi)
    kpi_net  = tr_currency(net_kar)

    end_row  = demo_balance_snapshot(e)
    open_row = demo_balance_snapshot(s - dt.timedelta(days=1))

    aktif_df = pd.DataFrame([
        ("Dönen Varlıklar", end_row.DonenVarliklar),
        ("Duran Varlıklar", end_row.DuranVarliklar),
        ("AKTİF (Varlıklar) Toplamı", end_row.DonenVarliklar + end_row.DuranVarliklar)
    ], columns=["Aktif", "Tutar"])
    pasif_df = pd.DataFrame([
        ("K.V.Yabancı Kaynaklar", end_row.KVYK),
        ("U.V.Yabancı Kaynaklar", end_row.UVYK),
        ("Özkaynaklar", end_row.Ozkaynaklar),
        ("PASİF (Kaynaklar) Toplamı", end_row.KVYK + end_row.UVYK + end_row.Ozkaynaklar)
    ], columns=["Pasif", "Tutar"])

    aktif_disp = format_df(aktif_df, ["Tutar"])
    pasif_disp = format_df(pasif_df, ["Tutar"])
    aktif_tbl = nice_table(["Aktif","Tutar"], aktif_disp.to_dict("records"), bold_rows=["AKTİF (Varlıklar) Toplamı"])
    pasif_tbl = nice_table(["Pasif","Tutar"], pasif_disp.to_dict("records"), bold_rows=["PASİF (Kaynaklar) Toplamı"])

    aktif_top = float(end_row.DonenVarliklar + end_row.DuranVarliklar)
    pasif_top = float(end_row.KVYK + end_row.UVYK + end_row.Ozkaynaklar)

    ozk_open = float(open_row.Ozkaynaklar)
    ozk_end  = float(end_row.Ozkaynaklar)
    net_donem_kari = float(net_kar)
    diger_degisim = ozk_end - ozk_open - net_donem_kari

    eq_df = pd.DataFrame([
        ("Dönem Başı Özkaynak", ozk_open),
        ("+ Dönem Net Kâr/Zarar", net_donem_kari),
        ("± Diğer Değişiklikler (sermaye art./temettü vb.)", diger_degisim),
        ("= Dönem Sonu Özkaynak", ozk_end),
    ], columns=["Kalem","Tutar"])
    eq_disp = format_df(eq_df, ["Tutar"])
    eq_tbl = nice_table(["Kalem","Tutar"], eq_disp.to_dict("records"), bold_rows=["= Dönem Sonu Özkaynak"])

    wc_open = float(open_row.DonenVarliklar) - float(open_row.KVYK)
    wc_end  = float(end_row.DonenVarliklar) - float(end_row.KVYK)
    delta_wc = wc_end - wc_open

    cfo = net_donem_kari - delta_wc
    delta_duran = float(end_row.DuranVarliklar) - float(open_row.DuranVarliklar)
    cfi = - delta_duran
    delta_uvyk = float(end_row.UVYK) - float(open_row.UVYK)
    cff = delta_uvyk + diger_degisim

    cash_open = float(open_row.NakitBenzerleri)
    cash_end  = float(end_row.NakitBenzerleri)
    cash_delta_realized = cash_end - cash_open
    cash_delta_calc = cfo + cfi + cff
    recon = cash_delta_calc - cash_delta_realized

    cf_df = pd.DataFrame([
        ("İşletme Faaliyetlerinden Nakit Akışı (CFO)", cfo),
        ("Yatırım Faaliyetlerinden Nakit Akışı (CFI)", cfi),
        ("Finansman Faaliyetlerinden Nakit Akışı (CFF)", cff),
        ("= Hesaplanan Nakit Net Değişimi", cash_delta_calc),
    ], columns=["Kalem","Tutar"])
    cf_disp = format_df(cf_df, ["Tutar"])
    cf_tbl = nice_table(["Kalem","Tutar"], cf_disp.to_dict("records"), bold_rows=["= Hesaplanan Nakit Net Değişimi"])

    donen   = float(end_row.DonenVarliklar)
    kvyk    = float(end_row.KVYK) if abs(float(end_row.KVYK)) > 0 else 0.0
    stok    = float(end_row.Stoklar)
    pesin   = float(end_row.PesinGiderler)
    duran   = float(end_row.DuranVarliklar)
    uvyk    = float(end_row.UVYK)

    aktif_toplam_son = donen + duran
    aktif_toplam_ort = ((float(open_row.DonenVarliklar) + float(open_row.DuranVarliklar)) + aktif_toplam_son) / 2.0 if (donen + duran) != 0 else 0.0
    income_df_sel = demo_income_monthly(year)
    mask = (income_df_sel["Donem"].dt.date >= s) & (income_df_sel["Donem"].dt.date <= e)
    net_satis_val = float(income_df_sel.loc[mask, "Gelir_Toplam"].sum() - (income_df_sel.loc[mask, "Gider_Toplam"].sum() * 0.78))  # kabaca

    cari_oran = (donen / kvyk) if kvyk else None
    asit_oran = ((donen - stok - pesin) / kvyk) if kvyk else None
    debt_asset = ((kvyk + uvyk) / (donen + duran)) if (donen + duran) != 0 else None
    asset_turn = (net_satis_val / aktif_toplam_ort) if aktif_toplam_ort != 0 else None
    stok_devir = None  # demo: stok ortalamasını basit tutuyoruz

    brut_marj  = ((float(brut_kar) / net_satis_val) if net_satis_val else None)
    net_marj   = ((float(net_kar) / net_satis_val) if net_satis_val else None)

    ratios_df = pd.DataFrame([
        ("Cari Oran", cari_oran),
        ("Asit-Test Oranı", asit_oran),
        ("Borç/Varlık", (debt_asset*100 if debt_asset is not None else None)),
        ("Varlık Devir Hızı", asset_turn),
        ("Stok Devir Hızı (COGS/Ort. Stok)", stok_devir),
        ("Brüt Kâr Marjı (%)", (brut_marj*100 if brut_marj is not None else None)),
        ("Net Kâr Marjı (%)", (net_marj*100 if net_marj is not None else None)),
    ], columns=["Rasyo","Değer"])

    ratios_disp = ratios_df.copy()
    def fr(v, is_pct=False):
        if v is None:
            return "—"
        return f"{v:.2f}%" if is_pct else f"{v:.2f}"
    ratios_disp.loc[ratios_disp["Rasyo"].isin(["Borç/Varlık","Brüt Kâr Marjı (%)","Net Kâr Marjı (%)"]), "Değer"] = \
        ratios_disp.loc[ratios_disp["Rasyo"].isin(["Borç/Varlık","Brüt Kâr Marjı (%)","Net Kâr Marjı (%)"]), "Değer"].apply(lambda x: fr(x, True))
    ratios_disp.loc[~ratios_disp["Rasyo"].isin(["Borç/Varlık","Brüt Kâr Marjı (%)","Net Kâr Marjı (%)"]), "Değer"] = \
        ratios_disp.loc[~ratios_disp["Rasyo"].isin(["Borç/Varlık","Brüt Kâr Marjı (%)","Net Kâr Marjı (%)"]), "Değer"].apply(fr)

    ratios_tbl = nice_table(["Rasyo","Değer"], ratios_disp.to_dict("records"))

    # 5 Yıl karşılaştırma
    def compute_year_block(y, is_selected_year=False):
        start = dt.date(y,1,1)
        end = pd.to_datetime(edate).date() if is_selected_year else dt.date(y,12,31)
        inc_y = demo_income_aggregates(start, end)
        net_satis_y = inc_y.BrutSatislar - inc_y.SatisIadeleri - inc_y.SatisIskontolari
        brut_kar_y  = net_satis_y - inc_y.SatislarinMaliyeti
        fg_y = inc_y.ArGe + inc_y.PazarlamaSatisDagitim + inc_y.GenelYonetim
        faaliyet_kari_y = brut_kar_y - fg_y + inc_y.DigerFaaliyetGelirleri - inc_y.DigerFaaliyetGiderleri
        net_kar_y = faaliyet_kari_y - inc_y.FinansmanGiderleri + inc_y.OlagandisiGelirler - inc_y.OlagandisiGiderler

        end_y  = demo_balance_snapshot(end)
        open_y = demo_balance_snapshot(start - dt.timedelta(days=1))

        donen_y, duran_y = float(end_y.DonenVarliklar), float(end_y.DuranVarliklar)
        kvyk_y, uvyk_y, ozk_y = float(end_y.KVYK), float(end_y.UVYK), float(end_y.Ozkaynaklar)
        aktif_top_y = donen_y + duran_y
        pasif_top_y = kvyk_y + uvyk_y + ozk_y
        aktif_ort_y = ((float(open_y.DonenVarliklar)+float(open_y.DuranVarliklar)) + aktif_top_y)/2.0 if aktif_top_y!=0 else 0.0

        cari_oran_y = (donen_y/kvyk_y) if kvyk_y else None
        debt_asset_y = ((kvyk_y+uvyk_y)/aktif_top_y) if aktif_top_y else None
        asset_turn_y = (float(net_satis_y)/aktif_ort_y) if aktif_ort_y else None

        return {
            "Yıl": y,
            "Net Satışlar": float(net_satis_y),
            "Brüt Kâr": float(brut_kar_y),
            "Faaliyet Kârı": float(faaliyet_kari_y),
            "Net Kâr": float(net_kar_y),
            "Aktif Toplam": aktif_top_y,
            "Pasif Toplam": pasif_top_y,
            "Özkaynak": ozk_y,
            "Cari Oran": cari_oran_y,
            "Borç/Varlık (%)": (debt_asset_y*100 if debt_asset_y is not None else None),
            "Varlık Devir Hızı": asset_turn_y,
        }

    years = [int(year) - i for i in range(0,5)]
    rows = []
    for y in years:
        is_sel = (y == int(year))
        r = compute_year_block(y, is_selected_year=is_sel)
        if r:
            rows.append(r)

    comp_df = pd.DataFrame(rows).sort_values("Yıl", ascending=False) if rows else pd.DataFrame(columns=[
        "Yıl","Net Satışlar","Brüt Kâr","Faaliyet Kârı","Net Kâr","Aktif Toplam","Pasif Toplam","Özkaynak","Cari Oran","Borç/Varlık (%)","Varlık Devir Hızı"
    ])

    money_cols = ["Net Satışlar","Brüt Kâr","Faaliyet Kârı","Net Kâr","Aktif Toplam","Pasif Toplam","Özkaynak"]
    comp_disp = comp_df.copy()
    for ccol in money_cols:
        if ccol in comp_disp.columns:
            comp_disp[ccol] = comp_disp[ccol].apply(tr_currency)
    if "Cari Oran" in comp_disp.columns:
        comp_disp["Cari Oran"] = comp_df["Cari Oran"].apply(lambda x: "—" if x is None else f"{x:.2f}")
    if "Borç/Varlık (%)" in comp_disp.columns:
        comp_disp["Borç/Varlık (%)"] = comp_df["Borç/Varlık (%)"].apply(lambda x: "—" if x is None else f"{x:.1f}%")
    if "Varlık Devir Hızı" in comp_disp.columns:
        comp_disp["Varlık Devir Hızı"] = comp_df["Varlık Devir Hızı"].apply(lambda x: "—" if x is None else f"{x:.2f}")

    compare_tbl = nice_table(comp_disp.columns, comp_disp.to_dict("records"))

    # Store'lar
    inc_store = {"columns": list(inc_df.columns), "records": inc_df.to_dict("records")}
    akt_store = {"columns": list(aktif_df.columns), "records": aktif_df.to_dict("records")}
    pas_store = {"columns": list(pasif_df.columns), "records": pasif_df.to_dict("records")}
    eq_store  = {"columns": list(eq_df.columns),   "records": eq_df.to_dict("records")}
    cf_store  = {"columns": list(cf_df.columns),   "records": cf_df.to_dict("records")}
    rat_store = {"columns": list(ratios_df.columns),"records": ratios_df.to_dict("records")}
    cmp_store = {"columns": list(comp_df.columns), "records": comp_df.to_dict("records")}

    return (
        income_tbl, kpi_brut, kpi_fal, kpi_vo, kpi_net,
        aktif_tbl, pasif_tbl, tr_currency(aktif_top), tr_currency(pasif_top), tr_currency(aktif_top - pasif_top),
        eq_tbl,
        cf_tbl, tr_currency(cash_open), tr_currency(cash_end), tr_currency(cash_delta_realized), tr_currency(recon),
        ratios_tbl,
        (f"{cari_oran:.2f}" if cari_oran is not None else "—"),
        (f"{asit_oran:.2f}" if asit_oran is not None else "—"),
        (f"{(debt_asset*100):.1f}%" if debt_asset is not None else "—"),
        (f"{asset_turn:.2f}" if asset_turn is not None else "—"),
        compare_tbl,
        inc_store, akt_store, pas_store, eq_store, cf_store, rat_store, cmp_store
    )

# -------------------------------------------------
# Charts (Son 5 Yıl — DEMO)
# -------------------------------------------------
@app.callback(
    Output("fig-line-profit", "figure"),
    Output("fig-bar-gelir-gider", "figure"),
    Output("fig-pie-balance", "figure"),
    Output("fig-bar-5y", "figure"),
    Input("view-tabs", "value"),
    Input("year-selector", "value"),
    Input("date-range", "end_date"),
)
def draw_charts(tab, year, edate):
    if tab != "charts":
        return dash.no_update, dash.no_update, dash.no_update, dash.no_update

    year = int(year)
    e_sel = pd.to_datetime(edate).date() if edate else dt.date(int(year), 12, 31)
    rows = []
    for i in range(0, 5):
        y = int(year) - i
        inc = demo_income_aggregates(dt.date(y,1,1), e_sel if y==year else dt.date(y,12,31))
        net_satis_y = inc.BrutSatislar - inc.SatisIadeleri - inc.SatisIskontolari
        brut_kar_y  = net_satis_y - inc.SatislarinMaliyeti
        fg_y        = inc.ArGe + inc.PazarlamaSatisDagitim + inc.GenelYonetim
        faaliyet_kari_y = brut_kar_y - fg_y + inc.DigerFaaliyetGelirleri - inc.DigerFaaliyetGiderleri
        net_kar_y       = faaliyet_kari_y - inc.FinansmanGiderleri + inc.OlagandisiGelirler - inc.OlagandisiGiderler
        rows.append({"Yıl": y, "Net Satışlar": float(net_satis_y), "Brüt Kâr": float(brut_kar_y),
                     "Faaliyet Kârı": float(faaliyet_kari_y), "Net Kâr": float(net_kar_y)})
    five_df = pd.DataFrame(rows).sort_values("Yıl") if rows else pd.DataFrame(
        columns=["Yıl","Net Satışlar","Brüt Kâr","Faaliyet Kârı","Net Kâr"]
    )

    if not five_df.empty:
        fig_line = px.line(five_df, x="Yıl", y="Net Kâr", markers=True)
        fig_line.update_layout(margin=dict(l=0,r=0,t=0,b=0), xaxis=dict(type="category"),
                               xaxis_title=None, yaxis_title=None)
    else:
        fig_line = px.line(pd.DataFrame({"Yıl":[],"Net Kâr":[]}), x="Yıl", y="Net Kâr")

    if not five_df.empty:
        prof_melt = five_df.melt(id_vars=["Yıl"], value_vars=["Brüt Kâr","Faaliyet Kârı","Net Kâr"],
                                 var_name="Kalem", value_name="Tutar")
        fig_bar_profit = px.bar(prof_melt, x="Yıl", y="Tutar", color="Kalem", barmode="group")
        fig_bar_profit.update_layout(margin=dict(l=0,r=0,t=0,b=0), legend_title=None,
                                     xaxis=dict(type="category"), xaxis_title=None, yaxis_title=None)
    else:
        fig_bar_profit = px.bar(pd.DataFrame({"x":[],"y":[]}), x="x", y="y")

    pie_row = demo_balance_snapshot(e_sel)
    pie_df = pd.DataFrame({
        "Kalem": ["Dönen Varlıklar","Duran Varlıklar","KV Yükümlülükler","UV Yükümlülükler","Özkaynaklar"],
        "Tutar": [float(pie_row.DonenVarliklar), float(pie_row.DuranVarliklar),
                  float(pie_row.KVYK), float(pie_row.UVYK), float(pie_row.Ozkaynaklar)]
    })
    fig_pie = px.pie(pie_df, names="Kalem", values="Tutar", hole=0.4)
    fig_pie.update_layout(margin=dict(l=0,r=0,t=0,b=0), legend_title=None)

    if not five_df.empty:
        ns_melt = five_df.melt(id_vars=["Yıl"], value_vars=["Net Satışlar","Net Kâr"],
                               var_name="Kalem", value_name="Tutar")
        fig_5y = px.bar(ns_melt, x="Yıl", y="Tutar", color="Kalem", barmode="group")
        fig_5y.update_layout(margin=dict(l=0,r=0,t=0,b=0), legend_title=None,
                             xaxis=dict(type="category"), xaxis_title=None, yaxis_title=None)
    else:
        fig_5y = px.bar(pd.DataFrame({"x":[],"y":[]}), x="x", y="y")

    return fig_line, fig_bar_profit, fig_pie, fig_5y

# -------------------------------------------------
# Excel export (ham ve rapor)
# -------------------------------------------------
@app.callback(
    Output("download-income", "data"),
    Input("download-income-btn", "n_clicks"),
    State("income-store", "data"),
    State("year-selector", "value"),
    prevent_initial_call=True,
)
def dl_income(n, store, year):
    if not store:
        return dash.no_update
    df = pd.DataFrame.from_records(store["records"], columns=store["columns"])
    return dcc.send_data_frame(df.to_excel, f"Gelir_Tablosu_{year}.xlsx", index=False)

@app.callback(
    Output("download-balance", "data"),
    Input("download-balance-btn", "n_clicks"),
    State("balance-store", "data"),
    State("year-selector", "value"),
    prevent_initial_call=True,
)
def dl_balance(n, store, year):
    if not store:
        return dash.no_update
    df = pd.DataFrame.from_records(store["records"], columns=store["columns"])
    return dcc.send_data_frame(df.to_excel, f"Bilanco_{year}.xlsx", index=False)

@app.callback(
    Output("download-report", "data"),
    Input("download-report-btn", "n_clicks"),
    State("report-income-formatted", "data"),
    State("report-balance-aktif", "data"),
    State("report-balance-pasif", "data"),
    State("report-equity", "data"),
    State("report-cashflow", "data"),
    State("report-ratios", "data"),
    State("report-compare", "data"),
    State("year-selector", "value"),
    prevent_initial_call=True,
)
def dl_report(_n, inc_fmt, akt, pas, eq, cf, rat, cmp, year):
    if not all([inc_fmt, akt, pas, eq, cf, rat, cmp]):
        return dash.no_update

    def to_df(store):
        return pd.DataFrame.from_records(store["records"], columns=store["columns"])

    df_inc = to_df(inc_fmt)
    df_akt = to_df(akt)
    df_pas = to_df(pas)
    df_eq  = to_df(eq)
    df_cf  = to_df(cf)
    df_rat = to_df(rat)
    df_cmp = to_df(cmp)

    def writer_fn(bytes_io):
        with pd.ExcelWriter(bytes_io, engine="xlsxwriter") as xw:
            df_inc.to_excel(xw, sheet_name="Gelir Tablosu", index=False)
            df_akt.to_excel(xw, sheet_name="Bilanço-Aktif", index=False)
            df_pas.to_excel(xw, sheet_name="Bilanço-Pasif", index=False)
            df_eq.to_excel(xw,  sheet_name="Özkaynak Değişim", index=False)
            df_cf.to_excel(xw,  sheet_name="Nakit Akış", index=False)
            df_rat.to_excel(xw, sheet_name="Rasyolar", index=False)
            df_cmp.to_excel(xw, sheet_name="Karşılaştırma 5Y", index=False)
            for sh in xw.sheets.values():
                sh.set_column(0, 0, 35)
                sh.set_column(1, 10, 18)

    filename = f"Rapor_{year}_Tum_Bolumler.xlsx"
    return dcc.send_bytes(writer_fn, filename)

# -------------------------------------------------
# Run
# -------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8040, debug=False)
