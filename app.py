"""Dashboard interaktif US Accidents untuk kelompok Gutt.

Dataset terolah dibaca melalui query engine DuckDB milik Data Backend.
Aplikasi hanya menerima hasil agregasi dan metrik model yang sudah disimpan.
"""

from base64 import b64encode
from html import escape
from pathlib import Path
import json
import logging
from threading import RLock

import plotly.graph_objects as go
import streamlit as st

from src import queries as q

st.set_page_config(
    page_title="US Accidents | Traffic Analytics",
    page_icon=":material/add_road:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

ROOT = Path(__file__).resolve().parent
METRICS_PATH = ROOT / "artifacts" / "severity_model" / "metrics.json"
DATA_URL = "https://huggingface.co/datasets/Bejongs/us-accidents-cleaned"

BLUE = "#265CAA"
NAVY = "#17243B"
SLATE = "#63748C"
TEAL = "#147F86"
AMBER = "#E39A2D"
RUST = "#BA523B"
GRID = "#E6ECF3"
SEVERITY_COLORS = {1: TEAL, 2: BLUE, 3: AMBER, 4: RUST}
MODEL_LABELS = {
    "dummy_classifier": "Dummy Classifier",
    "logistic_regression": "Logistic Regression",
    "decision_tree": "Decision Tree",
}
DAYS = {
    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu",
    "Sunday": "Minggu",
}
PAGES = ["Ringkasan", "Waktu & wilayah", "Cuaca & severity", "Model ML"]


# Tampilan dan navigasi. Gambar dan huruf dimuat secara lokal.
ASSETS = ROOT / "assets"
ROUTES = ("ringkasan", "waktu-wilayah", "cuaca", "model")
TITLES = ("Pola kecelakaan<br>di Amerika Serikat", "Waktu dan wilayah",
          "Cuaca dan severity", "Evaluasi model")
DECKS = (
    "Telusuri waktu dan lokasi kecelakaan serta dampaknya pada arus lalu lintas.",
    "Bandingkan jam, hari, dan lokasi dengan jumlah kecelakaan terbanyak.",
    "Lihat bagaimana tingkat gangguan lalu lintas berbeda menurut cuaca, waktu, dan jarak pandang.",
    "Bandingkan kemampuan tiga model dalam mengenali kecelakaan yang berdampak besar pada lalu lintas.",
)
ICONS = {
    "road": '<path d="M3 20 9 4h6l6 16M12 5v2m0 4v2m0 4v3M3 20h18"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18m-13 5h2m4 0h2"/>',
    "filter": '<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.4"/><circle cx="15" cy="17" r="2.4"/>',
    "forward": '<path d="M4 12h16m-7-7 7 7-7 7"/>',
    "external": '<path d="m5 19 14-14M6 5h13v13"/>',
    "map": '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zm6-3v15m6-12v15"/>',
    "severity": '<path d="M3 20v-5m6 5V9m6 11V6m6 14V3" stroke-width="2.8"/>',
    "weather": '<path d="M7 18a4 4 0 0 1 0-8 6 6 0 0 1 11 2 3 3 0 0 1 0 6zM3 4l1.5 1.5M9 2v2M2 9h1"/>',
    "sun": '<circle cx="12" cy="12" r="4.2"/><path d="M12 2v2m0 16v2m10-10h-2M4 12H2m3-7 1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    "time": '<circle cx="12" cy="13" r="8.5"/><path d="M12 9v4l3 2M9 2h6m3 4 2-2"/>',
    "pin": '<path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
}


def icon(name):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="black" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
           + ICONS[name] + '</svg>')
    encoded = b64encode(svg.encode()).decode()
    return (f'<i class="symbol" aria-hidden="true" '
            f'style="--symbol:url(data:image/svg+xml;base64,{encoded})"></i>')


@st.cache_data(show_spinner=False)
def stylesheet():
    css = (ASSETS / "traffic.css").read_text(encoding="utf-8")
    for filename in ("golden-gate.webp", "highway.webp", "DM400Regular.woff2", "DM700Bold.woff2"):
        mime = "image/webp" if filename.endswith("webp") else "font/woff2"
        data = b64encode((ASSETS / filename).read_bytes()).decode("ascii")
        css = css.replace(f"url({filename})", f"url(data:{mime};base64,{data})")
    return "<style>" + css + "</style>"


# Gunakan tombol bawaan Streamlit agar sidebar tetap berfungsi di layar kecil.
# Hanya skrip statis yang dijalankan. Nilai filter dan data tidak masuk ke skrip.
FILTER_SCRIPT = """
<script>
(() => {
    const trigger = document.querySelector('.open-filters');
    if (!trigger) return;
    trigger.onclick = () => {
        const panel = document.querySelector('[data-testid="stSidebar"]');
        const toggle = document.querySelector('[data-testid="stExpandSidebarButton"]');
        if (toggle) toggle.click();
        else if (panel) panel.querySelector('[data-testid="stSidebarHeader"] button')?.click();
    };
})();
</script>"""


def period_label(key):
    if key is None:
        return "2016 – Maret 2023"
    first, last = key[:2]
    if first == last:
        return "Januari – Maret 2023" if first == 2023 else str(first)
    end_label = "Maret 2023" if last == 2023 else str(last)
    return f"{first} – {end_label}"


def render_nav(index, pages):
    with st.container(key="mast", horizontal=True, gap=None, vertical_alignment="center"):
        st.html(f'<div class="identity"><span>{icon("road")}</span>US Accidents</div>',
                width="content")
        with st.container(key=f"links_{index}", horizontal=True, width="content", gap=None):
            for page in pages:
                st.page_link(page, width="content")
        with st.popover("Menu", key="phone_menu", type="tertiary"):
            for page in pages:
                st.page_link(page, width="stretch")
        action = st.empty()
        action.html(f'<a class="open-data" href="{DATA_URL}" rel="noopener" target="_blank">'
                    f'Dataset {icon("external")}</a>', width="content")
        return action


def cover_text(index, key, jump=False):
    link = ('<a class="explore" href="#ringkasan" target="_self">Lihat ringkasan'
            f'<span>{icon("forward")}</span></a>') if jump else ""
    return f"""
    <div class="cover-copy">
        <div class="period">{icon("calendar")}{period_label(key)}</div>
        <h1>{TITLES[index]}</h1>
        <p>{DECKS[index]}</p>
        {link}
    </div>"""


def render_cover(index, pages):
    """Tampilkan navigasi segera, lalu isi ringkasan saat query selesai."""
    with st.container(key="panorama" if index == 0 else "compact", gap=None):
        action = render_nav(index, pages)
        copy = st.empty()
        active = st.session_state.get("active_filters") if index != 3 else None
        copy.html(cover_text(index, active))
        total = st.empty()
    return action, copy, total


def total_note(kpi):
    return f"""
    <div class="hero-stat">
        <div class="thumb" aria-hidden="true"></div>
        <div><strong>{count(kpi["total_accidents"])}</strong>
        <span>kecelakaan tercatat di<br>{count(kpi["total_states"])} negara bagian</span></div>
    </div>"""


def scope_summary(key):
    _, _, states, levels, weather, times = key
    time_names = {"Day": "Siang", "Night": "Malam"}
    items = [
        ("calendar", str(key[0]) if key[0] == key[1] else f"{key[0]}–{key[1]}"),
        ("map", ", ".join(states) if 0 < len(states) <= 3 else
         (f"{len(states)} negara bagian" if states else "Semua wilayah")),
        ("severity", "Severity " + (", ".join(map(str, levels)) if levels else "1–4")),
        ("weather", weather[0] if len(weather) == 1 else
         (f"{len(weather)} kondisi" if weather else "Semua cuaca")),
        ("sun", " & ".join(time_names.get(t, t) for t in times) if times else "Siang & malam"),
    ]
    cells = "".join(f'<span>{icon(symbol)}{escape(value)}</span>' for symbol, value in items)
    st.html(f'<div class="scope" aria-label="Cakupan data aktif">{cells}</div>')


def section_title(tag, heading, accent, anchor):
    st.html(f'<div class="section-intro" id="{anchor}"><span class="dot-label">{tag}</span>'
            f'<h2>{heading}<br><span>{accent}</span></h2></div>')


def feature_cards(kpi, severity, states):
    """Gunakan metrik dan proporsi asli dari hasil filter yang sama."""
    section_title("Ringkasan", "Dampak kecelakaan", "pada arus lalu lintas", "ringkasan")
    by_level = {row["severity"]: row["percentage"] for row in severity.to_dicts()}
    bars = ""
    for level in range(1, 5):
        share = by_level.get(level, 0)
        bars += (f'<div title="Severity {level} · {percent(share)}">'
                 f'<span style="height:{max(0, min(100, share))}%"></span>'
                 f'<b>{level}</b></div>')
    top = states.row(0, named=True) if states.height else None
    average = kpi["avg_duration_min"]
    with st.container(key="features", gap=None):
        first, second, third = st.columns(3, gap="small")
        with first, st.container(key="duration", gap=None):
            st.html(f'<div class="card-title"><h3>Durasi<br>rata-rata</h3>{icon("time")}</div>'
                    '<p class="card-text">Selisih waktu mulai dan berakhirnya kejadian.</p>')
            st.metric("Durasi rata-rata", f"{number(average, 1)} menit" if average is not None else "—",
                      label_visibility="collapsed")
        with second, st.container(key="location", gap=None):
            st.html(f'<div class="card-title"><h3>Negara bagian teratas</h3>{icon("pin")}</div>'
                    '<p class="card-text">Wilayah dengan jumlah kejadian terbanyak.</p>')
            if top:
                st.html(f'<div class="state-note">{count(top["total_accidents"])} kejadian</div>')
            st.metric("Negara bagian teratas", kpi["top_state"] or "—", label_visibility="collapsed")
        with third, st.container(key="impact", gap=None):
            st.metric("Severity tinggi", percent(kpi["high_severity_pct"]), label_visibility="collapsed")
            st.html(f'<p class="card-text">Kejadian dengan severity 3–4</p>'
                    f'<div class="levels" aria-hidden="true">{bars}</div>'
                    '<p class="scale">Proporsi per tingkat severity</p>')
    st.caption("Severity menunjukkan tingkat gangguan arus lalu lintas. Angka 1 berarti dampak paling ringan dan 4 paling berat.")


def highlight_rows(monthly, severity, states, kpi):
    links = []
    if monthly.height:
        peak = top_row(monthly.to_dicts(), "total_accidents")
        links.append(("calendar", "tren-bulanan", "Bulan dengan kejadian terbanyak",
                      f'{month_label(peak["month"])} · {count(peak["total_accidents"])} kejadian'))
    if severity.height:
        mode = top_row(severity.to_dicts(), "total_accidents")
        links.append(("severity", "komposisi", "Tingkat severity paling umum",
                      f'Severity {mode["severity"]} · {percent(mode["percentage"])} dari total kejadian'))
    if states.height:
        top = states.row(0, named=True)
        share = top["total_accidents"] / kpi["total_accidents"] * 100
        links.append(("map", "wilayah", "Kontribusi negara bagian teratas",
                      f'{top["state"]} · {percent(share)} dari total kejadian'))
    if not links:
        return
    with st.container(key="findings", gap=None):
        left, right = st.columns([1, 1.06], gap="large")
        with left:
            st.html('<span class="dot-label">Temuan</span><h2 class="find-title">Kapan dan di mana<br>kejadian memuncak?</h2>')
            if monthly.height:
                st.download_button("Unduh data bulanan", monthly.write_csv(),
                                   file_name="ringkasan_kecelakaan_bulanan.csv", mime="text/csv",
                                   icon=":material/download:", on_click="ignore")
            st.html('<div class="frames" aria-hidden="true"><i></i><i></i></div>')
        with right:
            rows = "".join(
                f'<a href="#{target}" target="_self">{icon(symbol)}'
                f'<div><strong>{title}</strong><span>{escape(detail)}</span></div>{icon("external")}</a>'
                for symbol, target, title, detail in links)
            st.html(f'<nav class="find-list" aria-label="Lihat grafik temuan">{rows}</nav>')


# ==========================================================
# 1. KONEKSI DAN CACHE
# ==========================================================

@st.cache_resource(show_spinner=False)
def get_connection():
    """Gunakan satu koneksi per proses; lock melindungi query antar sesi."""
    con = q.connect_dataset()
    try:
        # Batasi penggunaan memori DuckDB untuk lingkungan deployment.
        con.execute("SET memory_limit = '512MB'")
        return con, RLock()
    except Exception:
        con.close()
        raise


@st.cache_data(ttl=3600, max_entries=2, show_spinner=False)
def load_filter_options():
    con, lock = get_connection()
    with lock:
        return q.get_filter_options(con)


@st.cache_data(ttl=3600, max_entries=64, show_spinner=False)
def load_query(name, filter_key):
    """Cache hasil agregasi menurut nama query dan pilihan filter."""
    year_min, year_max, states, severities, weather, day_night = filter_key
    filters = q.Filters(
        year_min=year_min,
        year_max=year_max,
        states=states,
        severities=severities,
        weather_conditions=weather,
        day_nights=day_night,
    )
    functions = {
        "kpis": q.query_kpis,
        "yearly": q.query_yearly,
        "monthly": q.query_monthly,
        "hourly": q.query_hourly,
        "weekday": q.query_weekday,
        "severity": q.query_severity,
        "states": q.query_top_states,
        "cities": q.query_top_cities,
        "weather": q.query_weather,
        "day_night": q.query_day_night,
        "map": q.query_map_density,
        "visibility": q.query_visibility,
    }
    con, lock = get_connection()
    with lock:
        return functions[name](con, filters)


@st.cache_data(ttl=3600, show_spinner=False)
def load_model_metrics():
    with METRICS_PATH.open(encoding="utf-8") as file:
        return json.load(file)


# ==========================================================
# 2. FORMAT ANGKA DAN KOMPONEN GRAFIK
# ==========================================================

def count(value):
    return "—" if value is None else f"{int(value):,}".replace(",", ".")


def number(value, digits=2):
    return "—" if value is None else f"{float(value):,.{digits}f}".translate(
        str.maketrans(",.", ".,")
    )


def percent(value, digits=2):
    return "—" if value is None else f"{number(value, digits)}%"


def month_label(value):
    months = (
        "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    )
    return f"{months[value.month]} {value.year}"


def top_row(rows, field):
    return max(rows, key=lambda row: row[field]) if rows else None


def fig_style(fig, x_title=None, y_title=None, height=350):
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=15, r=20, t=24, b=18),
        bargap=0.28, barcornerradius=5,
        hoverlabel=dict(bgcolor="white", font_color=NAVY),
        font=dict(family="DM Sans, Arial, sans-serif", size=13, color=NAVY),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        colorway=[BLUE, AMBER, TEAL, RUST],
    )
    if x_title:
        fig.update_xaxes(title_text=x_title, showgrid=False)
    if y_title:
        fig.update_yaxes(title_text=y_title, gridcolor=GRID)
    return fig


def chart(fig, key):
    config = {"displaylogo": False, "responsive": True}
    if key == "density":
        # Batas negara bagian dari US Atlas, disajikan oleh Streamlit.
        config["topojsonURL"] = "./app/static/"
    st.plotly_chart(
        fig, width="stretch", key=key,
        theme=None, config=config,
    )


def insight(message):
    st.html(f'<p class="insight">{escape(message)}</p>')


def empty_chart(message="Tidak ada data untuk grafik ini pada filter aktif."):
    st.info(message)


def chart_bar(labels, values, color=BLUE, horizontal=False,
              x_title="Kategori", y_title="Jumlah kecelakaan"):
    if horizontal:
        fig = go.Figure(go.Bar(
            x=values, y=labels, orientation="h",
            marker_color=color, hovertemplate="%{y}: %{x:,}<extra></extra>",
        ))
        fig.update_yaxes(autorange="reversed")
    else:
        fig = go.Figure(go.Bar(
            x=labels, y=values, marker_color=color,
            hovertemplate="%{x}: %{y:,}<extra></extra>",
        ))
    return fig_style(fig, x_title, y_title)


# ==========================================================
# 3. SIDEBAR: FILTER BERDASARKAN DATASET ASLI
# ==========================================================

def sidebar_filters(options):
    years = sorted(int(x) for x in options["years"] if x is not None)
    states = sorted(str(x) for x in options["states"] if x is not None)
    severities = sorted(int(x) for x in options["severities"] if x is not None)
    weather = sorted(str(x) for x in options["weather_conditions"] if x is not None)
    day_nights = sorted(str(x) for x in options["day_nights"] if x is not None)

    if not years:
        with st.container(key="report"):
            st.warning("Dataset tidak memiliki tahun kejadian yang valid.")
        st.stop()

    initial = (years[0], years[-1], (), (), (), ())
    active = st.session_state.get("active_filters", initial)

    # Hindari default tidak valid jika opsi dataset berubah.
    start = max(years[0], min(int(active[0]), years[-1]))
    end = max(start, min(int(active[1]), years[-1]))

    with st.sidebar.form("traffic_filters", border=False):
        st.header("Filter data", anchor=False)
        if years[0] == years[-1]:
            period = (years[0], years[0])
            st.caption(f"Tahun tersedia: {years[0]}")
        else:
            period = st.slider(
                "Rentang tahun", min_value=years[0], max_value=years[-1],
                value=(start, end), step=1, key="period_input",
            )
        chosen_states = st.multiselect(
            "Negara bagian", states,
            default=[x for x in active[2] if x in states],
            placeholder="Semua negara bagian", key="states_input",
        )
        chosen_severity = st.multiselect(
            "Severity (1–4)", severities,
            default=[x for x in active[3] if x in severities],
            placeholder="Semua severity", key="severity_input",
        )
        chosen_weather = st.multiselect(
            "Kondisi cuaca", weather,
            default=[x for x in active[4] if x in weather],
            placeholder="Semua kondisi cuaca", key="weather_input",
        )
        chosen_day_night = st.multiselect(
            "Siang / malam", day_nights,
            default=[x for x in active[5] if x in day_nights],
            placeholder="Semua periode", key="day_input",
        )
        st.caption("Pilihan kosong berarti semua kategori.")
        apply = st.form_submit_button("Terapkan filter", type="primary", width="stretch")

    if st.sidebar.button("Reset filter", width="stretch"):
        for name in ("period_input", "states_input", "severity_input", "weather_input", "day_input"):
            st.session_state.pop(name, None)
        st.session_state["active_filters"] = initial
        st.rerun()

    if apply or "active_filters" not in st.session_state:
        active = (
            int(period[0]), int(period[1]),
            tuple(sorted(chosen_states)), tuple(sorted(chosen_severity)),
            tuple(sorted(chosen_weather)), tuple(sorted(chosen_day_night)),
        )
        st.session_state["active_filters"] = active

    st.sidebar.caption(f"Periode aktif: {active[0]}–{active[1]}")
    st.sidebar.markdown(f"[Dataset publik]({DATA_URL})")
    return active


# ==========================================================
# 4. RINGKASAN
# ==========================================================

def show_kpis(kpi):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total kecelakaan", count(kpi["total_accidents"]))
    c2.metric("Severity tinggi (3–4)", percent(kpi["high_severity_pct"]))
    c3.metric("Rata-rata durasi", f"{number(kpi['avg_duration_min'], 1)} menit"
              if kpi["avg_duration_min"] is not None else "—")
    c4.metric("Negara bagian teratas", kpi["top_state"] or "—")
    st.caption("Severity mengukur besarnya gangguan arus lalu lintas. Angka ini tidak menunjukkan jumlah korban.")


def render_overview(key, kpi):
    with st.spinner("Mengambil ringkasan tren dan komposisi..."):
        monthly = load_query("monthly", key)
        severity = load_query("severity", key)
        states = load_query("states", key)

    feature_cards(kpi, severity, states)
    highlight_rows(monthly, severity, states, kpi)
    st.subheader("Tren kecelakaan bulanan", anchor="tren-bulanan")
    if monthly.height:
        rows = monthly.to_dicts()
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=monthly["month"].to_list(), y=monthly["total_accidents"].to_list(),
            mode="lines+markers" if monthly.height == 1 else "lines", name="Kecelakaan tercatat",
            line=dict(color=BLUE, width=2.5),
            fill="tozeroy", fillcolor="rgba(38, 92, 170, 0.10)",
        ))
        fig.add_trace(go.Scatter(
            x=monthly["month"].to_list(), y=monthly["moving_avg_3m"].to_list(),
            mode="lines", name="Rata-rata 3 bulan",
            line=dict(color=AMBER, width=2.5, dash="dash"),
            connectgaps=False,
        ))
        fig.update_layout(hovermode="x unified")
        chart(fig_style(fig, "Bulan kejadian", "Jumlah kecelakaan", 370), "monthly")
        peak = top_row(rows, "total_accidents")
        insight(f"{month_label(peak['month'])} adalah bulan tercatat tertinggi "
                f"dalam filter ini, yaitu {count(peak['total_accidents'])} kejadian.")
        st.caption("Rata-rata bergerak menggunakan tiga bulan yang memiliki data. "
                   "Data tahun 2023 hanya tersedia hingga Maret.")

    else:
        empty_chart()

    left, right = st.columns([1, 1.35])
    with left:
        st.subheader("Komposisi severity", anchor="komposisi")
        if severity.height:
            rows = severity.to_dicts()
            labels = [f"Severity {r['severity']}" for r in rows]
            fig = go.Figure(go.Pie(
                labels=labels, values=[r["total_accidents"] for r in rows],
                hole=0.56, sort=False,
                marker=dict(colors=[SEVERITY_COLORS.get(r["severity"], SLATE) for r in rows]),
                textinfo="percent",
                hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>",
            ))
            fig.add_annotation(text=count(kpi["total_accidents"]), x=0.5, y=0.5,
                               xref="paper", yref="paper", showarrow=False,
                               font=dict(size=19, color=NAVY))
            chart(fig_style(fig, height=330), "severity")
            dominant = top_row(rows, "total_accidents")
            insight(f"Severity {dominant['severity']} paling banyak "
                    f"({percent(dominant['percentage'])}). "
                    f"Sebanyak {count(kpi['high_severity_accidents'])} kejadian "
                    f"termasuk severity 3–4 ({percent(kpi['high_severity_pct'])}).")
        else:
            empty_chart()

    with right:
        st.subheader("Negara bagian dengan kejadian terbanyak", anchor="wilayah")
        if states.height:
            rows = states.to_dicts()
            fig = chart_bar(
                [r["state"] for r in rows], [r["total_accidents"] for r in rows],
                horizontal=True, x_title="Jumlah kecelakaan", y_title="Negara bagian",
            )
            chart(fig, "states")
            first = rows[0]
            share = first["total_accidents"] / kpi["total_accidents"] * 100
            insight(f"{first['state']} mencatat {count(first['total_accidents'])} "
                    f"kejadian ({percent(share)} dari seluruh hasil filter). "
                    "Jumlah ini bukan tingkat risiko per kendaraan.")
        else:
            empty_chart()


# ==========================================================
# 5. ANALISIS WAKTU DAN WILAYAH
# ==========================================================

def render_time_and_region(key):
    with st.spinner("Mengagregasi data waktu dan lokasi..."):
        hourly = load_query("hourly", key)
        weekday = load_query("weekday", key)
        density = load_query("map", key)
        cities = load_query("cities", key)

    left, right = st.columns(2)
    with left:
        st.subheader("Pola kejadian per jam")
        if hourly.height:
            rows = hourly.to_dicts()
            peak = top_row(rows, "total_accidents")
            chart(chart_bar(
                [f"{r['hour']:02d}:00" for r in rows],
                [r["total_accidents"] for r in rows],
                color=[AMBER if r["hour"] == peak["hour"] else BLUE for r in rows],
                x_title="Jam lokal", y_title="Jumlah kecelakaan",
            ), "hours")
            insight(f"Jam {peak['hour']:02d}:00 memiliki jumlah tertinggi "
                    f"({count(peak['total_accidents'])} kejadian).")
        else:
            empty_chart()

    with right:
        st.subheader("Pola kejadian per hari")
        if weekday.height:
            rows = weekday.to_dicts()
            peak = top_row(rows, "total_accidents")
            chart(chart_bar(
                [DAYS.get(r["day_name"], r["day_name"]) for r in rows],
                [r["total_accidents"] for r in rows],
                color=[AMBER if r["day_name"] == peak["day_name"] else TEAL for r in rows],
                x_title="Hari kejadian", y_title="Jumlah kecelakaan",
            ), "weekday")
            insight(f"{DAYS.get(peak['day_name'], peak['day_name'])} mencatat "
                    f"{count(peak['total_accidents'])} kejadian, terbanyak pada filter ini.")
        else:
            empty_chart()

    st.subheader("Peta kepadatan kecelakaan")
    st.caption("Peta menampilkan hingga 2.000 area berukuran 0,1° dengan sedikitnya 5 kejadian per area.")
    if density.height:
        rows = density.to_dicts()
        peak = top_row(rows, "total_accidents")
        fig = go.Figure(go.Scattergeo(
            lat=[r["lat"] for r in rows], lon=[r["lon"] for r in rows],
            mode="markers",
            text=[f"{count(r['total_accidents'])} kecelakaan<br>"
                  f"{count(r['high_severity_accidents'])} severity 3–4" for r in rows],
            hovertemplate="%{text}<extra></extra>",
            marker=dict(
                size=[4 + 17 * (r["total_accidents"] / peak["total_accidents"]) ** 0.5
                      for r in rows],
                color=[r["total_accidents"] for r in rows],
                colorscale=[[0, "#B7DBFF"], [0.45, BLUE], [1, RUST]],
                colorbar=dict(title="Kejadian"),
                opacity=0.72, line=dict(width=0),
            ),
        ))
        fig_style(fig, height=500)
        fig.update_geos(
            scope="usa", projection_type="albers usa", resolution=110, visible=False,
            showland=True, landcolor="#EAF1FC", subunitcolor="#BCCBE1",
            showsubunits=True, bgcolor="rgba(0,0,0,0)",
        )
        chart(fig, "density")
        insight(f"Grid terpadat yang ditampilkan memiliki "
                f"{count(peak['total_accidents'])} kejadian. "
                "Peta berisi agregat lokasi, bukan titik kejadian individual.")
    else:
        empty_chart("Tidak ada grid dengan minimum 5 kejadian pada filter ini.")

    st.subheader("10 kota dengan kejadian terbanyak")
    if cities.height:
        st.dataframe(cities, hide_index=True, width="stretch", column_config={
            "state": "Negara bagian", "city": "Kota",
            "total_accidents": st.column_config.NumberColumn("Kecelakaan", format="%d"),
            "high_severity_accidents": st.column_config.NumberColumn("Severity 3–4", format="%d"),
        })
        first = cities.row(0, named=True)
        insight(f"{first['city']}, {first['state']}, memiliki "
                f"{count(first['total_accidents'])} kejadian tercatat.")
    else:
        empty_chart()


# ==========================================================
# 6. CUACA, SEVERITY, DAN JARAK PANDANG
# ==========================================================

def render_weather(key):
    with st.spinner("Mengagregasi kondisi lingkungan..."):
        weather = load_query("weather", key)
        day_night = load_query("day_night", key)
        visibility = load_query("visibility", key)

    st.subheader("Kondisi cuaca dan severity")
    if weather.height:
        rows = weather.to_dicts()
        totals = {}
        by_severity = {}
        for row in rows:
            condition = row["weather_condition"]
            totals[condition] = totals.get(condition, 0) + row["total_accidents"]
            by_severity[(condition, row["severity"])] = row["total_accidents"]
        order = sorted(totals, key=lambda x: (-totals[x], str(x)))

        fig = go.Figure()
        for level in sorted({r["severity"] for r in rows}):
            fig.add_trace(go.Bar(
                y=order,
                x=[by_severity.get((condition, level), 0) for condition in order],
                name=f"Severity {level}", orientation="h",
                marker_color=SEVERITY_COLORS.get(level, SLATE),
                hovertemplate="%{y}: %{x:,}<extra></extra>",
            ))
        fig_style(fig, "Jumlah kecelakaan", "Kondisi cuaca", 430)
        fig.update_layout(barmode="stack")
        fig.update_yaxes(autorange="reversed")
        chart(fig, "weather")
        insight(f"{order[0]} adalah kondisi yang paling sering tercatat "
                f"({count(totals[order[0]])} kecelakaan) di antara kondisi teratas. "
                "Ini bukan bukti cuaca tersebut menyebabkan kecelakaan: "
                "data tidak memuat lama paparan atau volume lalu lintas.")
    else:
        empty_chart()

    left, right = st.columns(2)
    with left:
        st.subheader("Siang dan malam")
        if day_night.height:
            rows = day_night.to_dicts()
            chart(chart_bar(
                [r["day_night"] for r in rows], [r["total_accidents"] for r in rows],
                color=[AMBER if str(r["day_night"]).lower() == "day" else NAVY
                       for r in rows],
                x_title="Periode cahaya", y_title="Jumlah kecelakaan",
            ), "day_night")
            first = top_row(rows, "total_accidents")
            insight(f"Kategori {first['day_night']} paling banyak tercatat "
                    f"({count(first['total_accidents'])} kejadian); "
                    f"{percent(first['high_severity_pct'])} termasuk severity tinggi.")
        else:
            empty_chart()

    with right:
        st.subheader("Jarak pandang menurut severity")
        if visibility.height:
            rows = visibility.to_dicts()
            fig = go.Figure()
            for row in rows:
                level = row["severity"]
                fig.add_trace(go.Box(
                    name=f"Severity {level}",
                    q1=[row["q1"]], median=[row["median"]], q3=[row["q3"]],
                    lowerfence=[row["minimum"]], upperfence=[row["maximum"]],
                    marker_color=SEVERITY_COLORS.get(level, SLATE),
                    boxpoints=False, showlegend=False,
                ))
            chart(fig_style(fig, "Severity", "Jarak pandang (mil)", 350), "visibility")
            lowest = min(rows, key=lambda r: r["median"])
            insight(f"Severity {lowest['severity']} memiliki median jarak pandang "
                    f"terendah ({number(lowest['median'])} mil) pada data non-null.")
            st.caption("Kotak menunjukkan perkiraan kuartil. Garis menunjukkan "
                       "minimum–maksimum nilai tercatat, bukan batas 1,5 IQR.")
        else:
            empty_chart("Tidak ada nilai jarak pandang yang tersedia.")


# ==========================================================
# 7. HASIL MODEL MACHINE LEARNING
# ==========================================================

def render_model():
    st.header("Klasifikasi severity tinggi", anchor=False)
    st.caption("Model memprediksi kelas 1 untuk severity 3–4 dan kelas 0 untuk severity 1–2. "
               "Filter dashboard tidak mengubah hasil evaluasi ini.")
    try:
        data = load_model_metrics()
        best = data["best_model"]
        result = data["test_results"][best]
        validation = data["validation_results"]
        test = data["test_results"]
        splits = data["data_splits"]
    except (OSError, ValueError, KeyError):
        logging.exception("Artifact metrik tidak dapat dibaca")
        st.error("Metrik ML tidak tersedia. Pastikan artifacts/severity_model/metrics.json ada.")
        return

    st.subheader(f"{MODEL_LABELS.get(best, best)} terpilih dari hasil validasi")
    acc, prec, rec, f1, auc = st.columns(5)
    for col, label, metric in [
        (acc, "Accuracy", "accuracy"), (prec, "Precision", "precision"),
        (rec, "Recall", "recall"), (f1, "F1-score", "f1_score"),
        (auc, "ROC-AUC", "roc_auc"),
    ]:
        col.metric(label, percent(result[metric] * 100))

    st.caption(f"Skor F1 pada data validasi mencapai {percent(validation[best]['f1_score'] * 100)}. "
               "Kelima angka di atas menunjukkan performa model pada data uji.")

    st.subheader("Pembagian data berdasarkan waktu")
    split_rows = []
    for label in ["train", "validation", "test"]:
        split = splits[label]
        sample = split["sampled_rows"]
        split_rows.append({
            "Bagian": label.title(),
            "Periode": f"{split['year_min']}–{split['year_max']}",
            "Sampel": sample,
            "Severity tinggi": percent(split["sample_distribution"]["1"] / sample * 100),
        })
    st.dataframe(split_rows, width="stretch", hide_index=True)

    left, right = st.columns([1.4, 1])
    with left:
        st.subheader("Perbandingan model pada test set")
        models = list(test)
        fig = go.Figure()
        for metric, label, color in [
            ("precision", "Precision", SLATE), ("recall", "Recall", BLUE),
            ("f1_score", "F1-score", AMBER), ("roc_auc", "ROC-AUC", TEAL),
        ]:
            fig.add_trace(go.Bar(
                x=[MODEL_LABELS.get(m, m) for m in models],
                y=[test[m][metric] * 100 for m in models],
                name=label, marker_color=color,
                hovertemplate="%{x}: %{y:.2f}%<extra></extra>",
            ))
        fig_style(fig, "Model", "Skor (%)", 390)
        fig.update_layout(barmode="group")
        fig.update_yaxes(range=[0, 100])
        chart(fig, "model_scores")

    with right:
        st.subheader("Confusion matrix model terpilih")
        matrix = result["confusion_matrix"]
        labels = ["Severity 1–2", "Severity 3–4"]
        fig = go.Figure(go.Heatmap(
            z=matrix, x=labels, y=labels, text=matrix, texttemplate="%{text:,}",
            colorscale=[[0, "#EDF4FF"], [1, BLUE]],
            showscale=False,
            hovertemplate="Aktual: %{y}<br>Prediksi: %{x}<br>Jumlah: %{z:,}<extra></extra>",
        ))
        fig_style(fig, "Prediksi", "Aktual", 390)
        fig.update_yaxes(autorange="reversed", rangemode="normal")
        chart(fig, "confusion")

    st.subheader("Interpretasi dan keterbatasan")
    tn, fp = matrix[0]
    fn, tp = matrix[1]
    insight(f"Model mengenali {count(tp)} dari {count(tp + fn)} "
            f"kasus severity tinggi pada test set (recall "
            f"{percent(result['recall'] * 100)}), tetapi menghasilkan "
            f"{count(fp)} false positive. Precision "
            f"{percent(result['precision'] * 100)} menunjukkan persentase prediksi positif yang benar.")
    dummy = test.get("dummy_classifier")
    if dummy:
        insight(f"Dummy Classifier memperoleh accuracy "
                f"{percent(dummy['accuracy'] * 100)}, tetapi recall "
                f"{percent(dummy['recall'] * 100)}. Accuracy saja tidak cukup "
                "untuk menilai data dengan kelas yang tidak seimbang.")
    st.warning("Proporsi severity tinggi berubah dari waktu ke waktu. "
               "Model ini merupakan eksperimen akademik, bukan sistem peringatan "
               "real-time atau prediksi korban kecelakaan.")


# ==========================================================
# 8. ENTRY POINT APLIKASI
# ==========================================================

def render_page(index, pages):
    # Evaluasi tetap bisa dibuka ketika penyimpanan data tidak terhubung.
    action, copy, total = render_cover(index, pages)
    if index == 3:
        with st.container(key="report"):
            render_model()
        return

    try:
        with st.spinner("Menyiapkan pilihan filter…"):
            options = load_filter_options()
        key = sidebar_filters(options)
        action.html(f'<button type="button" class="open-filters">{icon("filter")}Filter data</button>'
                    + FILTER_SCRIPT, width="content", unsafe_allow_javascript=True)
        with st.spinner("Menghitung ringkasan…"):
            kpi = load_query("kpis", key)
    except Exception:
        logging.exception("Koneksi atau query KPI gagal")
        with st.container(key="report"):
            st.error("Data belum dapat diakses. Periksa koneksi ke Hugging Face atau buka halaman Model ML.")
            if st.button("Coba lagi"):
                st.rerun()
        return

    has_summary = index == 0 and kpi["total_accidents"] > 0
    copy.html(cover_text(index, key, jump=has_summary))
    if has_summary:
        total.html(total_note(kpi))
    with st.container(key="report"):
        scope_summary(key)
        if not kpi["total_accidents"]:
            st.warning("Tidak ada kejadian yang cocok. Perluas rentang tahun atau reset filter di sidebar.")
            return
        try:
            if index == 0:
                render_overview(key, kpi)
            else:
                show_kpis(kpi)
                if index == 1:
                    render_time_and_region(key)
                else:
                    render_weather(key)
        except Exception:
            logging.exception("Query atau visualisasi halaman gagal")
            st.error("Grafik belum dapat ditampilkan. Periksa koneksi data atau coba rentang tahun yang lebih pendek.")


def main():
    st.html(stylesheet())

    def screen(index):
        def display():
            render_page(index, pages)
        return display

    pages = [
        st.Page(screen(i), title=label, url_path=ROUTES[i], default=(i == 0))
        for i, label in enumerate(PAGES)
    ]
    current = st.navigation(pages, position="hidden")
    with st.container(key="sheet", gap=None):
        current.run()
        st.html(f'<footer class="ref-line"><span>US Accidents · Sobhan Moosavi dkk.</span>'
                f'<a href="{DATA_URL}" target="_blank" rel="noopener">Dataset di Hugging Face'
                f'{icon("external")}</a></footer>')


if __name__ == "__main__":
    main()
