import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import hashlib
import json
import re
from pathlib import Path
import tempfile
import os
import base64
from io import BytesIO

# Configuración de la página
st.set_page_config(
    page_title="Reporte Ambiental - ISO 17025",
    page_icon="🌡️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ============================================================================
# ESTILOS PERSONALIZADOS CSS
# ============================================================================

st.markdown("""
<style>
    .main-title {
        font-size: 2.5rem;
        font-weight: bold;
        color: #2C3E50;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .sub-title {
        font-size: 1.2rem;
        color: #7F8C8D;
        text-align: center;
        margin-bottom: 2rem;
    }
    .success-card {
        background-color: #D4EDDA;
        border-radius: 10px;
        padding: 1rem;
        border-left: 4px solid #28A745;
        margin-bottom: 1rem;
    }
    .warning-card {
        background-color: #FFF3CD;
        border-radius: 10px;
        padding: 1rem;
        border-left: 4px solid #FFC107;
        margin-bottom: 1rem;
    }
    .stButton button {
        background-color: #2C3E50;
        color: white;
        font-weight: bold;
        border-radius: 5px;
        padding: 0.5rem 2rem;
        width: 100%;
    }
    .metric-container {
        background-color: #FFFFFF;
        border-radius: 10px;
        padding: 1rem;
        text-align: center;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .metric-value {
        font-size: 2rem;
        font-weight: bold;
        color: #2C3E50;
    }
    .metric-label {
        font-size: 0.9rem;
        color: #7F8C8D;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# FUNCIONES DE CORRECCIÓN
# ============================================================================

def correction_temperatura(valor):
    if pd.isna(valor):
        return np.nan
    return valor + (0.0234 * valor - 0.5065)

def correction_humedad(valor):
    if pd.isna(valor):
        return np.nan
    return valor + (0.202 * valor - 16.212)

# ============================================================================
# LÍMITES DE CONTROL
# ============================================================================

LIMITS = {
    'temperatura': {
        'nc': 21.0, 'ncs': 35.0, 'nci': 15.0, 'nas': 32.0, 'nai': 18.0,
        'min_axis': 10.0, 'max_axis': 40.0
    },
    'humedad': {
        'nc': 60.0, 'ncs': 80.0, 'nci': 20.0, 'nas': 75.0, 'nai': 15.0,
        'min_axis': 10.0, 'max_axis': 85.0
    }
}

# ============================================================================
# VERSIÓN Y HASH
# ============================================================================

VERSION_INFO = {
    'version': '2.0.0',
    'fecha_liberacion': '2025-05-14',
    'desarrollador': 'Laboratorio de Calidad',
    'estado_validacion': 'VALIDADO ISO 17025'
}

def generate_integrity_hash():
    critical_content = {
        'correction_temperatura': correction_temperatura.__code__.co_code.hex(),
        'correction_humedad': correction_humedad.__code__.co_code.hex(),
        'LIMITS': LIMITS,
        'VERSION_INFO': VERSION_INFO
    }
    content_str = json.dumps(critical_content, sort_keys=True, default=str)
    return hashlib.sha256(content_str.encode()).hexdigest()

# ============================================================================
# PARSEO DE FECHAS
# ============================================================================

def parse_date_forced(date_str):
    if pd.isna(date_str):
        return pd.NaT
    date_str = str(date_str).strip()
    pattern = r'(\d{1,2})/(\d{1,2})/(\d{2,4})(?:\s+(\d{1,2}):(\d{1,2}):(\d{1,2}))?'
    match = re.match(pattern, date_str)
    if not match:
        return pd.NaT
    day = int(match.group(1))
    month = int(match.group(2))
    year = int(match.group(3))
    hour = int(match.group(4)) if match.group(4) else 0
    minute = int(match.group(5)) if match.group(5) else 0
    second = int(match.group(6)) if match.group(6) else 0
    if year < 100:
        year = 2000 + year
    if month > 12:
        day, month = month, day
    if day < 1 or day > 31 or month < 1 or month > 12:
        return pd.NaT
    try:
        return pd.to_datetime(f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}")
    except:
        return pd.NaT

def clean_numeric_value_simple(value):
    if pd.isna(value):
        return np.nan
    value_str = str(value).strip()
    match = re.search(r'(\d+(?:\.\d+)?)', value_str)
    if match:
        try:
            return float(match.group(1))
        except:
            return np.nan
    return np.nan

def load_and_process_data(df):
    df.columns = [col.strip() for col in df.columns]
    
    date_col = None
    temp_col = None
    hum_col = None
    
    for col in df.columns:
        col_lower = col.lower()
        if 'time' in col_lower or 'fecha' in col_lower:
            date_col = col
        elif 'temp' in col_lower:
            temp_col = col
        elif 'rh' in col_lower or 'hum' in col_lower:
            hum_col = col
    
    if not all([date_col, temp_col, hum_col]):
        return None
    
    df_proc = pd.DataFrame()
    df_proc['fecha_raw'] = df[date_col]
    df_proc['fecha'] = df_proc['fecha_raw'].apply(parse_date_forced)
    df_proc['temp_leido'] = df[temp_col].apply(clean_numeric_value_simple)
    df_proc['hum_leido'] = df[hum_col].apply(clean_numeric_value_simple)
    df_proc['temp_valor'] = df_proc['temp_leido'].apply(correction_temperatura)
    df_proc['hum_valor'] = df_proc['hum_leido'].apply(correction_humedad)
    
    df_proc = df_proc.dropna(subset=['fecha'])
    df_proc = df_proc.sort_values('fecha').reset_index(drop=True)
    
    return df_proc

def aggregate_by_day(df, variable):
    col_name = 'temp_valor' if variable == 'temperatura' else 'hum_valor'
    col_leido = 'temp_leido' if variable == 'temperatura' else 'hum_leido'
    
    df_valid = df[df[col_name].notna()].copy()
    if len(df_valid) == 0:
        return pd.DataFrame()
    
    df_valid['fecha_dia'] = df_valid['fecha'].dt.date
    daily = df_valid.groupby('fecha_dia').agg(
        promedio_leido=(col_leido, 'mean'),
        promedio_corregido=(col_name, 'mean'),
        desv_est_corregido=(col_name, 'std'),
        n_registros=(col_name, 'count')
    ).reset_index()
    
    daily['desv_est_corregido'] = daily['desv_est_corregido'].fillna(0)
    daily['fecha'] = pd.to_datetime(daily['fecha_dia'])
    daily = daily.sort_values('fecha').reset_index(drop=True)
    
    return daily

def check_limits(valor, variable):
    limits = LIMITS[variable]
    if pd.isna(valor):
        return 'Sin dato'
    if valor > limits['ncs']:
        return 'Fuera NCS'
    elif valor < limits['nci']:
        return 'Fuera NCI'
    elif valor > limits['nas']:
        return 'Alerta NAS'
    elif valor < limits['nai']:
        return 'Alerta NAI'
    return 'OK'

def calculate_statistics(daily_stats, variable):
    if len(daily_stats) == 0:
        return {'count': 0, 'mean': 0, 'std': 0, 'min': 0, 'max': 0}
    
    valores = daily_stats['promedio_corregido'].dropna()
    
    stats = {
        'count': len(valores),
        'mean': valores.mean(),
        'std': valores.std(),
        'min': valores.min(),
        'max': valores.max(),
        'ok': 0,
        'alerts': 0,
        'out_of_spec': 0
    }
    
    for v in valores:
        estado = check_limits(v, variable)
        if estado == 'OK':
            stats['ok'] += 1
        elif 'Alerta' in estado:
            stats['alerts'] += 1
        else:
            stats['out_of_spec'] += 1
    
    stats['ok_percent'] = (stats['ok'] / stats['count'] * 100) if stats['count'] > 0 else 0
    stats['alerts_percent'] = (stats['alerts'] / stats['count'] * 100) if stats['count'] > 0 else 0
    stats['out_of_spec_percent'] = (stats['out_of_spec'] / stats['count'] * 100) if stats['count'] > 0 else 0
    
    return stats

def create_control_chart(daily_stats, variable, equipment_name):
    if len(daily_stats) == 0:
        fig, ax = plt.subplots(figsize=(12, 5))
        ax.text(0.5, 0.5, 'Sin datos suficientes', ha='center', va='center', fontsize=14)
        return fig
    
    fig, ax = plt.subplots(figsize=(12, 5))
    limits = LIMITS[variable]
    
    ax.axhspan(limits['min_axis'], limits['nc'], alpha=0.1, color='green', zorder=0)
    ax.axhspan(limits['nc'], limits['nas'], alpha=0.15, color='yellow', zorder=0)
    ax.axhspan(limits['nas'], limits['ncs'], alpha=0.2, color='orange', zorder=0)
    ax.axhspan(limits['ncs'], limits['max_axis'], alpha=0.25, color='red', zorder=0)
    
    ax.axhline(limits['nc'], linestyle='--', color='green', linewidth=1.5, label=f'NC = {limits["nc"]}')
    ax.axhline(limits['nas'], linestyle='--', color='orange', linewidth=1.5, label=f'NAS = {limits["nas"]}')
    ax.axhline(limits['ncs'], linestyle='--', color='red', linewidth=1.5, label=f'NCS = {limits["ncs"]}')
    
    x = daily_stats['fecha']
    y = daily_stats['promedio_corregido']
    yerr = daily_stats['desv_est_corregido'].fillna(0)
    
    ax.errorbar(x, y, yerr=yerr, fmt='o', capsize=5, capthick=1.5,
                elinewidth=1.5, markersize=6, color='#1f77b4',
                ecolor='gray', alpha=0.8, label='Promedio diario ± σ')
    
    color_map = {'OK': '#00cc00', 'Alerta NAS': '#ff9900', 'Alerta NAI': '#ff9900',
                 'Fuera NCS': '#ff0000', 'Fuera NCI': '#ff0000'}
    
    for _, row in daily_stats.iterrows():
        estado = check_limits(row['promedio_corregido'], variable)
        ax.scatter(row['fecha'], row['promedio_corregido'], 
                  color=color_map.get(estado, '#1f77b4'),
                  s=80, zorder=5, edgecolors='black', linewidth=1.5)
    
    ax.set_ylim(limits['min_axis'], limits['max_axis'])
    ax.set_xlabel('Fecha', fontsize=10)
    ax.set_ylabel('Temperatura (°C)' if variable == 'temperatura' else 'Humedad relativa (%)', fontsize=10)
    
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d/%m'))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    
    titulo = f"{equipment_name} - {'Temperatura' if variable == 'temperatura' else 'Humedad'}\n"
    titulo += f"Período: {daily_stats['fecha'].min().strftime('%d/%m/%Y')} - {daily_stats['fecha'].max().strftime('%d/%m/%Y')}"
    
    ax.set_title(titulo, fontsize=10, fontweight='bold')
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.legend(loc='best', fontsize=8)
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right', fontsize=8)
    plt.tight_layout()
    
    return fig

# ============================================================================
# INTERFAZ PRINCIPAL
# ============================================================================

def main():
    st.markdown('<div class="main-title">🌡️ Reporte de Condiciones Ambientales</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="sub-title">Versión {VERSION_INFO["version"]} | Validado ISO 17025</div>', unsafe_allow_html=True)
    
    with st.sidebar:
        st.markdown("### ⚙️ Información del Sistema")
        st.markdown(f"**Versión:** {VERSION_INFO['version']}")
        st.markdown(f"**Estado:** {VERSION_INFO['estado_validacion']}")
        st.markdown("---")
        st.markdown("### 📋 Instrucciones")
        st.markdown("""
        1. Complete sus datos
        2. Cargue archivo Excel
        3. Espere el procesamiento
        """)
        st.markdown("---")
        st.markdown("### 🔒 Seguridad")
        st.markdown("Sistema validado ISO 17025")
    
    col1, col2 = st.columns(2)
    
    with col1:
        responsable = st.text_input("👤 Nombre del Responsable", placeholder="Ingrese nombre completo")
        equipo = st.text_input("🏷️ Código del Equipo", value="LAB-22")
    
    with col2:
        fecha_reporte = st.date_input("📅 Fecha del Reporte", value=datetime.now())
        hash_info = generate_integrity_hash()
        st.caption(f"Hash Sistema: `{hash_info[:20]}...`")
    
    st.markdown("---")
    st.subheader("📂 Carga de Datos")
    
    uploaded_file = st.file_uploader(
        "Seleccione el archivo Excel con los datos",
        type=['xlsx', 'xls'],
        help="El archivo debe contener columnas de fecha, temperatura y humedad"
    )
    
    if uploaded_file is not None:
        try:
            df_preview = pd.read_excel(uploaded_file)
            st.success(f"✅ Archivo cargado: {len(df_preview)} registros")
            with st.expander("🔍 Vista previa de datos"):
                st.dataframe(df_preview.head(10), use_container_width=True)
        except Exception as e:
            st.error(f"Error: {str(e)}")
    
    st.markdown("---")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        procesar = st.button("🚀 Generar Reporte", type="primary", use_container_width=True)
    
    if procesar:
        if not responsable:
            st.error("❌ Ingrese el nombre del responsable")
        elif uploaded_file is None:
            st.error("❌ Cargue un archivo Excel")
        else:
            with st.spinner("Procesando datos..."):
                try:
                    df = pd.read_excel(uploaded_file)
                    df_clean = load_and_process_data(df)
                    
                    if df_clean is None or len(df_clean) == 0:
                        st.error("❌ No se pudieron procesar los datos")
                        return
                    
                    st.success("✅ Procesamiento completado!")
                    
                    tab1, tab2 = st.tabs(["🌡️ Temperatura", "💧 Humedad"])
                    
                    for variable, tab in [('temperatura', tab1), ('humedad', tab2)]:
                        with tab:
                            daily_stats = aggregate_by_day(df_clean, variable)
                            
                            if len(daily_stats) == 0:
                                st.warning(f"No hay datos para {variable}")
                                continue
                            
                            stats = calculate_statistics(daily_stats, variable)
                            
                            m1, m2, m3, m4 = st.columns(4)
                            with m1:
                                st.metric("Promedio", f"{stats['mean']:.1f}")
                            with m2:
                                st.metric("Mínimo", f"{stats['min']:.1f}")
                            with m3:
                                st.metric("Máximo", f"{stats['max']:.1f}")
                            with m4:
                                st.metric("Desv. Est.", f"{stats['std']:.2f}")
                            
                            fig = create_control_chart(daily_stats, variable, equipo)
                            st.pyplot(fig)
                            plt.close(fig)
                            
                            st.info(f"✅ OK: {stats['ok_percent']:.1f}% | ⚠️ Alertas: {stats['alerts_percent']:.1f}% | ❌ Fuera: {stats['out_of_spec_percent']:.1f}%")
                            
                except Exception as e:
                    st.error(f"Error: {str(e)}")
    
    st.markdown("---")
    st.markdown(f'<div style="text-align: center; color: #7F8C8D; font-size: 0.8rem;">Sistema validado ISO 17025 | Versión {VERSION_INFO["version"]}</div>', unsafe_allow_html=True)

if __name__ == "__main__":
    main()