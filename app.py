# ============================================================================
# SCRIPT REPORTE DE CONDICIONES AMBIENTALES
# 
# ============================================================================

# Instalar dependencias
!pip install -q pandas openpyxl matplotlib reportlab

print("✅ Dependencias instaladas")

# ============================================================================
# CÓDIGO PRINCIPAL
# ============================================================================

import hashlib
import json
import re
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Table, TableStyle
from reportlab.lib.units import cm, inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from google.colab import files
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# CONFIGURACIÓN DE MÁRGENES (2 cm en todos los lados)
# ============================================================================

MARGEN_CM = 2.0  # 2 centímetros
MARGEN_INCH = MARGEN_CM / 2.54  # Convertir a pulgadas

# Dimensiones de la página (carta horizontal)
PAGE_WIDTH = 11 * inch  # 11 pulgadas (279.4 mm)
PAGE_HEIGHT = 8.5 * inch  # 8.5 pulgadas (215.9 mm)

# Área útil después de márgenes
USABLE_WIDTH = PAGE_WIDTH - (2 * MARGEN_INCH)
USABLE_HEIGHT = PAGE_HEIGHT - (2 * MARGEN_INCH)

print(f"📐 Configuración de márgenes:")
print(f"   Márgenes: {MARGEN_CM} cm en los cuatro lados")
print(f"   Área útil: {USABLE_WIDTH/inch:.1f}\" x {USABLE_HEIGHT/inch:.1f}\"")

# ============================================================================
# REGISTRO DE VERSIONES
# ============================================================================

VERSION_INFO = {
    'version': '2.0.0',
    'fecha_liberacion': '2025-05-14',
    'desarrollador': 'Laboratorio de Calidad',
    'estado_validacion': 'VALIDADO ISO 17025'
}

# ============================================================================
# CONFIGURACIÓN DE CORRECCIÓN DE SENSORES
# ============================================================================

def correction_temperatura(valor):
    """Corrección para temperatura - Certificado CAL-2025-001"""
    if pd.isna(valor):
        return np.nan
    return valor + (0.0234 * valor - 0.5065)

def correction_humedad(valor):
    """Corrección para humedad - Certificado CAL-2025-002"""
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
# METADATOS
# ============================================================================

CORRECCIONES = {
    'temperatura': {
        'func': correction_temperatura,
        'formula': 'T_corregida = T + (0.0234 × T - 0.5065)',
        'descripcion': 'Corrección lineal según certificado CAL-2025-001',
        'y_label': 'Temperatura (°C)',
        'title': 'Control de temperatura',
        'col_leido': 'temp_leido',
        'col_corregido': 'temp_valor',
        'unidad': '°C',
        'certificado': 'CAL-2025-001'
    },
    'humedad': {
        'func': correction_humedad,
        'formula': 'H_corregida = H + (0.202 × H - 16.212)',
        'descripcion': 'Corrección lineal según certificado CAL-2025-002',
        'y_label': 'Humedad relativa (%)',
        'title': 'Control de humedad relativa',
        'col_leido': 'hum_leido',
        'col_corregido': 'hum_valor',
        'unidad': '%',
        'certificado': 'CAL-2025-002'
    }
}

# ============================================================================
# FUNCIÓN DE HASH
# ============================================================================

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
    """
    Parsea fechas en formato DD/MM/YY HH:MM:SS
    DONDE:
    - Primer número = DÍA (10-31)
    - Segundo número = MES (10 = octubre)
    - Tercer número = AÑO (25 = 2025)
    """
    if pd.isna(date_str):
        return pd.NaT
    
    date_str = str(date_str).strip()
    
    # Extraer componentes usando regex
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
    
    # Ajustar año
    if year < 100:
        year = 2000 + year
    
    # Detectar si día y mes están invertidos
    if month > 12:
        day, month = month, day
    
    # Validar rangos
    if day < 1 or day > 31 or month < 1 or month > 12:
        return pd.NaT
    
    try:
        return pd.to_datetime(f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}")
    except:
        return pd.NaT

def clean_numeric_value_simple(value):
    """Extrae el número de strings como '22.5 C' o '69.6 %RH'"""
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

def load_and_process_data(file_path):
    """Carga y procesa los datos del archivo Excel"""
    print("📂 Cargando archivo Excel...")
    df = pd.read_excel(file_path)
    
    # Limpiar nombres de columnas
    df.columns = [col.strip() for col in df.columns]
    
    # Identificar columnas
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
    
    # Crear DataFrame procesado
    df_proc = pd.DataFrame()
    df_proc['fecha_raw'] = df[date_col]
    df_proc['fecha'] = df_proc['fecha_raw'].apply(parse_date_forced)
    df_proc['temp_leido'] = df[temp_col].apply(clean_numeric_value_simple)
    df_proc['hum_leido'] = df[hum_col].apply(clean_numeric_value_simple)
    df_proc['temp_valor'] = df_proc['temp_leido'].apply(correction_temperatura)
    df_proc['hum_valor'] = df_proc['hum_leido'].apply(correction_humedad)
    
    df_proc = df_proc.dropna(subset=['fecha'])
    df_proc = df_proc.sort_values('fecha').reset_index(drop=True)
    
    print(f"✅ {len(df_proc)} registros procesados")
    return df_proc

def aggregate_by_day(df, variable):
    """Agrupa por día: promedio y desviación de valores corregidos"""
    col_leido = CORRECCIONES[variable]['col_leido']
    col_corregido = CORRECCIONES[variable]['col_corregido']
    
    df_valid = df[df[col_corregido].notna()].copy()
    
    if len(df_valid) == 0:
        return pd.DataFrame()
    
    df_valid['fecha_dia'] = df_valid['fecha'].dt.date
    
    daily = df_valid.groupby('fecha_dia').agg(
        promedio_leido=(col_leido, 'mean'),
        promedio_corregido=(col_corregido, 'mean'),
        desv_est_corregido=(col_corregido, 'std'),
        n_registros=(col_corregido, 'count')
    ).reset_index()
    
    daily['desv_est_corregido'] = daily['desv_est_corregido'].fillna(0)
    daily['fecha'] = pd.to_datetime(daily['fecha_dia'])
    daily = daily.sort_values('fecha').reset_index(drop=True)
    
    return daily

def check_limits(valor, variable):
    """Verifica límites de control"""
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
    """Calcula estadísticas del lote"""
    if len(daily_stats) == 0:
        return {'count': 0, 'mean': 0, 'std': 0, 'min': 0, 'max': 0,
                'ok': 0, 'alerts': 0, 'out_of_spec': 0,
                'ok_percent': 0, 'alerts_percent': 0, 'out_of_spec_percent': 0}
    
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

def create_control_chart(daily_stats, variable, equipment_name, batch_num, total_batches, fig_width=10, fig_height=5):
    """Crea gráfico de control con dimensiones optimizadas"""
    if len(daily_stats) == 0:
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))
        ax.text(0.5, 0.5, 'Sin datos suficientes', ha='center', va='center', fontsize=14)
        return fig
    
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    limits = LIMITS[variable]
    
    # Áreas sombreadas
    ax.axhspan(limits['min_axis'], limits['nc'], alpha=0.1, color='green', zorder=0)
    ax.axhspan(limits['nc'], limits['nas'], alpha=0.15, color='yellow', zorder=0)
    ax.axhspan(limits['nas'], limits['ncs'], alpha=0.2, color='orange', zorder=0)
    ax.axhspan(limits['ncs'], limits['max_axis'], alpha=0.25, color='red', zorder=0)
    
    # Líneas de límites
    ax.axhline(limits['nc'], linestyle='--', color='green', linewidth=1.5, label=f'NC = {limits["nc"]}')
    ax.axhline(limits['nas'], linestyle='--', color='orange', linewidth=1.5, label=f'NAS = {limits["nas"]}')
    ax.axhline(limits['ncs'], linestyle='--', color='red', linewidth=1.5, label=f'NCS = {limits["ncs"]}')
    
    # Datos
    x = daily_stats['fecha']
    y = daily_stats['promedio_corregido']
    yerr = daily_stats['desv_est_corregido'].fillna(0)
    
    ax.errorbar(x, y, yerr=yerr, fmt='o', capsize=5, capthick=1.5,
                elinewidth=1.5, markersize=6, color='#1f77b4',
                ecolor='gray', alpha=0.8, label='Promedio diario ± σ')
    
    # Colorear puntos
    color_map = {'OK': '#00cc00', 'Alerta NAS': '#ff9900', 'Alerta NAI': '#ff9900',
                 'Fuera NCS': '#ff0000', 'Fuera NCI': '#ff0000'}
    
    for _, row in daily_stats.iterrows():
        estado = check_limits(row['promedio_corregido'], variable)
        ax.scatter(row['fecha'], row['promedio_corregido'], 
                  color=color_map.get(estado, '#1f77b4'),
                  s=100, zorder=5, edgecolors='black', linewidth=1.5)
    
    ax.set_ylim(limits['min_axis'], limits['max_axis'])
    ax.set_xlabel('Fecha', fontsize=10)
    ax.set_ylabel(CORRECCIONES[variable]['y_label'], fontsize=10)
    
    # Formatear fechas
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d/%m'))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    
    titulo = f"{equipment_name} - {CORRECCIONES[variable]['title']}\n"
    titulo += f"Período: {daily_stats['fecha'].min().strftime('%d/%m/%Y')} - {daily_stats['fecha'].max().strftime('%d/%m/%Y')}"
    
    ax.set_title(titulo, fontsize=9, fontweight='bold')
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.legend(loc='best', fontsize=8)
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right', fontsize=8)
    plt.tight_layout(pad=1.0)
    
    return fig

def build_daily_table_data(daily_stats, batch_num, variable):
    """Construye los datos de la tabla diaria"""
    unidad = CORRECCIONES[variable]['unidad']
    
    headers = [
        'Fecha',
        'N',
        f'Promedio\nSin Corregir\n({unidad})',
        f'Promedio\nCorregido\n({unidad})',
        f'Desv. Est.\n({unidad})',
        'Estado'
    ]
    
    data = []
    
    for _, row in daily_stats.iterrows():
        estado = check_limits(row['promedio_corregido'], variable)
        
        if estado == 'OK':
            estado_display = '✓ OK'
        elif 'Alerta' in estado:
            estado_display = '⚠ ' + estado
        else:
            estado_display = '✗ ' + estado
        
        data.append([
            row['fecha'].strftime('%d/%m/%Y'),
            str(int(row['n_registros'])),
            f"{row['promedio_leido']:.1f}",
            f"{row['promedio_corregido']:.1f}",
            f"{row['desv_est_corregido']:.1f}",
            estado_display
        ])
    
    return headers, data

def create_pdf_report(blocks, output_dir, responsable, integrity_hash, equipment_name='LAB-22'):
    """Genera el reporte PDF con márgenes de 2 cm"""
    
    # Registrar fuentes
    try:
        pdfmetrics.registerFont(TTFont('Arial', '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf'))
        pdfmetrics.registerFont(TTFont('Arial-Bold', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'))
    except:
        pdfmetrics.registerFont(TTFont('Arial', 'Helvetica'))
        pdfmetrics.registerFont(TTFont('Arial-Bold', 'Helvetica-Bold'))
    
    styles = getSampleStyleSheet()
    
    styles.add(ParagraphStyle('TitleStyle', parent=styles['Title'], fontName='Arial-Bold',
                              fontSize=16, alignment=TA_CENTER, spaceAfter=20,
                              textColor=colors.HexColor('#2C3E50')))
    styles.add(ParagraphStyle('SectionTitle', parent=styles['Heading1'], fontName='Arial-Bold',
                              fontSize=14, spaceBefore=12, spaceAfter=8,
                              textColor=colors.HexColor('#34495E')))
    styles.add(ParagraphStyle('TableCell', parent=styles['Normal'], fontName='Arial',
                              fontSize=7, leading=9, alignment=TA_LEFT))
    styles.add(ParagraphStyle('TableHeader', parent=styles['Normal'], fontName='Arial-Bold',
                              fontSize=7, leading=9, alignment=TA_CENTER))
    
    # Configurar documento con márgenes de 2 cm
    pdf_path = output_dir / "reporte_condiciones_ambientales.pdf"
    doc = SimpleDocTemplate(str(pdf_path), 
                           pagesize=landscape(letter),
                           leftMargin=MARGEN_INCH,
                           rightMargin=MARGEN_INCH,
                           topMargin=MARGEN_INCH,
                           bottomMargin=MARGEN_INCH)
    
    story = []
    
    # Portada
    story.append(Paragraph(f"Reporte de Condiciones Ambientales", styles['TitleStyle']))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(f"{equipment_name}", styles['TitleStyle']))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(f"Fecha de generación: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", 
                          styles['TableCell']))
    story.append(Paragraph(f"Responsable: {responsable}", styles['TableCell']))
    story.append(Paragraph(f"Versión: {VERSION_INFO['version']}", styles['TableCell']))
    story.append(Paragraph(f"Hash: {integrity_hash[:16]}...", styles['TableCell']))
    story.append(Spacer(1, 1 * cm))
    
    # Configuración del sistema
    story.append(Paragraph("Configuración del Sistema", styles['SectionTitle']))
    
    # Ancho de tabla de configuración (usando todo el ancho útil)
    config_width = USABLE_WIDTH / inch  # en pulgadas
    col1_width = config_width * 0.4 * inch
    col2_width = config_width * 0.6 * inch
    
    config_data = [
        ['Parámetro', 'Valor'],
        ['Límite NC (Nominal)', f"{LIMITS['temperatura']['nc']} °C / {LIMITS['humedad']['nc']} %"],
        ['Límite NAS (Alerta Superior)', f"{LIMITS['temperatura']['nas']} °C / {LIMITS['humedad']['nas']} %"],
        ['Límite NCS (Crítico Superior)', f"{LIMITS['temperatura']['ncs']} °C / {LIMITS['humedad']['ncs']} %"],
        ['Corrección Temperatura', CORRECCIONES['temperatura']['formula']],
        ['Certificado Temperatura', CORRECCIONES['temperatura']['certificado']],
        ['Corrección Humedad', CORRECCIONES['humedad']['formula']],
        ['Certificado Humedad', CORRECCIONES['humedad']['certificado']],
    ]
    
    config_table = Table(config_data, colWidths=[col1_width, col2_width])
    config_table.setStyle(TableStyle([
        ('FONTNAME', (0,0), (-1,-1), 'Arial'),
        ('FONTSIZE', (0,0), (-1,-1), 9),
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#2C3E50')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#BDC3C7')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(config_table)
    story.append(PageBreak())
    
    # Para cada bloque
    for block_idx, block in enumerate(blocks):
        story.append(Paragraph(block['section_title'], styles['SectionTitle']))
        story.append(Spacer(1, 0.2 * cm))
        
        # Estadísticas del lote
        stats = block['stats']
        stats_data = [
            ['ESTADÍSTICAS DEL LOTE', ''],
            ['Número de días', f"{stats['count']}"],
            ['Valor promedio corregido', f"{stats['mean']:.1f}"],
            ['Desviación estándar', f"{stats['std']:.2f}"],
            ['Valor mínimo', f"{stats['min']:.1f}"],
            ['Valor máximo', f"{stats['max']:.1f}"],
            ['', ''],
            ['RESUMEN DE ESTADO', ''],
            [f'✓ OK', f"{stats['ok_percent']:.1f}% ({stats['ok']} días)"],
            [f'⚠ Alertas', f"{stats['alerts_percent']:.1f}% ({stats['alerts']} días)"],
            [f'✗ Fuera', f"{stats['out_of_spec_percent']:.1f}% ({stats['out_of_spec']} días)"]
        ]
        
        stats_table = Table(stats_data, colWidths=[col1_width, col2_width])
        stats_table.setStyle(TableStyle([
            ('FONTNAME', (0,0), (-1,-1), 'Arial'),
            ('FONTSIZE', (0,0), (-1,-1), 9),
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#34495E')),
            ('TEXTCOLOR', (0,0), (-1,0), colors.white),
            ('BACKGROUND', (0,7), (-1,7), colors.HexColor('#2C3E50')),
            ('TEXTCOLOR', (0,7), (-1,7), colors.white),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#BDC3C7')),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ]))
        story.append(stats_table)
        story.append(Spacer(1, 0.3 * cm))
        
        # Tabla de datos diarios
        headers, table_data = block['table_data']
        header_paragraphs = [Paragraph(h, styles['TableHeader']) for h in headers]
        full_table = [header_paragraphs] + table_data
        
        # Calcular anchos de columna basados en el ancho útil
        n_cols = len(headers)
        col_widths_pulgadas = [USABLE_WIDTH / n_cols] * n_cols
        
        daily_table = Table(full_table, colWidths=col_widths_pulgadas, repeatRows=1)
        
        table_style = [
            ('FONTNAME', (0,0), (-1,-1), 'Arial'),
            ('FONTSIZE', (0,0), (-1,-1), 7),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('LEFTPADDING', (0,0), (-1,-1), 3),
            ('RIGHTPADDING', (0,0), (-1,-1), 3),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ('GRID', (0,0), (-1,-1), 0.3, colors.HexColor('#BDC3C7')),
        ]
        
        # Estilo para encabezados
        for col in range(n_cols):
            table_style.append(('BACKGROUND', (col, 0), (col, 0), colors.HexColor('#34495E')))
            table_style.append(('TEXTCOLOR', (col, 0), (col, 0), colors.white))
        
        # Filas alternadas
        for row in range(1, len(full_table)):
            if (row - 1) % 2 == 0:
                table_style.append(('BACKGROUND', (0, row), (-1, row), colors.HexColor('#F8F9FA')))
        
        # Alineación
        table_style.append(('ALIGN', (0, 0), (0, -1), 'CENTER'))  # Fecha
        table_style.append(('ALIGN', (1, 0), (1, -1), 'CENTER'))  # N
        table_style.append(('ALIGN', (2, 0), (4, -1), 'RIGHT'))   # Valores numéricos
        table_style.append(('ALIGN', (5, 0), (5, -1), 'CENTER'))  # Estado
        
        daily_table.setStyle(TableStyle(table_style))
        story.append(daily_table)
        story.append(Spacer(1, 0.3 * cm))
        
        # Gráfico - ajustado al ancho útil
        fig_width = USABLE_WIDTH / inch
        fig_height = USABLE_HEIGHT / inch * 0.45  # ~45% de la altura útil
        
        fig = create_control_chart(block['daily_batch'], block['variable'], 
                                   'LAB-22', block_idx + 1, len(blocks),
                                   fig_width=fig_width, fig_height=fig_height)
        
        img_path = output_dir / f"temp_fig_{block['variable']}_{block_idx}.png"
        fig.savefig(img_path, dpi=200, bbox_inches='tight')
        plt.close(fig)
        
        story.append(Image(str(img_path), width=USABLE_WIDTH, height=fig_height * inch))
        
        if block != blocks[-1]:
            story.append(PageBreak())
    
    doc.build(story)
    return pdf_path

def generate_validation_report(blocks, integrity_hash):
    """Genera y muestra el reporte de validación JSON"""
    validation_data = {
        'fecha_validacion': datetime.now().isoformat(),
        'version': VERSION_INFO['version'],
        'estado': VERSION_INFO['estado_validacion'],
        'hash_integridad': integrity_hash,
        'limites_aplicados': LIMITS,
        'correcciones_aplicadas': {
            k: {'formula': v['formula'], 'certificado': v['certificado']}
            for k, v in CORRECCIONES.items()
        },
        'resultados': [
            {
                'variable': block['variable'],
                'dias_analizados': block['stats']['count'],
                'promedio': block['stats']['mean'],
                'porcentaje_ok': block['stats']['ok_percent'],
                'porcentaje_alerta': block['stats']['alerts_percent'],
                'porcentaje_fuera': block['stats']['out_of_spec_percent']
            }
            for block in blocks
        ]
    }
    
    json_path = 'validation_report.json'
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(validation_data, f, indent=2, ensure_ascii=False)
    
    print("\n" + "="*60)
    print("REPORTE DE VALIDACIÓN ISO 17025")
    print("="*60)
    print(json.dumps(validation_data, indent=2, ensure_ascii=False))
    print("="*60)
    
    return json_path

def mostrar_resumen(blocks):
    """Muestra resumen en consola"""
    print("\n" + "="*60)
    print("RESUMEN DE RESULTADOS")
    print("="*60)
    
    for block in blocks:
        stats = block['stats']
        print(f"\n📈 {block['section_title']}:")
        print(f"   • Días analizados: {stats['count']}")
        print(f"   • Promedio corregido: {stats['mean']:.1f}")
        print(f"   • ✓ OK: {stats['ok_percent']:.1f}% ({stats['ok']} días)")
        print(f"   • ⚠ Alertas: {stats['alerts_percent']:.1f}% ({stats['alerts']} días)")
        print(f"   • ✗ Fuera: {stats['out_of_spec_percent']:.1f}% ({stats['out_of_spec']} días)")

# ============================================================================
# FUNCIÓN PRINCIPAL
# ============================================================================

def main():
    print('=' * 60)
    print('REPORTE DE CONDICIONES AMBIENTALES')
    print('Versión validada ISO 17025')
    print(f'Márgenes: {MARGEN_CM} cm en los cuatro lados')
    print('=' * 60)
    
    integrity_hash = generate_integrity_hash()
    print(f"\n🔒 Hash de Integridad: {integrity_hash[:32]}...")
    print(f"📌 Versión: {VERSION_INFO['version']}")
    
    print("\n" + "="*60)
    print("FÓRMULAS DE CORRECCIÓN ACTIVAS")
    print("="*60)
    print(f"🌡️ Temperatura: {CORRECCIONES['temperatura']['formula']}")
    print(f"💧 Humedad: {CORRECCIONES['humedad']['formula']}")
    
    responsable = input("\n📝 Ingrese el nombre del responsable: ").strip()
    if not responsable:
        responsable = "No especificado"
    
    print('\n📂 Suba el archivo Excel:')
    uploaded = files.upload()
    
    if not uploaded:
        print("❌ No se subió ningún archivo")
        return
    
    excel_file = next(iter(uploaded.keys()))
    
    print("\n🔄 Procesando datos...")
    
    try:
        df_clean = load_and_process_data(excel_file)
        
        if len(df_clean) == 0:
            print("❌ No hay datos válidos")
            return
        
        output_dir = Path('reporte_output')
        output_dir.mkdir(exist_ok=True)
        
        blocks = []
        
        for variable in ['temperatura', 'humedad']:
            print(f"\n📊 Procesando {variable}...")
            daily_stats = aggregate_by_day(df_clean, variable)
            
            if len(daily_stats) == 0:
                print(f"   ⚠️ Sin datos para {variable}")
                continue
            
            print(f"   📅 {len(daily_stats)} días encontrados")
            
            stats = calculate_statistics(daily_stats, variable)
            
            headers, table_data = build_daily_table_data(daily_stats, 1, variable)
            
            blocks.append({
                'section_title': f"{variable.capitalize()} - Resumen Completo",
                'stats': stats,
                'variable': variable,
                'table_data': (headers, table_data),
                'daily_batch': daily_stats
            })
        
        if len(blocks) == 0:
            print("❌ No se generaron bloques")
            return
        
        mostrar_resumen(blocks)
        
        print("\n📄 Generando reporte PDF...")
        pdf_path = create_pdf_report(blocks, output_dir, responsable, integrity_hash)
        
        validation_file = generate_validation_report(blocks, integrity_hash)
        
        print("\n📥 Descargando archivos...")
        files.download(str(pdf_path))
        files.download(validation_file)
        
        print("\n✨ Proceso completado exitosamente!")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

# ============================================================================
# EJECUTAR
# ============================================================================

if __name__ == "__main__":
    main()